using System.Buffers.Binary;
using System.Drawing.Imaging;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.Json;

namespace PCRemoteControl;

sealed class ClipboardSync(string session)
{
    public const string Version = "text-png-v1";
    const int Limit = 5 * 1024 * 1024;
    [DllImport("user32.dll")] static extern uint GetClipboardSequenceNumber();
    uint seen = GetClipboardSequenceNumber();
    public string Session => session;

    public static string? Negotiate(JsonElement pair) =>
        pair.TryGetProperty("clipboard", out var version) && version.GetString() == Version &&
        pair.TryGetProperty("file_session", out var id) && Guid.TryParseExact(id.GetString(), "N", out _)
            ? id.GetString() : null;

    // Keep OLE windows off the worker thread that calls SetThreadDesktop.
    public object? Exchange(JsonElement? incoming = null)
    {
        if (incoming == null && seen == GetClipboardSequenceNumber()) return null;
        object? packet = null;
        void Transfer()
        {
            try
            {
                if (incoming is JsonElement message)
                {
                    if (message.GetProperty("session").GetString() != session) return;
                    var bytes = message.GetProperty("data").GetBytesFromBase64();
                    if (bytes.Length is 0 or > Limit) return;
                    switch (message.GetProperty("format").GetString())
                    {
                        case "text":
                            Clipboard.SetText(new UTF8Encoding(false, true).GetString(bytes));
                            break;
                        case "png":
                            if (!ValidHeader(bytes)) return;
                            using (var stream = new MemoryStream(bytes))
                            using (var image = Image.FromStream(stream, false, true))
                                Clipboard.SetImage(image);
                            break;
                        default: return;
                    }
                    seen = GetClipboardSequenceNumber();
                    return;
                }
                var before = GetClipboardSequenceNumber();
                var content = Clipboard.GetDataObject();
                if (content == null) { seen = before; return; }
                byte[]? data = null;
                string format = "text";
                if (content.GetData(DataFormats.UnicodeText) is string text && text.Length > 0)
                {
                    if (text.Length <= Limit) data = Encoding.UTF8.GetBytes(text);
                }
                else if (content.GetData(DataFormats.Bitmap) is Image image)
                {
                    using (image) data = Encode(image);
                    format = "png";
                }
                if (before != GetClipboardSequenceNumber()) return;
                seen = before;
                if (data is { Length: > 0 and <= Limit })
                    packet = new { type = "clipboard", session, format, data };
            }
            catch (Exception ex) { DiagnosticLog.Write("clipboard", ex.GetType().Name); }
        }
        if (Thread.CurrentThread.GetApartmentState() == ApartmentState.STA && Application.MessageLoop) Transfer();
        else
        {
            var thread = new Thread(Transfer) { IsBackground = true };
            thread.SetApartmentState(ApartmentState.STA);
            thread.Start();
            thread.Join();
        }
        return packet;
    }

    static byte[]? Encode(Image image)
    {
        if ((long)image.Width * image.Height > 40_000_000) return null;
        for (int divisor = 1; ; divisor *= 2)
        {
            using var stream = new MemoryStream();
            using var bitmap = new Bitmap(image, Math.Max(1, image.Width / divisor), Math.Max(1, image.Height / divisor));
            bitmap.Save(stream, ImageFormat.Png);
            if (stream.Length <= Limit) return stream.ToArray();
        }
    }

    internal static bool ValidHeader(ReadOnlySpan<byte> data)
    {
        if (data.Length < 33 || !data[..8].SequenceEqual(new byte[]{137,80,78,71,13,10,26,10}) ||
            !data[12..16].SequenceEqual("IHDR"u8)) return false;
        uint width = BinaryPrimitives.ReadUInt32BigEndian(data[16..]);
        uint height = BinaryPrimitives.ReadUInt32BigEndian(data[20..]);
        return width > 0 && height > 0 && (ulong)width * height <= 40_000_000;
    }
}
