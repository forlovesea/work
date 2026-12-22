using System.Buffers.Binary;
using System.Text.Json;

namespace TeamPCRemoteControl;

static class Wire
{
    public const int Limit = 8 * 1024 * 1024;
    public static async Task Write(Stream stream, object value, CancellationToken token)
    {
        var raw = JsonSerializer.SerializeToUtf8Bytes(value);
        if (raw.Length > Limit) throw new IOException("IPC message too large.");
        byte[] header = new byte[4];
        BinaryPrimitives.WriteInt32BigEndian(header, raw.Length);
        await stream.WriteAsync(header, token);
        await stream.WriteAsync(raw, token);
    }
    public static async Task<JsonElement> Read(Stream stream, CancellationToken token)
    {
        byte[] header = new byte[4];
        await stream.ReadExactlyAsync(header, token);
        int length = BinaryPrimitives.ReadInt32BigEndian(header);
        if (length <= 0 || length > Limit) throw new IOException("Invalid IPC message length.");
        byte[] raw = new byte[length];
        await stream.ReadExactlyAsync(raw, token);
        using var doc = JsonDocument.Parse(raw);
        return doc.RootElement.Clone();
    }
}
