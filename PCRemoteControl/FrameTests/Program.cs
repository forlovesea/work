using System.Drawing.Imaging;
using System.Runtime.InteropServices;
using System.Text.Json;
using System.Reflection;
using PCRemoteControl;

static class Program
{
    [DllImport("gdi32.dll", SetLastError = true)]
    static extern bool BitBlt(IntPtr destination, int x, int y, int width, int height, IntPtr source, int sx, int sy, uint operation);
    [StructLayout(LayoutKind.Sequential)] struct BitmapInfo
    {
        public uint Size; public int Width, Height; public ushort Planes, Bits;
        public uint Compression, ImageSize; public int Xppm, Yppm; public uint Used, Important;
    }
    [DllImport("gdi32.dll")] static extern IntPtr CreateCompatibleDC(IntPtr dc);
    [DllImport("gdi32.dll")] static extern IntPtr CreateDIBSection(IntPtr dc, ref BitmapInfo info, uint usage, out IntPtr bits, IntPtr section, uint offset);
    [DllImport("gdi32.dll")] static extern IntPtr SelectObject(IntPtr dc, IntPtr obj);
    [DllImport("gdi32.dll")] static extern bool DeleteObject(IntPtr obj);
    [DllImport("gdi32.dll")] static extern bool DeleteDC(IntPtr dc);
    static void Check(bool condition, string name)
    {
        if (!condition) throw new Exception(name);
        Console.WriteLine("PASS " + name);
    }

    static void Copy(Bitmap destination)
    {
        // A native DIB is necessary: Graphics.GetHdc is intended for drawing, not reading a managed bitmap.
        var info = new BitmapInfo { Size = 40, Width = destination.Width, Height = -destination.Height, Planes = 1, Bits = 32 };
        IntPtr sh = CreateCompatibleDC(IntPtr.Zero);
        IntPtr dib = CreateDIBSection(sh, ref info, 0, out var bits, IntPtr.Zero, 0);
        if (sh == IntPtr.Zero || dib == IntPtr.Zero) throw new System.ComponentModel.Win32Exception();
        var pixels = new byte[destination.Width * destination.Height * 4];
        for (int i = 0; i < pixels.Length; i += 4) { pixels[i] = 35; pixels[i + 1] = 90; pixels[i + 2] = 230; }
        Marshal.Copy(pixels, 0, bits, pixels.Length);
        IntPtr previous = SelectObject(sh, dib);
        using var dg = Graphics.FromImage(destination);
        try
        {
            var dh = dg.GetHdc();
            try { if (!BitBlt(dh, 0, 0, destination.Width, destination.Height, sh, 0, 0, 0x00CC0020)) throw new System.ComponentModel.Win32Exception(); }
            finally { dg.ReleaseHdc(dh); }
        }
        finally { SelectObject(sh, previous); DeleteObject(dib); DeleteDC(sh); }
    }

