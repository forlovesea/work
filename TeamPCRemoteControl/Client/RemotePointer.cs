namespace TeamPCRemoteControl;

// Track actual remote presses separately from WinForms' automatic mouse capture.
internal sealed class RemotePointer
{
    MouseButtons pressed;
    public bool Dragging => pressed != MouseButtons.None;
    public bool Press(MouseButtons button)
    {
        if (button is not (MouseButtons.Left or MouseButtons.Right or MouseButtons.Middle)) return false;
        pressed |= button;
        return true;
    }
    public bool Release(MouseButtons button)
    {
        if (button == MouseButtons.None || (pressed & button) == 0) return false;
        pressed &= ~button;
        return true;
    }
    public void Reset() => pressed = MouseButtons.None;

    public static Cursor CursorFor(string? shape) => shape switch
    {
        "size_we" => Cursors.SizeWE,
        "size_ns" => Cursors.SizeNS,
        "size_nwse" => Cursors.SizeNWSE,
        "size_nesw" => Cursors.SizeNESW,
        _ => Cursors.Default
    };

    public static RectangleF DisplayBounds(Size viewport, Size image, double zoom, PointF remoteAnchor, Point viewAnchor)
    {
        if (viewport.Width <= 0 || viewport.Height <= 0 || image.Width <= 0 || image.Height <= 0 ||
            !double.IsFinite(zoom) || zoom < 1) return RectangleF.Empty;
        double scale = Math.Min((double)viewport.Width / image.Width, (double)viewport.Height / image.Height);
        double width = image.Width * scale * zoom, height = image.Height * scale * zoom;
        double left = zoom == 1 ? (viewport.Width - width) / 2 : viewAnchor.X - remoteAnchor.X * width;
        double top = zoom == 1 ? (viewport.Height - height) / 2 : viewAnchor.Y - remoteAnchor.Y * height;
        return new RectangleF((float)left, (float)top, (float)width, (float)height);
    }

    public static bool TryMap(Size viewport, Size image, Point point, bool clamp, out PointF position) =>
        TryMap(viewport, image, point, clamp, 1, new PointF(.5f, .5f), Point.Empty, out position);

    public static bool TryMap(Size viewport, Size image, Point point, bool clamp, double zoom,
        PointF remoteAnchor, Point viewAnchor, out PointF position)
    {
        position = default;
        var bounds = DisplayBounds(viewport, image, zoom, remoteAnchor, viewAnchor);
        if (bounds.IsEmpty) return false;
        double x = (point.X - bounds.Left) / bounds.Width;
        double y = (point.Y - bounds.Top) / bounds.Height;
        if (!clamp && (x < 0 || x > 1 || y < 0 || y > 1)) return false;
        position = new PointF((float)Math.Clamp(x, 0, 1), (float)Math.Clamp(y, 0, 1));
        return true;
    }
}
