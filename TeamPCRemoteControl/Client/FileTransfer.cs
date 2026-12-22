using System.Collections.Concurrent;
using System.Security.Cryptography;
using System.Text.Json;

namespace TeamPCRemoteControl;

static class FileProtocol
{
    public const string Version = "chunks-v1";
    public const int ChunkSize = 256 * 1024, Window = 4, PageSize = 200;
    public const long MaxSize = 100L * 1024 * 1024 * 1024;
    public static string Id() => Guid.NewGuid().ToString("N");
    public static string Text(JsonElement m, string key) => m.GetProperty(key).GetString() ?? throw new IOException("Missing " + key);
    public static void ValidateId(string id)
    { if (!Guid.TryParseExact(id, "N", out _)) throw new IOException("Invalid transfer identity."); }
    public static void ValidateSize(long size)
    { if (size < 0 || size > MaxSize) throw new IOException("파일 크기는 0~100GB만 지원합니다."); }
    public static bool HashMatches(string expected, byte[] actual) => expected.Length == 64 &&
        CryptographicOperations.FixedTimeEquals(Convert.FromHexString(expected), actual);
}

sealed record RemoteFileEntry(string Name, bool Directory, long Size, DateTime ModifiedUtc);
sealed record RemoteFilePage(string Path, RemoteFileEntry[] Entries, int NextOffset);
sealed record FileProgress(string Name, long Bytes, long Total, string State);

static class SharedFolderPath
{
    public static string Normalize(string path)
    {
        if (string.IsNullOrWhiteSpace(path) || !Path.IsPathFullyQualified(path))
            throw new IOException("공유 폴더는 절대 경로여야 합니다.");
        string full;
        try { full = Path.GetFullPath(path); }
        catch (Exception ex) when (ex is ArgumentException or NotSupportedException or PathTooLongException)
        { throw new IOException("공유 폴더 경로가 올바르지 않습니다.", ex); }
        string root = Path.GetPathRoot(full) ?? throw new IOException("공유 폴더 경로가 올바르지 않습니다.");
        if (string.Equals(full.TrimEnd(Path.DirectorySeparatorChar, Path.AltDirectorySeparatorChar),
                root.TrimEnd(Path.DirectorySeparatorChar, Path.AltDirectorySeparatorChar), StringComparison.OrdinalIgnoreCase))
            throw new IOException("드라이브 또는 네트워크 공유 루트는 공유 폴더로 선택할 수 없습니다.");
        return full;
    }
    public static void EnsureDoesNotContain(string path, string protectedPath, string message)
    {
        string root = Normalize(path).TrimEnd(Path.DirectorySeparatorChar, Path.AltDirectorySeparatorChar);
        string protectedRoot = Path.GetFullPath(protectedPath).TrimEnd(Path.DirectorySeparatorChar, Path.AltDirectorySeparatorChar);
        if (string.Equals(root, protectedRoot, StringComparison.OrdinalIgnoreCase) ||
            protectedRoot.StartsWith(root + Path.DirectorySeparatorChar, StringComparison.OrdinalIgnoreCase))
            throw new IOException(message);
    }
}

