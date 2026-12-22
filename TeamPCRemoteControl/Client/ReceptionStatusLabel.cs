namespace TeamPCRemoteControl;

sealed class ReceptionStatusLabel : Label
{
    Color indicator = Color.Gray;
    public Color Indicator
    {
        get => indicator;
        set { if (indicator == value) return; indicator = value; Invalidate(); }
    }

    public ReceptionStatusLabel()
    {
        SetStyle(ControlStyles.OptimizedDoubleBuffer | ControlStyles.AllPaintingInWmPaint, true);
    }

    protected override void OnTextChanged(EventArgs e)
    {
        Indicator = Color.Gray;
        base.OnTextChanged(e);
    }

    protected override void OnPaint(PaintEventArgs e)
    {
        float scale = DeviceDpi / 96f;
        int diameter = (int)(10 * scale);
        e.Graphics.SmoothingMode = System.Drawing.Drawing2D.SmoothingMode.AntiAlias;
        using var brush = new SolidBrush(indicator);
        e.Graphics.FillEllipse(brush, 10 * scale, (Height - diameter) / 2f, diameter, diameter);
        int left = (int)(28 * scale);
        TextRenderer.DrawText(e.Graphics, Text, Font, new Rectangle(left, 0, Math.Max(0, Width - left - 8), Height),
            ForeColor, TextFormatFlags.VerticalCenter | TextFormatFlags.SingleLine | TextFormatFlags.EndEllipsis);
    }
}