    [STAThread]
    static int Main(string[] args)
    {
        try { if (args.Contains("--file-ui")) { FilePreview(); return 0; } if (args.Contains("--lock-state")) { Console.WriteLine("Windows session locked: " + Desktop.IsLocked()); return 0; } Run(); return 0; }
        catch (Exception ex) { Console.Error.WriteLine(ex); return 1; }
    }
    static void FilePreview()
    {
        FileTransferClient? client = null;
        client = new FileTransferClient(FileProtocol.Id(), (message, _) =>
        {
            var request = JsonSerializer.SerializeToElement(message);
            client!.Receive(JsonSerializer.SerializeToElement(new { type = "file", side = "response", session = request.GetProperty("session").GetString(),
                id = request.GetProperty("id").GetString(), ok = true,
                result = new RemoteFilePage("", new[] { new RemoteFileEntry("자료", true, 0, DateTime.UtcNow),
                    new RemoteFileEntry("설치 파일.zip", false, 32104567, DateTime.UtcNow), new RemoteFileEntry("업무 문서.pdf", false, 245678, DateTime.UtcNow) }, -1) }));
            return Task.CompletedTask;
        });
        using var ownedClient = client;
        using var form = new FileTransferForm(client) { StartPosition = FormStartPosition.Manual, Location = new Point(-30000, -30000), ShowInTaskbar = false };
        form.Show(); Application.DoEvents();
        Directory.CreateDirectory("FrameTests/obj");
        foreach (var size in new[] { new Size(900, 650), new Size(760, 520) })
        {
            form.Size = size; form.CreateControl(); form.PerformLayout();
            using var preview = new Bitmap(size.Width, size.Height);
            form.DrawToBitmap(preview, new Rectangle(Point.Empty, size));
            preview.Save($"FrameTests/obj/files-{size.Width}.png");
        }
        form.Close();
        Check(true, "file transfer form renders at normal and minimum sizes");
    }
    static void TestSessionLifecycle()
    {
        int locks = 0;
        using var target = new MainForm(true, lockTarget: () => locks++);
        const BindingFlags flags = BindingFlags.NonPublic | BindingFlags.Instance;
        typeof(MainForm).GetField("targetMode", flags)!.SetValue(target, true);
        ((NumericUpDown)typeof(MainForm).GetField("reconnectAttempts", flags)!.GetValue(target)!).Value = 3;
        var recovery = (SessionReconnect)typeof(MainForm).GetField("recovery", flags)!.GetValue(target)!;
        void Receive(string type, string reason = "requested", int reconnect_attempts = 3)
        {
            using var message = JsonDocument.Parse(JsonSerializer.Serialize(new { type, reason, reconnect_attempts, media = "relay-jpeg" }));
            ((Task)typeof(MainForm).GetMethod("HandleMessage", flags)!.Invoke(target, new object[] { message.RootElement })!).GetAwaiter().GetResult();
        }
        Receive("paired");
        Receive("ended", "connection_lost");
        Check(recovery.Active && locks == 0, "network loss waits for recovery without locking TARGET");
        Receive("paired");
        Check(!recovery.Active && locks == 0, "recovered pairing resets budget without locking");
        Receive("ended"); Receive("ended");
        Check(!recovery.Active && locks == 1, "explicit disconnect locks exactly once");
        Receive("paired", reconnect_attempts: 0);
        Receive("ended", "connection_lost");
        ((Task)typeof(MainForm).GetMethod("RecoverSession", flags)!.Invoke(target, null)!).GetAwaiter().GetResult();
        Check(!recovery.Active && locks == 2, "disabled retries finalize and lock on loss");
        using var host = new MainForm(false);
        typeof(MainForm).GetField("remoteCancelled", flags)!.SetValue(host, true);
        using var late = JsonDocument.Parse("""{"type":"paired","media":"relay-jpeg"}""");
        ((Task)typeof(MainForm).GetMethod("HandleMessage", flags)!.Invoke(host, new object[] { late.RootElement })!).GetAwaiter().GetResult();
        Check(!(bool)typeof(MainForm).GetField("paired", flags)!.GetValue(host)!, "late pairing cannot undo manual cancellation");
    }
    static void Run()
    {
        var pointer = new RemotePointer();
        Check(pointer.Press(MouseButtons.Left) && pointer.Dragging, "window border drag starts with left press");
        pointer.Press(MouseButtons.Right);
        Check(pointer.Release(MouseButtons.Right) && pointer.Dragging, "another button release preserves resize drag");
        Check(pointer.Release(MouseButtons.Left) && !pointer.Dragging, "resize drag ends on matching release");
        Check(!pointer.Release(MouseButtons.Left), "unmatched release is ignored");
        pointer.Press(MouseButtons.Left); pointer.Reset();
        Check(!pointer.Dragging, "capture loss clears remote drag state");
        Check(!pointer.Press(MouseButtons.XButton1), "unsupported buttons do not become middle clicks");
        Check(RemotePointer.CursorFor("size_we").Handle == Cursors.SizeWE.Handle &&
            RemotePointer.CursorFor("size_ns").Handle == Cursors.SizeNS.Handle &&
            RemotePointer.CursorFor("size_nwse").Handle == Cursors.SizeNWSE.Handle &&
            RemotePointer.CursorFor("size_nesw").Handle == Cursors.SizeNESW.Handle &&
            RemotePointer.CursorFor("unknown").Handle == Cursors.Default.Handle,
            "remote resize cursor directions map to native HOST cursors");
        var viewport = new Size(1000, 800);
        var remoteSize = new Size(1920, 1080);
        Check(RemotePointer.TryMap(viewport, remoteSize, new Point(500, 400), false, out var center)
            && center == new PointF(.5f, .5f), "scaled remote center maps correctly");
        Check(!RemotePointer.TryMap(viewport, remoteSize, new Point(500, 20), false, out _),
            "letterbox click cannot start remote resize");
        Check(RemotePointer.TryMap(viewport, remoteSize, new Point(1200, 900), true, out var edge)
            && edge == new PointF(1, 1), "resize drag outside viewport reaches remote edge");
        var zoomAnchor = new Point(500, 400);
        Check(RemotePointer.TryMap(viewport, remoteSize, zoomAnchor, false, 2, new PointF(.5f, .5f), zoomAnchor, out var fixedPoint)
            && fixedPoint == new PointF(.5f, .5f), "zoom keeps the selected remote point under the pointer");
        Check(RemotePointer.TryMap(viewport, remoteSize, new Point(600, 400), false, 2, new PointF(.5f, .5f), zoomAnchor, out var zoomedPoint)
            && Math.Abs(zoomedPoint.X - .55f) < .001f, "zoomed pointer mapping improves resize edge precision");
        Check(!RemotePointer.TryMap(Size.Empty, remoteSize, Point.Empty, true, out _),
            "zero size viewport cannot produce invalid input coordinates");
        TestSessionLifecycle();
        var primary = new MonitorInfo(@"\\.\DISPLAY1", 0, 0, 1920, 1080, true);
        var left = new MonitorInfo(@"\\.\DISPLAY2", -1280, 0, 1280, 1024, false);
        var above = new MonitorInfo(@"\\.\DISPLAY3", 0, -1200, 1920, 1200, false);
        var screens = new[] { primary, left, above };
        Check(MonitorInfo.Resolve(screens, left.Id) == left, "select second monitor by device identity");
        Check(MonitorInfo.Resolve(new[] { primary, above }, left.Id) == primary, "removed monitor falls back to primary");
        Check(MonitorInfo.Resolve(Array.Empty<MonitorInfo>(), null) == null, "empty monitor list is safe");
        var desktop = new Rectangle(-1280, -1200, 3200, 2280);
        Check(MonitorInfo.MapInput(left.Bounds, desktop, 0, 0).X == 0, "left monitor negative X maps to virtual desktop origin");
        Check(MonitorInfo.MapInput(above.Bounds, desktop, 1, 0) == new Point(65535, 0), "third monitor above primary maps top right correctly");
        Check(MonitorInfo.MapInput(primary.Bounds, desktop, 1, 1) == new Point(65535, 65535), "primary bottom right maps to desktop bottom right");
        Check(left.Label.StartsWith("모니터 2"), "monitor label retains Windows display number");
        // Emulate a GDI display surface with RGB color but no alpha channel.
        using var legacy = new Bitmap(3200, 1800);
        Copy(legacy);
        using var legacyResized = new Bitmap(legacy, new Size(1600, 900));
        Color legacyColor = legacyResized.GetPixel(800, 450);
        Console.WriteLine($"Legacy GDI/resize pixel: A={legacyColor.A} R={legacyColor.R} G={legacyColor.G} B={legacyColor.B}");

        using var opaque = FrameCodec.CreateSurface(3200, 1800);
        Copy(opaque);
        var rawFrame = FrameCodec.ToVideoFrame(opaque);
        int rawOffset = (450 * rawFrame.Width + 800) * 3;
        Check(rawFrame.Width == 1600 && rawFrame.Height == 900 &&
            rawFrame.Data[rawOffset] == 35 && rawFrame.Data[rawOffset + 1] == 90 && rawFrame.Data[rawOffset + 2] == 230,
            "WebRTC raw BGR frames scale correctly without JPEG encoding");
        var defaultIce = WebRtcSession.ParseIceServers(null);
        Check(defaultIce.Count == 1 && defaultIce[0].urls == "stun:stun.cloudflare.com:3478",
            "WebRTC has a default STUN server");
        var configuredIce = WebRtcSession.ParseIceServers(
            """[{"urls":"turn:turn.example.com:3478","username":"user","credential":"secret"}]""");
        Check(configuredIce.Count == 1 && configuredIce[0].urls == "turn:turn.example.com:3478" &&
            configuredIce[0].username == "user", "WebRTC accepts configured TURN credentials");
        bool badIceRejected = false;
        try { WebRtcSession.ParseIceServers("""[{"urls":"https://invalid.example.com"}]"""); }
        catch (IOException) { badIceRejected = true; }
        Check(badIceRejected, "invalid ICE server configuration is rejected");
        var frame = FrameCodec.Encode(opaque);
        using var decoded = FrameCodec.Decode(frame.Data);
        Color actual = decoded.GetPixel(800, 450);
        Check(actual.R > 190 && actual.G > 50 && actual.B < 80, "GDI RGB survives JPEG resize with undefined source alpha");
        Check(decoded.Width == 1600 && decoded.Height == 900, "4K-class frame scales to 1600 with aspect ratio");
        Check(!frame.NearlyBlack, "colored frame is not reported as black");

        byte[] json = JsonSerializer.SerializeToUtf8Bytes(new { type = "frame", data = frame.Data });
        using var message = JsonDocument.Parse(json);
        using var roundTrip = FrameCodec.Decode(message.RootElement.GetProperty("data").GetBytesFromBase64());
        Check(roundTrip.GetPixel(800, 450).R > 190, "JSON Base64 frame decodes with visible pixels");
        using var black = FrameCodec.CreateSurface(320, 180);
        using (var g = Graphics.FromImage(black)) g.Clear(Color.Black);
        var blackFrame = FrameCodec.Encode(black);
        using var decodedBlack = FrameCodec.Decode(blackFrame.Data);
        Check(blackFrame.NearlyBlack && decodedBlack.Width == 320, "black frames remain valid and carry a diagnostic flag");
        bool rejected = false;
        try { using var ignored = FrameCodec.Decode(Array.Empty<byte>()); } catch (IOException) { rejected = true; }
        Check(rejected, "empty frame rejected");
        rejected = false;
        try { using var ignored = FrameCodec.Decode(new byte[] { 1, 2, 3 }); } catch (ArgumentException) { rejected = true; }
        Check(rejected, "invalid JPEG rejected");
        using var recovered = FrameCodec.Decode(frame.Data);
        Check(recovered.Width == 1600, "valid frame decodes after malformed frame");

        // Exercise the actual HOST receive handler without opening a network connection or visible window.
        using var host = new MainForm(false);
        const BindingFlags fields = BindingFlags.NonPublic | BindingFlags.Instance;
        var handler = typeof(MainForm).GetMethod("HandleMessage", fields)!;
        void Receive(object value)
        {
            using var doc = JsonDocument.Parse(JsonSerializer.SerializeToUtf8Bytes(value));
            ((Task)handler.Invoke(host, new object[] { doc.RootElement })!).GetAwaiter().GetResult();
        }
        var view = (PictureBox)typeof(MainForm).GetField("view", fields)!.GetValue(host)!;
        var mediaChoice = (CheckBox)typeof(MainForm).GetField("useWebRtc", fields)!.GetValue(host)!;
        mediaChoice.Checked = false;
        Check((string)typeof(MainForm).GetProperty("RequestedMedia", fields)!.GetValue(host)! == "relay-jpeg",
            "external network mode advertises relay JPEG at authentication");
        mediaChoice.Checked = true;
        Check((string)typeof(MainForm).GetProperty("RequestedMedia", fields)!.GetValue(host)! == "webrtc-v1",
            "explicit high speed mode advertises WebRTC");
        typeof(MainForm).GetField("running", fields)!.SetValue(host, true);
        typeof(MainForm).GetMethod("UpdateControls", fields)!.Invoke(host, null);
        Check(!mediaChoice.Enabled, "transport preference cannot change during a relay connection");
        typeof(MainForm).GetField("running", fields)!.SetValue(host, false);
        typeof(MainForm).GetMethod("UpdateControls", fields)!.Invoke(host, null);
        Check(mediaChoice.Enabled, "transport preference can change after stopping");
        mediaChoice.Checked = false;
        Receive(new { type = "paired" });
        Check((bool)typeof(MainForm).GetField("relayFrames", fields)!.GetValue(host)! &&
            typeof(MainForm).GetField("mediaSession", fields)!.GetValue(host) == null,
            "legacy relay pairing selects JPEG without constructing WebRTC or sending rtc");
        Receive(new { type = "ended" });
        Check(!(bool)typeof(MainForm).GetField("relayFrames", fields)!.GetValue(host)!,
            "ending a session clears its negotiated transport");
        Receive(new { type = "paired", media = "relay-jpeg" });
        Check((bool)typeof(MainForm).GetField("relayFrames", fields)!.GetValue(host)!,
            "explicit relay JPEG pairing selects compatibility mode");
        typeof(MainForm).GetField("paired", fields)!.SetValue(host, true);
        Receive(new { type = "frame", data = frame.Data, cursor_shape = "size_we" });
        Check(view.Image != null && view.Image.Width == 1600 && view.Cursor.Handle == Cursors.SizeWE.Handle,
            "HOST receive handler assigns frame and remote resize cursor");
        Receive(new { type = "frame", data = Array.Empty<byte>(), capture_error = "Desktop locked" });
        Check(view.Image == null && view.Cursor.Handle == Cursors.Default.Handle &&
            ((RemoteView)view).Message.Contains("Desktop locked"), "TARGET failure replaces stale image and resets cursor");
        Receive(new { type = "frame", data = frame.Data });
        Check(view.Image != null, "HOST display recovers on next valid frame");
        typeof(MainForm).GetField("lastFrameAt", fields)!.SetValue(host, Environment.TickCount64 - 11000);
        typeof(MainForm).GetMethod("CheckFrameHealth", fields)!.Invoke(host, null);
        Check(view.Image == null && ((RemoteView)view).Message.Contains("10초"), "stale HOST frame is cleared after timeout");
        Receive(new { type = "frame", data = frame.Data });
        Check(view.Image != null, "HOST display recovers after timeout");
        Receive(new { type = "frame", monitors = screens, selected_monitor = left.Id, restart_media = true });
        var monitorPicker = (ComboBox)typeof(MainForm).GetField("monitors", fields)!.GetValue(host)!;
        Check(monitorPicker.Items.Count == 3 && ((MonitorInfo)monitorPicker.SelectedItem!).Id == left.Id,
            "HOST lists three monitors and confirms selected monitor");
        Check(view.Image == null, "monitor switch clears previous image");
        Receive(new { type = "frame", data = frame.Data, monitor = primary.Id });
        Check(view.Image == null, "late frame from previous monitor is ignored");
        Receive(new { type = "frame", data = frame.Data, monitor = left.Id });
        Check(view.Image != null, "selected monitor frame is displayed");
        typeof(MainForm).GetField("monitorSwitching", fields)!.SetValue(host, true);
        typeof(MainForm).GetField("pendingMonitor", fields)!.SetValue(host, primary.Id);
        typeof(MainForm).GetMethod("UpdateControls", fields)!.Invoke(host, null);
        typeof(MainForm).GetMethod("ClearMonitorFrame", fields)!.Invoke(host, null);
        Receive(new { type = "frame", monitors = screens, selected_monitor = left.Id, restart_media = false });
        Check((bool)typeof(MainForm).GetField("monitorSwitching", fields)!.GetValue(host)! && !monitorPicker.Enabled,
            "in-flight periodic catalog cannot acknowledge a different monitor selection");
        Receive(new { type = "frame", data = frame.Data, monitor = left.Id });
        Check(view.Image == null, "frames are blocked until selection acknowledgement");
        Receive(new { type = "frame", monitors = new[] { primary }, selected_monitor = primary.Id, restart_media = true });
        Check(monitorPicker.Items.Count == 1 && monitorPicker.Enabled, "hot unplug updates monitor selection");
        Check(typeof(MainForm).GetField("pendingMonitor", fields)!.GetValue(host) == null,
            "selection acknowledgement clears pending request");
        typeof(MainForm).GetField("monitorSwitching", fields)!.SetValue(host, true);
        typeof(MainForm).GetField("pendingMonitor", fields)!.SetValue(host, left.Id);
        Receive(new { type = "frame", monitors = new[] { primary }, selected_monitor = primary.Id, restart_media = false });
        Check(!(bool)typeof(MainForm).GetField("monitorSwitching", fields)!.GetValue(host)!,
            "removed requested display accepts primary fallback without freezing input");
        Receive(new { type = "frame", data = frame.Data, monitor = primary.Id });
        typeof(MainForm).GetField("relayFrames", fields)!.SetValue(host, false);
        Receive(new { type = "frame", data = "", capture_error = "WebRTC desktop locked", monitor = primary.Id });
        Check(view.Image == null && ((RemoteView)view).Message.Contains("WebRTC desktop locked"),
            "WebRTC capture diagnostics clear stale video through the TLS control channel");
        typeof(MainForm).GetField("relayFrames", fields)!.SetValue(host, true);
        Receive(new { type = "frame", monitors = new[] { primary }, selected_monitor = primary.Id,
            restart_media = true, secure_desktop_control = true, desktop_epoch = "locked" });
        var sas = (Button)typeof(MainForm).GetField("secureAttention", fields)!.GetValue(host)!;
        Check(sas.Enabled, "secure attention is available only for a service TARGET");
        Check(view.Image == null, "secure desktop transition clears previous screen");
        Receive(new { type = "frame", data = frame.Data, monitor = primary.Id, desktop_epoch = "locked" });
        Check((string?)typeof(MainForm).GetField("desktopEpoch", fields)!.GetValue(host) == "locked",
            "input desktop identity is taken from the displayed frame");
        Receive(new { type = "ended" });
        Check(!sas.Enabled && typeof(MainForm).GetField("desktopEpoch", fields)!.GetValue(host) == null,
            "session end clears secure desktop capability and identity");
        Check(view.Image == null, "session end clears displayed image");
        Check(monitorPicker.Items.Count == 0 && !monitorPicker.Enabled, "session end clears monitor list");
        var transferButton = (Button)typeof(MainForm).GetField("transferFiles", fields)!.GetValue(host)!;
        Receive(new { type = "paired", media = "relay-jpeg" });
        Check(!transferButton.Enabled, "file UI stays disabled for old Relay/TARGET versions");
        Receive(new { type = "ended" });
        Receive(new { type = "paired", media = "relay-jpeg", file_transfer = FileProtocol.Version, file_session = FileProtocol.Id() });
        Check(transferButton.Enabled && typeof(MainForm).GetField("fileClient", fields)!.GetValue(host) != null,
            "negotiated file capability enables HOST transfer UI");
        Receive(new { type = "ended" });
        Check(!transferButton.Enabled && typeof(MainForm).GetField("fileClient", fields)!.GetValue(host) == null,
            "session end disposes file RPC and disables transfers");
        using (var stoppedHost = new MainForm(false))
        {
            stoppedHost.StartPosition = FormStartPosition.Manual;
            stoppedHost.Location = new Point(-30000, -30000);
            stoppedHost.ShowInTaskbar = false;
            stoppedHost.Show();
            Application.DoEvents();
            typeof(MainForm).GetField("stopping", fields)!.SetValue(stoppedHost, true);
            stoppedHost.Close();
            Application.DoEvents();
            Check(stoppedHost.IsDisposed, "HOST closes after server connection has already been stopped");
        }
        // No FormClosed event for a form that was never shown.
        foreach (string timerName in new[] { "health", "heartbeat", "capture", "listing" })
            ((System.Windows.Forms.Timer)typeof(MainForm).GetField(timerName, fields)!.GetValue(host)!).Dispose();
        ((ToolTip)typeof(MainForm).GetField("passwordTip", fields)!.GetValue(host)!).Dispose();
    }
}