sealed class TransferFolder
{
    public string Root { get; }
    public TransferFolder(string root)
    {
        Root = SharedFolderPath.Normalize(root);
        CheckAncestors(Root);
        System.IO.Directory.CreateDirectory(Root);
        CheckAncestors(Root);
    }
    public static void ValidateName(string name)
    {
        if (string.IsNullOrWhiteSpace(name) || name.Length > 240 || name is "." or ".." ||
            name.IndexOfAny(System.IO.Path.GetInvalidFileNameChars()) >= 0 || name.Contains('/') || name.Contains('\\') ||
            name.EndsWith('.') || name.EndsWith(' ') || name.StartsWith(".pcremote-", StringComparison.OrdinalIgnoreCase))
            throw new IOException("허용되지 않는 파일 이름입니다.");
        string stem = name.Split('.')[0].ToUpperInvariant();
        if (stem is "CON" or "PRN" or "AUX" or "NUL" ||
            (stem.Length == 4 && (stem.StartsWith("COM") || stem.StartsWith("LPT")) && char.IsDigit(stem[3])))
            throw new IOException("Windows 예약 파일 이름입니다.");
    }
    static void CheckAncestors(string path)
    {
        for (string? current = path; current != null; current = System.IO.Path.GetDirectoryName(current))
        {
            if ((File.Exists(current) || System.IO.Directory.Exists(current)) &&
                (File.GetAttributes(current) & FileAttributes.ReparsePoint) != 0)
                throw new IOException("바로가기·심볼릭 링크·정션을 통한 전송은 지원하지 않습니다.");
        }
    }
    public string Resolve(string relative)
    {
        if (relative.Length > 2048 || System.IO.Path.IsPathRooted(relative)) throw new IOException("공유 폴더 밖에는 접근할 수 없습니다.");
        var parts = relative.Length == 0 ? Array.Empty<string>() : relative.Split(new[] { '/', '\\' });
        foreach (string part in parts) ValidateName(part);
        string full = System.IO.Path.GetFullPath(System.IO.Path.Combine(new[] { Root }.Concat(parts).ToArray()));
        if (!string.Equals(full, Root, StringComparison.OrdinalIgnoreCase) &&
            !full.StartsWith(Root.TrimEnd('\\', '/') + System.IO.Path.DirectorySeparatorChar, StringComparison.OrdinalIgnoreCase))
            throw new IOException("공유 폴더 밖에는 접근할 수 없습니다.");
        CheckAncestors(full);
        return full;
    }
    public RemoteFilePage List(string relative, int offset)
    {
        if (offset < 0 || offset > 1_000_000) throw new IOException("잘못된 목록 위치입니다.");
        string folder = Resolve(relative);
        var entries = new List<RemoteFileEntry>();
        foreach (string path in System.IO.Directory.EnumerateFileSystemEntries(folder)
            .Where(p => !System.IO.Path.GetFileName(p).StartsWith(".pcremote-", StringComparison.OrdinalIgnoreCase) &&
                (File.GetAttributes(p) & FileAttributes.ReparsePoint) == 0).Skip(offset))
        {
            var attributes = File.GetAttributes(path);
            if ((attributes & FileAttributes.ReparsePoint) != 0) continue;
            bool directory = (attributes & FileAttributes.Directory) != 0;
            entries.Add(new(System.IO.Path.GetFileName(path), directory, directory ? 0 : new FileInfo(path).Length, File.GetLastWriteTimeUtc(path)));
            if (entries.Count > FileProtocol.PageSize) break;
        }
        // Pagination is by visible, non-reparse entries (see the enumeration filter below).
        bool more = entries.Count > FileProtocol.PageSize;
        return new(relative, entries.Take(FileProtocol.PageSize).ToArray(), more ? offset + FileProtocol.PageSize : -1);
    }
}

