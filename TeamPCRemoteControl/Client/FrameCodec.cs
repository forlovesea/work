using System.Drawing.Imaging;
using System.Runtime.InteropServices;

namespace TeamPCRemoteControl;

sealed record CapturedFrame(byte[] Data, int Width, int Height, bool NearlyBlack, string CursorShape = "arrow");

static class FrameCodec
{
    // GDI screen copies do not define alpha. Keep the entire capture/resize path opaque.
    public static Bitmap CreateSurface(int width, int height) => new(width, height, PixelFormat.Format24bppRgb);

    // Base64 plus JSON metadata must fit both the 8 MiB Relay and worker IPC limits.
    public const int MaxJpegBytes = 5 * 1024 * 1024;
    public static CapturedFrame Encode(Bitmap original, string cursorShape = "arrow", int maxBytes = MaxJpegBytes)
    {
        if (maxBytes < 1024 || maxBytes > MaxJpegBytes) throw new ArgumentOutOfRangeException(nameof(maxBytes));
        if ((long)original.Width * original.Height > 40_000_000) throw new IOException("화면 해상도 제한 초과");
        bool black = true;
        for (int y = 0; y < 12 && black; y++)
            for (int x = 0; x < 12 && black; x++)
            {
                Color color = original.GetPixel(x * (original.Width - 1) / 11, y * (original.Height - 1) / 11);
                black = color.R < 4 && color.G < 4 && color.B < 4;
            }
        var codec = ImageCodecInfo.GetImageEncoders().First(c => c.FormatID == ImageFormat.Jpeg.Guid);
        double scale = 1;
        while (true)
        {
            int width = Math.Max(1, (int)(original.Width * scale));
            int height = Math.Max(1, (int)(original.Height * scale));
            using var surface = CreateSurface(width, height);
            using (var graphics = Graphics.FromImage(surface))
            {
                if (width == original.Width && height == original.Height)
                    graphics.DrawImageUnscaled(original, 0, 0);
                else
                {
                    graphics.InterpolationMode = System.Drawing.Drawing2D.InterpolationMode.HighQualityBicubic;
                    graphics.PixelOffsetMode = System.Drawing.Drawing2D.PixelOffsetMode.HighQuality;
                    using var attributes = new ImageAttributes();
                    attributes.SetWrapMode(System.Drawing.Drawing2D.WrapMode.TileFlipXY);
                    graphics.DrawImage(original, new Rectangle(0, 0, width, height), 0, 0,
                        original.Width, original.Height, GraphicsUnit.Pixel, attributes);
                }
            }
            foreach (long quality in new long[] { 95, 85, 75 })
            {
                using var buffer = new MemoryStream();
                using var parameters = new EncoderParameters(1);
                parameters.Param[0] = new EncoderParameter(System.Drawing.Imaging.Encoder.Quality, quality);
                surface.Save(buffer, codec, parameters);
                if (buffer.Length <= maxBytes)
                    return new CapturedFrame(buffer.ToArray(), width, height, black, cursorShape);
            }
            if (width == 1 && height == 1) throw new IOException("화면을 전송 크기 제한에 맞출 수 없습니다.");
            scale *= .75;
        }
    }

    public static Bitmap Decode(byte[] data)
    {
        if (data.Length == 0) throw new IOException("빈 화면 데이터입니다.");
        using var buffer = new MemoryStream(data);
        using var decoded = Image.FromStream(buffer, false, true);
        if ((long)decoded.Width * decoded.Height > 40_000_000)
            throw new IOException("화면 해상도가 허용 범위를 초과했습니다.");
        return new Bitmap(decoded);
    }
}
