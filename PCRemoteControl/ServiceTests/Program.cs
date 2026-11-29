using System.Buffers.Binary;
using System.Text.Json;
using PCRemoteControl;

static class Program
{
    public const string ServiceName = "PCRemoteControlTest";
    static async Task Main()
    {
        using var message = JsonDocument.Parse("""{"action":"mouse","monitor":"display2","desktop_epoch":"new"}""");
        Check(InputPolicy.Allows(message.RootElement, "display2", "new"), "current monitor and desktop accept input");
        Check(!InputPolicy.Allows(message.RootElement, "display1", "new"), "old monitor input rejected");
        Check(!InputPolicy.Allows(message.RootElement, "display2", "old"), "old desktop input rejected");
        using var legacy = JsonDocument.Parse("""{"action":"key","monitor":"display2"}""");
        Check(!InputPolicy.Allows(legacy.RootElement, "display2", "new"), "missing desktop identity rejected");
        using var memory = new MemoryStream();
        await Wire.Write(memory, new { action = "capture" }, CancellationToken.None);
        memory.Position = 0;
        Check((await Wire.Read(memory, CancellationToken.None)).GetProperty("action").GetString() == "capture", "IPC round trip");
        foreach (int invalid in new[] { 0, -1, Wire.Limit + 1 })
        {
            byte[] header = new byte[4]; BinaryPrimitives.WriteInt32BigEndian(header, invalid);
            using var stream = new MemoryStream(header);
            bool rejected = false;
            try { await Wire.Read(stream, CancellationToken.None); } catch (IOException) { rejected = true; }
            Check(rejected, "invalid IPC length rejected: " + invalid);
        }
        using var partial = new MemoryStream(new byte[] { 0, 0, 0, 2, 123 });
        bool truncated = false;
        try { await Wire.Read(partial, CancellationToken.None); } catch (EndOfStreamException) { truncated = true; }
        Check(truncated, "truncated IPC rejected");
    }
    static void Check(bool result, string name) { if (!result) throw new Exception(name); Console.WriteLine("PASS " + name); }
}

// TargetService is compiled for type checking, never run by this unprivileged test.
namespace PCRemoteControl
{
    sealed record ServiceConfig(string Server, int Port, string Id, string Name, string ProtectedKey)
    {
        public static ServiceConfig Load() => throw new NotSupportedException();
    }
}