// Request/response server. HandleAsync is serialized; upload/download buffers never
// exceed one chunk here. HOST keeps at most four chunks in flight on the TLS stream.
sealed class FileTransferServer : IDisposable
{
    readonly TransferFolder folder;
    readonly SemaphoreSlim gate = new(1);
    readonly CancellationTokenSource lifetime = new();
    readonly System.Threading.Timer expiry;
    FileStream? stream;
    IncrementalHash? hash;
    string? transfer, temporary, destination, relativeDirectory, name;
    long size, position;
    bool uploading;
    long touched;
    public bool IsBusy => transfer != null;
    public FileTransferServer(string root)
    {
        folder = new(root);
        expiry = new System.Threading.Timer(_ =>
        {
            if (!gate.Wait(0)) return;
            try { if (transfer != null && Environment.TickCount64 - touched > 60000) Cleanup(); }
            finally { gate.Release(); }
        }, null, 10000, 10000);
    }
    public async Task<object> HandleAsync(JsonElement request)
    {
        string id = FileProtocol.Text(request, "id"); FileProtocol.ValidateId(id);
        string session = FileProtocol.Text(request, "session");
        await gate.WaitAsync(lifetime.Token);
        try
        {
            object result = await Execute(request, lifetime.Token);
            return new { type = "file", side = "response", session, id, ok = true, result };
        }
        catch (Exception ex) when (ex is IOException or UnauthorizedAccessException or ArgumentException or InvalidOperationException or
            KeyNotFoundException or FormatException or OverflowException or OperationCanceledException or CryptographicException)
        {
            Cleanup();
            return new { type = "file", side = "response", session, id, ok = false, error = ex.Message };
        }
        finally { if (lifetime.IsCancellationRequested) Cleanup(); gate.Release(); }
    }
    async Task<object> Execute(JsonElement m, CancellationToken token)
    {
        string action = FileProtocol.Text(m, "action");
        if (transfer != null && Environment.TickCount64 - touched > 60000) Cleanup();
        if (action == "list")
            return await Task.Run(() => folder.List(FileProtocol.Text(m, "path"), m.GetProperty("offset").GetInt32()), token);
        string requested = FileProtocol.Text(m, "transfer"); FileProtocol.ValidateId(requested);
        if (action == "cancel") { if (requested == transfer) Cleanup(); return new { }; }
        if (action is "upload_begin" or "download_begin")
        {
            if (transfer != null) throw new IOException("다른 파일을 전송 중입니다.");
            transfer = requested; uploading = action == "upload_begin"; position = 0;
            hash = IncrementalHash.CreateHash(HashAlgorithmName.SHA256);
            if (uploading)
            {
                name = FileProtocol.Text(m, "name"); TransferFolder.ValidateName(name);
                size = m.GetProperty("size").GetInt64(); FileProtocol.ValidateSize(size);
                relativeDirectory = FileProtocol.Text(m, "path");
                string directory = folder.Resolve(relativeDirectory);
                if (!Directory.Exists(directory)) throw new DirectoryNotFoundException("TARGET 폴더가 없습니다.");
                destination = Path.Combine(directory, name);
                temporary = Path.Combine(directory, ".pcremote-" + FileProtocol.Id() + ".part");
                stream = new FileStream(temporary, FileMode.CreateNew, FileAccess.Write, FileShare.None, FileProtocol.ChunkSize, FileOptions.Asynchronous | FileOptions.SequentialScan);
            }
            else
            {
                string source = folder.Resolve(FileProtocol.Text(m, "path"));
                stream = new FileStream(source, FileMode.Open, FileAccess.Read, FileShare.Read, FileProtocol.ChunkSize, FileOptions.Asynchronous | FileOptions.SequentialScan);
                size = stream.Length; FileProtocol.ValidateSize(size); name = Path.GetFileName(source);
            }
            touched = Environment.TickCount64;
            return new { size, name };
        }
        if (requested != transfer || stream == null || hash == null) throw new IOException("전송 세션이 만료되었습니다. 다시 전송하세요.");
        touched = Environment.TickCount64;
        if (action == "upload_chunk" && uploading)
        {
            if (m.GetProperty("offset").GetInt64() != position) throw new IOException("파일 블록 순서 오류");
            string encoded = FileProtocol.Text(m, "data");
            if (encoded.Length > ((FileProtocol.ChunkSize + 2) / 3) * 4) throw new IOException("파일 블록 크기 초과");
            byte[] data = Convert.FromBase64String(encoded);
            if (data.Length == 0 || data.Length > FileProtocol.ChunkSize || data.Length > size - position) throw new IOException("잘못된 파일 블록입니다.");
            await stream.WriteAsync(data, token); hash.AppendData(data); position += data.Length;
            return new { offset = position };
        }
        if (action == "download_chunk" && !uploading)
        {
            if (m.GetProperty("offset").GetInt64() != position || position >= size) throw new IOException("파일 블록 순서 오류");
            byte[] data = new byte[(int)Math.Min(FileProtocol.ChunkSize, size - position)];
            await stream.ReadExactlyAsync(data, token); hash.AppendData(data);
            long offset = position; position += data.Length;
            return new { offset, data };
        }
        if (action == "finish" && position == size)
        {
            byte[] digest = hash.GetHashAndReset();
            string? saved = name;
            if (uploading)
            {
                if (!FileProtocol.HashMatches(FileProtocol.Text(m, "sha256"), digest)) throw new IOException("SHA-256 무결성 검증 실패");
                await stream.FlushAsync(token);
                await Task.Run(() => stream.Flush(true), token);
                token.ThrowIfCancellationRequested();
                stream.Dispose(); stream = null;
                // Recheck directory links before finalization. Never overwrite TARGET files.
                folder.Resolve(relativeDirectory!);
                saved = CommitUnique(temporary!, destination!);
                temporary = null;
            }
            Cleanup();
            return new { name = saved, size, sha256 = Convert.ToHexString(digest) };
        }
        throw new IOException("잘못된 파일 전송 요청입니다.");
    }
    static string CommitUnique(string temporary, string destination)
    {
        string directory = Path.GetDirectoryName(destination)!, stem = Path.GetFileNameWithoutExtension(destination), extension = Path.GetExtension(destination);
        for (int index = 0; index < 10000; index++)
        {
            string candidate = index == 0 ? destination : Path.Combine(directory, $"{stem} ({index}){extension}");
            try { File.Move(temporary, candidate, false); return Path.GetFileName(candidate); }
            catch (IOException) when (File.Exists(candidate) || Directory.Exists(candidate)) { }
        }
        throw new IOException("같은 이름의 파일이 너무 많습니다.");
    }
    void Cleanup()
    {
        try { stream?.Dispose(); } catch (IOException) { } stream = null; hash?.Dispose(); hash = null; transfer = null;
        if (temporary != null) { try { File.Delete(temporary); } catch (IOException) { } catch (UnauthorizedAccessException) { } temporary = null; }
    }
    public void Dispose()
    {
        expiry.Dispose(); lifetime.Cancel();
        if (gate.Wait(0)) { try { Cleanup(); } finally { gate.Release(); } }
    }
}

