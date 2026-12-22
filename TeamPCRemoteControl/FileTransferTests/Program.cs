using System.Security.Cryptography;
using System.Text.Json;
using System.Threading.Channels;
using TeamPCRemoteControl;

static class Program
{
    static void Check(bool value, string name) { if (!value) throw new Exception(name); Console.WriteLine("PASS " + name); }
    static async Task MustFail(Func<Task> action, string name)
    {
        bool failed = false;
        try { await action(); } catch (Exception ex) when (ex is IOException or OperationCanceledException or UnauthorizedAccessException) { failed = true; }
        Check(failed, name);
    }
    static async Task Main()
    {
        string root = Path.GetFullPath(Path.Combine("FileTransferTests", "obj", "run-" + Guid.NewGuid().ToString("N")));
        Directory.CreateDirectory(root);
        try
        {
            string share = Path.Combine(root, "share"), local = Path.Combine(root, "local"); Directory.CreateDirectory(local);
            using var server = new FileTransferServer(share);
            using var peer = new TestPeer(server);
            byte[] content = RandomNumberGenerator.GetBytes(FileProtocol.ChunkSize * 13 + 71);
            string source = Path.Combine(local, "한글 파일.bin"); await File.WriteAllBytesAsync(source, content);
            string saved = await peer.Client.UploadAsync(source, "", null, CancellationToken.None);
            Check((await File.ReadAllBytesAsync(Path.Combine(share, saved))).SequenceEqual(content), "pipelined multi-chunk upload matches source");
            Check(peer.MaxPending > 1 && peer.MaxPending <= FileProtocol.Window, "pipeline stays within four requests");
            string second = await peer.Client.UploadAsync(source, "", null, CancellationToken.None);
            Check(second != saved && File.Exists(Path.Combine(share, saved)), "upload collision creates another name without overwriting");
            string downloaded = Path.Combine(local, "download.bin");
            await peer.Client.DownloadAsync(saved, downloaded, false, null, CancellationToken.None);
            Check((await File.ReadAllBytesAsync(downloaded)).SequenceEqual(content), "pipelined download passes final SHA-256 and matches source");
            await MustFail(() => peer.Client.DownloadAsync(saved, downloaded, false, null, CancellationToken.None), "download never overwrites without approval");
            Check((await File.ReadAllBytesAsync(downloaded)).SequenceEqual(content), "existing destination survives rejected overwrite");
            string empty = Path.Combine(local, "empty.txt"); await File.WriteAllBytesAsync(empty, Array.Empty<byte>());
            await peer.Client.UploadAsync(empty, "", null, CancellationToken.None);
            await peer.Client.DownloadAsync("empty.txt", Path.Combine(local, "empty-down.txt"), false, null, CancellationToken.None);
            Check(new FileInfo(Path.Combine(local, "empty-down.txt")).Length == 0, "zero-byte file round trip");

            string corrupt = Path.Combine(local, "corrupt.bin"); File.Copy(source, corrupt);
            peer.CorruptUpload = true;
            await MustFail(() => peer.Client.UploadAsync(corrupt, "", null, CancellationToken.None), "corrupt upload rejected by SHA-256");
            Check(!File.Exists(Path.Combine(share, "corrupt.bin")), "corrupt upload is never committed");
            peer.CorruptDownload = true;
            await MustFail(() => peer.Client.DownloadAsync(saved, Path.Combine(local, "corrupt-down.bin"), false, null, CancellationToken.None), "corrupt download rejected by SHA-256");
            Check(!File.Exists(Path.Combine(local, "corrupt-down.bin")), "corrupt download is never committed");

            string cancelled = Path.Combine(local, "cancelled.bin"); File.Copy(source, cancelled);
            using (var cancel = new CancellationTokenSource())
                await MustFail(() => peer.Client.UploadAsync(cancelled, "", new ProgressInline(_ => cancel.Cancel()), cancel.Token), "user cancellation aborts an in-progress upload");
            Check(!File.Exists(Path.Combine(share, "cancelled.bin")) && !server.IsBusy, "cancel removes TARGET partial and releases server state");
            using (var cancel = new CancellationTokenSource())
                await MustFail(() => peer.Client.DownloadAsync(saved, Path.Combine(local, "cancelled-down.bin"), false, new ProgressInline(_ => cancel.Cancel()), cancel.Token), "user cancellation aborts an in-progress download");

            var folder = new TransferFolder(share);
            bool driveRootRejected = false;
            try { SharedFolderPath.Normalize(Path.GetPathRoot(root)!); } catch (IOException) { driveRootRejected = true; }
            Check(driveRootRejected, "drive root cannot be selected as shared folder");
            string protectedData = Path.Combine(root, "private-data");
            SharedFolderPath.EnsureDoesNotContain(Path.Combine(protectedData, "Files"), protectedData, "share must be allowed");
            bool protectedParentRejected = false;
            try { SharedFolderPath.EnsureDoesNotContain(root, protectedData, ""); } catch (IOException) { protectedParentRejected = true; }
            Check(protectedParentRejected, "a share cannot include its protected settings directory");
            foreach (string bad in new[] { "../outside", "..\\outside", "C:\\Windows", "\\\\server\\share", "file:stream", "name. ", "NUL", ".pcremote-secret.part" })
            {
                bool rejected = false; try { folder.Resolve(bad); } catch (IOException) { rejected = true; }
                Check(rejected, "unsafe path rejected: " + bad);
            }
            Directory.CreateDirectory(Path.Combine(share, "nested"));
            await peer.Client.UploadAsync(empty, "nested", null, CancellationToken.None);
            Check(File.Exists(Path.Combine(share, "nested", "empty.txt")), "upload supports nested shared directories");
            for (int i = 0; i < 205; i++) File.WriteAllText(Path.Combine(share, "nested", $"entry-{i:D3}.txt"), "x");
            var page = await peer.Client.ListAsync("nested", 0, CancellationToken.None);
            var next = await peer.Client.ListAsync("nested", page.NextOffset, CancellationToken.None);
            Check(page.Entries.Length == FileProtocol.PageSize && next.NextOffset == -1 && page.Entries.Length + next.Entries.Length == 206, "directory pagination has no missing entries");
            string transfer = FileProtocol.Id();
            var begin = await Direct(server, new { action = "upload_begin", transfer, path = "", name = "bad-order.bin", size = 5 });
            Check(begin.GetProperty("ok").GetBoolean(), "malformed-sequence setup succeeds");
            var badChunk = await Direct(server, new { action = "upload_chunk", transfer, offset = 1, data = new byte[] { 1 } });
            Check(!badChunk.GetProperty("ok").GetBoolean() && !server.IsBusy, "out-of-order chunk rejected and cleaned");
            var tooLarge = await Direct(server, new { action = "upload_begin", transfer = FileProtocol.Id(), path = "", name = "large.bin", size = FileProtocol.MaxSize + 1 });
            Check(!tooLarge.GetProperty("ok").GetBoolean() && !server.IsBusy, "oversized file refused before creating a partial");
            Check(!Directory.EnumerateFiles(root, ".pcremote-*.part", SearchOption.AllDirectories).Any(), "all failed/cancelled transfers remove partial files");

            using (var disconnectedServer = new FileTransferServer(Path.Combine(root, "disconnected")))
            using (var disconnected = new TestPeer(disconnectedServer))
            {
                await MustFail(() => disconnected.Client.UploadAsync(source, "", new ProgressInline(_ => { disconnected.Client.Dispose(); disconnectedServer.Dispose(); }), CancellationToken.None), "session disconnect cancels active transfer");
                Check(!Directory.EnumerateFiles(Path.Combine(root, "disconnected")).Any(), "disconnect leaves no completed or partial file");
            }
        }
        finally { Directory.Delete(root, true); }
    }
    static async Task<JsonElement> Direct(FileTransferServer server, object request)
    {
        var data = JsonSerializer.Deserialize<Dictionary<string, JsonElement>>(JsonSerializer.Serialize(request))!;
        data["id"] = JsonSerializer.SerializeToElement(FileProtocol.Id()); data["session"] = JsonSerializer.SerializeToElement(FileProtocol.Id());
        return JsonSerializer.SerializeToElement(await server.HandleAsync(JsonSerializer.SerializeToElement(data)));
    }
    sealed class ProgressInline(Action<FileProgress> action) : IProgress<FileProgress> { public void Report(FileProgress value) => action(value); }
    sealed class TestPeer : IDisposable
    {
        readonly Channel<JsonElement> requests = Channel.CreateBounded<JsonElement>(8);
        readonly FileTransferServer server;
        readonly CancellationTokenSource stop = new();
        readonly Task pump;
        int pending;
        public int MaxPending;
        public bool CorruptUpload, CorruptDownload;
        public FileTransferClient Client { get; }
        public TestPeer(FileTransferServer server)
        {
            this.server = server;
            Client = new(FileProtocol.Id(), async (message, token) =>
            {
                var wire = JsonSerializer.SerializeToElement(message);
                if (CorruptUpload && wire.GetProperty("action").GetString() == "upload_chunk") { wire = Corrupt(wire, false); CorruptUpload = false; }
                int count = Interlocked.Increment(ref pending); MaxPending = Math.Max(MaxPending, count);
                await requests.Writer.WriteAsync(wire, token);
            });
            pump = Task.Run(async () =>
            {
                try
                {
                    await foreach (var request in requests.Reader.ReadAllAsync(stop.Token))
                    {
                        await Task.Delay(1, stop.Token);
                        var response = JsonSerializer.SerializeToElement(await server.HandleAsync(request));
                        if (CorruptDownload && request.GetProperty("action").GetString() == "download_chunk") { response = Corrupt(response, true); CorruptDownload = false; }
                        Interlocked.Decrement(ref pending); Client.Receive(response);
                    }
                }
                catch (OperationCanceledException) { }
            });
        }
        static JsonElement Corrupt(JsonElement message, bool response)
        {
            var root = JsonSerializer.Deserialize<Dictionary<string, JsonElement>>(message)!;
            var payload = response ? JsonSerializer.Deserialize<Dictionary<string, JsonElement>>(root["result"])! : root;
            byte[] bytes = payload["data"].GetBytesFromBase64(); bytes[0] ^= 1;
            payload["data"] = JsonSerializer.SerializeToElement(bytes);
            if (response) root["result"] = JsonSerializer.SerializeToElement(payload);
            return JsonSerializer.SerializeToElement(root);
        }
        public void Dispose() { Client.Dispose(); stop.Cancel(); requests.Writer.TryComplete(); pump.GetAwaiter().GetResult(); }
    }
}