sealed class FileTransferClient : IDisposable
{
    readonly string session;
    readonly Func<object, CancellationToken, Task> send;
    readonly CancellationTokenSource lifetime = new();
    readonly ConcurrentDictionary<string, TaskCompletionSource<JsonElement>> pending = new();
    int busy;
    public bool IsBusy => Volatile.Read(ref busy) != 0;
    public FileTransferClient(string session, Func<object, CancellationToken, Task> send) { this.session = session; this.send = send; }
    public void Receive(JsonElement m)
    {
        if (FileProtocol.Text(m, "session") != session) return;
        if (pending.TryRemove(FileProtocol.Text(m, "id"), out var reply)) reply.TrySetResult(m.Clone());
    }
    async Task<Task<JsonElement>> BeginRequest(object payload, CancellationToken token)
    {
        token.ThrowIfCancellationRequested(); lifetime.Token.ThrowIfCancellationRequested();
        string id = FileProtocol.Id();
        var message = JsonSerializer.Deserialize<Dictionary<string, JsonElement>>(JsonSerializer.Serialize(payload))!;
        foreach (var pair in new Dictionary<string, string> { ["type"] = "file", ["side"] = "request", ["session"] = session, ["id"] = id })
            message[pair.Key] = JsonSerializer.SerializeToElement(pair.Value);
        var reply = new TaskCompletionSource<JsonElement>(TaskCreationOptions.RunContinuationsAsynchronously);
        pending[id] = reply;
        try
        {
            // Finish each packet even when the user cancels a file, so cancelling a
            // transfer never leaves a half-written frame on the remote-control stream.
            await send(message, lifetime.Token);
            return AwaitReply(id, reply.Task, token, message["action"].GetString() == "finish" ? 180 : 30);
        }
        catch { pending.TryRemove(id, out _); throw; }
    }
    async Task<JsonElement> AwaitReply(string id, Task<JsonElement> reply, CancellationToken token, int seconds)
    {
        using var linked = CancellationTokenSource.CreateLinkedTokenSource(token, lifetime.Token);
        try
        {
            JsonElement m = await reply.WaitAsync(TimeSpan.FromSeconds(seconds), linked.Token);
            if (!m.GetProperty("ok").GetBoolean()) throw new IOException(FileProtocol.Text(m, "error"));
            return m.GetProperty("result").Clone();
        }
        finally { pending.TryRemove(id, out _); }
    }
    async Task<JsonElement> Request(object payload, CancellationToken token) => await await BeginRequest(payload, token);
    public async Task<RemoteFilePage> ListAsync(string path, int offset, CancellationToken token) =>
        (await Request(new { action = "list", path, offset }, token)).Deserialize<RemoteFilePage>() ?? throw new IOException("폴더 목록 오류");
    async Task CancelRemote(string transfer)
    {
        try { using var timeout = new CancellationTokenSource(TimeSpan.FromSeconds(3)); await Request(new { action = "cancel", transfer }, timeout.Token); }
        catch (Exception) { }
    }
    public async Task<string> UploadAsync(string source, string directory, IProgress<FileProgress>? progress, CancellationToken token)
    {
        if (Interlocked.CompareExchange(ref busy, 1, 0) != 0) throw new IOException("파일을 전송 중입니다.");
        string transfer = FileProtocol.Id(), name = Path.GetFileName(source);
        var inFlight = new List<Task<JsonElement>>();
        try
        {
            TransferFolder.ValidateName(name);
            using var file = new FileStream(source, FileMode.Open, FileAccess.Read, FileShare.Read, FileProtocol.ChunkSize, FileOptions.Asynchronous | FileOptions.SequentialScan);
            long size = file.Length, position = 0; FileProtocol.ValidateSize(size);
            using var hash = IncrementalHash.CreateHash(HashAlgorithmName.SHA256);
            await Request(new { action = "upload_begin", transfer, name, size, path = directory }, token);
            while (position < size)
            {
                inFlight.Clear();
                for (int i = 0; i < FileProtocol.Window && position < size; i++)
                {
                    byte[] data = new byte[(int)Math.Min(FileProtocol.ChunkSize, size - position)];
                    await file.ReadExactlyAsync(data, token); hash.AppendData(data);
                    inFlight.Add(await BeginRequest(new { action = "upload_chunk", transfer, offset = position, data }, token));
                    position += data.Length;
                }
                var replies = await Task.WhenAll(inFlight);
                if (replies[^1].GetProperty("offset").GetInt64() != position) throw new IOException("전송 확인 위치가 일치하지 않습니다.");
                progress?.Report(new(name, position, size, "업로드 중"));
            }
            progress?.Report(new(name, size, size, "무결성 검증 중"));
            var result = await Request(new { action = "finish", transfer, sha256 = Convert.ToHexString(hash.GetHashAndReset()) }, token);
            return FileProtocol.Text(result, "name");
        }
        catch
        {
            await CancelRemote(transfer);
            foreach (var task in inFlight) _ = task.ContinueWith(t => _ = t.Exception, TaskContinuationOptions.OnlyOnFaulted);
            throw;
        }
        finally { Volatile.Write(ref busy, 0); }
    }
    public async Task DownloadAsync(string remotePath, string destination, bool overwrite, IProgress<FileProgress>? progress, CancellationToken token)
    {
        string transfer = FileProtocol.Id(), temporary = Path.Combine(Path.GetDirectoryName(Path.GetFullPath(destination))!, ".pcremote-" + FileProtocol.Id() + ".part");
        if (Interlocked.CompareExchange(ref busy, 1, 0) != 0) throw new IOException("파일을 전송 중입니다.");
        var inFlight = new List<Task<JsonElement>>();
        try
        {
            var info = await Request(new { action = "download_begin", transfer, path = remotePath }, token);
            long size = info.GetProperty("size").GetInt64(), position = 0; FileProtocol.ValidateSize(size);
            string name = FileProtocol.Text(info, "name");
            using var hash = IncrementalHash.CreateHash(HashAlgorithmName.SHA256);
            using (var file = new FileStream(temporary, FileMode.CreateNew, FileAccess.Write, FileShare.None, FileProtocol.ChunkSize, FileOptions.Asynchronous | FileOptions.SequentialScan))
            {
                while (position < size)
                {
                    inFlight.Clear(); long next = position;
                    for (int i = 0; i < FileProtocol.Window && next < size; i++)
                    {
                        inFlight.Add(await BeginRequest(new { action = "download_chunk", transfer, offset = next }, token));
                        next += Math.Min(FileProtocol.ChunkSize, size - next);
                    }
                    foreach (var result in await Task.WhenAll(inFlight))
                    {
                        string encoded = FileProtocol.Text(result, "data");
                        if (encoded.Length > ((FileProtocol.ChunkSize + 2) / 3) * 4) throw new IOException("파일 블록 크기 초과");
                        byte[] data = Convert.FromBase64String(encoded);
                        if (result.GetProperty("offset").GetInt64() != position || data.Length != Math.Min(FileProtocol.ChunkSize, size - position))
                            throw new IOException("수신 파일 블록이 일치하지 않습니다.");
                        await file.WriteAsync(data, token); hash.AppendData(data); position += data.Length;
                    }
                    progress?.Report(new(name, position, size, "다운로드 중"));
                }
                progress?.Report(new(name, size, size, "무결성 검증 중"));
                var finish = await Request(new { action = "finish", transfer }, token);
                if (!FileProtocol.HashMatches(FileProtocol.Text(finish, "sha256"), hash.GetHashAndReset())) throw new IOException("SHA-256 무결성 검증 실패");
                await file.FlushAsync(token); await Task.Run(() => file.Flush(true), token);
            }
            token.ThrowIfCancellationRequested(); File.Move(temporary, destination, overwrite);
        }
        catch
        {
            await CancelRemote(transfer);
            foreach (var task in inFlight) _ = task.ContinueWith(t => _ = t.Exception, TaskContinuationOptions.OnlyOnFaulted);
            throw;
        }
        finally
        {
            try { File.Delete(temporary); } catch (IOException) { } catch (UnauthorizedAccessException) { }
            Volatile.Write(ref busy, 0);
        }
    }
    public void Dispose()
    {
        lifetime.Cancel();
        foreach (var entry in pending) if (pending.TryRemove(entry.Key, out var reply)) reply.TrySetCanceled();
    }
}
