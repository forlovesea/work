using System.Text.Json;

namespace PCRemoteControl;
sealed class RemoteView : PictureBox
{
    string message = "HOST에서 TARGET을 선택한 뒤 원격접속을 누르세요.";
    double zoom = 1;
    PointF remoteAnchor = new(.5f, .5f);
    Point viewAnchor;
    public string Message { get => message; set { message = value; Invalidate(); } }
    public bool TryMap(Point point, bool clamp, out PointF position)
    {
        if (Image == null) { position = default; return false; }
        return RemotePointer.TryMap(ClientSize, Image.Size, point, clamp, zoom, remoteAnchor, viewAnchor, out position);
    }
    public void ZoomAt(Point point, int wheelDelta)
    {
        if (Image == null || wheelDelta == 0 ||
            !RemotePointer.TryMap(ClientSize, Image.Size, point, zoom > 1, zoom, remoteAnchor, viewAnchor, out var anchor))
            return;
        double next = Math.Clamp(zoom * (wheelDelta > 0 ? 1.5 : 1 / 1.5), 1, 4);
        if (next == 1) { ResetZoom(); return; }
        zoom = next;
        remoteAnchor = anchor;
        viewAnchor = point;
        Invalidate();
    }
    public void ResetZoom()
    {
        zoom = 1;
        remoteAnchor = new PointF(.5f, .5f);
        viewAnchor = Point.Empty;
        Invalidate();
    }
    public RemoteView()
    {
        SetStyle(ControlStyles.Selectable | ControlStyles.ResizeRedraw, true);
        // Forward every physical press, including the second press of a double click.
        SetStyle(ControlStyles.StandardDoubleClick, false);
        TabStop = true;
    }
    protected override bool IsInputKey(Keys keyData) => true;
    protected override void OnPaint(PaintEventArgs pe)
    {
        base.OnPaint(pe);
        if (Image == null)
            TextRenderer.DrawText(pe.Graphics, message, Font, Rectangle.Inflate(ClientRectangle, -24, -24),
                DarkTheme.Ink, TextFormatFlags.HorizontalCenter | TextFormatFlags.VerticalCenter | TextFormatFlags.WordBreak);
        else if (zoom > 1)
        {
            var state = pe.Graphics.Save();
            try
            {
                pe.Graphics.Clear(BackColor);
                pe.Graphics.InterpolationMode = System.Drawing.Drawing2D.InterpolationMode.HighQualityBicubic;
                pe.Graphics.DrawImage(Image, RemotePointer.DisplayBounds(ClientSize, Image.Size, zoom, remoteAnchor, viewAnchor));
                var hint = new Rectangle(8, 8, 250, 28);
                using var background = new SolidBrush(Color.FromArgb(210, 20, 24, 31));
                pe.Graphics.FillRectangle(background, hint);
                TextRenderer.DrawText(pe.Graphics, $"확대 {zoom:0.0}× · Ctrl+휠 · Ctrl+0 원래 크기",
                    Font, hint, DarkTheme.Ink, TextFormatFlags.VerticalCenter | TextFormatFlags.NoPadding);
            }
            finally { pe.Graphics.Restore(state); }
        }
    }
}
sealed class MainForm : Form
{
    readonly TextBox server = new() { Width = 190, Text = "61.105.141.21", PlaceholderText = "relay.example.com" };
    readonly TextBox connectAddress = new() { Width = 190, MaxLength = 45, PlaceholderText = "선택: 10.0.0.3" };
    readonly NumericUpDown port = new() { Minimum = 1, Maximum = 65535, Value = 61000, Width = 75 };
    readonly TextBox password = new() { Text = "jjh1234", UseSystemPasswordChar = true, Width = 100 };
    readonly Button passwordEye = new() { AccessibleName = "비밀번호 표시", FlatStyle = FlatStyle.Flat };
    readonly ToolTip passwordTip = new();
    readonly TextBox targetName = new() { Text = Environment.MachineName, Width = 150, MaxLength = 80 };
    readonly CheckBox useWebRtc = new() { Text = "WebRTC 고속 화면 (사내망/TURN 설정 시)", AutoSize = true, Checked = false };
    readonly NumericUpDown reconnectAttempts = new() { Minimum = 0, Maximum = 10, Value = 3, Width = 55, AccessibleName = "재접속 횟수" };
    readonly SessionReconnect recovery = new();
    readonly Action lockTarget;
    readonly List<Button> captureButtons = new();
    string? desiredTarget, resumeToken;
    int negotiatedAttempts = 3;
    bool targetSessionOpen, stopping, closing, closeRequested, recoveryBusy, remoteCancelled;
    Task? stopOperation;

    string RequestedMedia => useWebRtc.Checked ? "webrtc-v1" : "relay-jpeg";
    readonly ComboBox role = new() { DropDownStyle = ComboBoxStyle.DropDownList, Width = 100 };
    readonly AppButton start = new() { Text = "서버 연결", AutoSize = true, Variant = AppButtonVariant.Primary };
    readonly AppButton stop = new() { Text = "연결 중지", AutoSize = true, Enabled = false };
    readonly AppButton refresh = new() { Text = "목록 새로고침", AutoSize = true };
    readonly AppButton connect = new() { Text = "원격접속", AutoSize = true, Variant = AppButtonVariant.Primary };
    readonly AppButton disconnect = new() { Text = "원격접속 종료", AutoSize = true };
    readonly AppButton full = new() { Text = "전체 화면 (F11)", AutoSize = true };
    readonly AppButton secureAttention = new() { Text = "Ctrl+Alt+Del 보내기", AutoSize = true, Enabled = false };
    readonly AppButton transferFiles = new() { Text = "파일 업로드 / 다운로드", AutoSize = true, Enabled = false };
    readonly AppButton copyRemoteScreen = new() { Text = "HOST로 화면 복사", AutoSize = true, Enabled = false };
    readonly ToolTip transferTip = new();
    readonly AppButton sharedFolder = new() { Text = "TARGET 공유 폴더 열기", AutoSize = true };
    readonly AppButton selectSharedFolder = new() { Text = "공유 폴더 선택...", AutoSize = true };
    readonly Label sharedFolderPath = new() { AutoSize = true, MaximumSize = new Size(215, 0) };
    static string DefaultShareDirectory => Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "PCRemoteControl", "Files");
    string shareDirectory = DefaultShareDirectory;
    FileTransferClient? fileClient;
    FileTransferServer? fileServer;
    FileTransferForm? fileForm;
    string? fileSession;
    string? desktopEpoch;
    bool serviceTarget;
    readonly ReceptionStatusLabel status = new() { Dock = DockStyle.Bottom, Height = 32, Text = "서버 주소를 입력하세요.", Padding = new Padding(8) };
    readonly ListBox targets = new() { Dock = DockStyle.Fill, DisplayMember = "Label" };
    readonly ComboBox monitors = new() { DropDownStyle = ComboBoxStyle.DropDownList, DisplayMember = "Label", Width = 190, DropDownWidth = 300, AccessibleName = "TARGET 모니터 선택" };
    MonitorInfo[] localMonitors = Array.Empty<MonitorInfo>();
    MonitorInfo? activeMonitor;
    string? remoteMonitor;
    string? pendingMonitor;
    bool monitorSubscribed, monitorBusy, monitorSwitching;
    readonly Panel side = new() { Dock = DockStyle.Left, Width = 250 };
    readonly FlowLayoutPanel settings = new() { Dock = DockStyle.Top, AutoSize = true, AutoSizeMode = AutoSizeMode.GrowAndShrink, Padding = new Padding(10) };
    readonly RemoteView view = new() { Dock = DockStyle.Fill, BackColor = Color.FromArgb(25, 28, 34), SizeMode = PictureBoxSizeMode.Zoom };
    readonly System.Windows.Forms.Timer heartbeat = new() { Interval = 10000 };
    readonly System.Windows.Forms.Timer capture = new() { Interval = 50 };
    readonly System.Windows.Forms.Timer listing = new() { Interval = 5000 };
    readonly string settingsFile = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "PCRemoteControl", "settings.json");
    string id = Guid.NewGuid().ToString("N");
    CancellationTokenSource? lifetime;
    Connection? connection;
    WebRtcSession? mediaSession;
    bool paired, sendingFrame, fullScreen, running, targetMode, relayFrames;
    Rectangle oldBounds;
    FormWindowState oldState;
    long lastMove;
    readonly RemotePointer pointer = new();
    long sentFramesAt;
    long lastFrameAt, pairedAt, receivedFrames, sentFrames, nextCaptureAt;
    int sessionGeneration;
    string? captureError;
    readonly System.Windows.Forms.Timer health = new() { Interval = 2000 };
    readonly string? watchdogFolder;
    readonly bool fixedTarget;
    readonly NotifyIcon trayIcon = new() { Text = "PCRemoteControl TARGET" };
    readonly ContextMenuStrip trayMenu = new();
    bool? minimizeToTray;
    bool handlingMinimize;
    FormWindowState restoreState = FormWindowState.Normal;
    void WriteHealth(string state)
    {
        if (watchdogFolder == null) return;
        try { File.WriteAllText(Path.Combine(watchdogFolder, "health"), state); }
        catch (IOException) { }
        catch (UnauthorizedAccessException) { }
    }
    record Target(string Id, string Name, string State) { public string Label => $"{Name} [{(State == "busy" ? "사용 중" : "연결 가능")}]"; }

    public MainForm(bool target, bool autoConnect = false, string? watchdogFolder = null, Action? lockTarget = null)
    {
        this.lockTarget = lockTarget ?? Desktop.Lock;
        this.watchdogFolder = watchdogFolder;
        fixedTarget = target;
        Text = "PCRemoteControl v0.4.1 · Windows HOST / TARGET";
        Size = new Size(1180, 780); MinimumSize = new Size(800, 500); KeyPreview = true;
        role.Items.AddRange(new object[] { "HOST", "TARGET" }); role.SelectedIndex = target ? 1 : 0;
        LoadSettings();
        if (target)
        {
            try { password.Text = TargetRecovery.Load() ?? password.Text; }
            catch (Exception) { autoConnect = false; status.Text = "저장 비밀번호 복구 실패 · 비밀번호를 다시 입력하세요."; }
        }
        health.Tick += async (_, _) => { WriteHealth(running ? "running" : "paused"); CheckFrameHealth(); await RecoverSession(); };
        WriteHealth("paused"); health.Start();
        Shown += async (_, _) => { if (target && autoConnect) await Start(); };
        var passwordGroup = new FlowLayoutPanel { AutoSize = true, AutoSizeMode = AutoSizeMode.GrowAndShrink, WrapContents = false, Margin = Padding.Empty };
        passwordGroup.Controls.AddRange(new Control[] { password, passwordEye });
        settings.Controls.AddRange(new Control[] { new Label { Text = "Relay 주소", AutoSize = true }, server, port, role, new Label { Text = "비밀번호", AutoSize = true }, passwordGroup, new Label { Text = "TARGET 이름", AutoSize = true }, targetName, start, stop });
        settings.Controls.Add(useWebRtc);
        settings.Controls.Add(new Label { Text = "접속 IP (선택)", AutoSize = true });
        settings.Controls.Add(connectAddress);
        settings.Controls.Add(new Label { Text = "빈칸이면 Relay 주소로 접속 · 인증서는 Relay 주소로 검증", AutoSize = true });
        settings.Controls.Add(sharedFolderPath);
        settings.Controls.AddRange(new Control[] { sharedFolder, selectSharedFolder });
        UpdateSharedFolderPath();
        sharedFolder.Click += (_, _) =>
        {
            try { Directory.CreateDirectory(shareDirectory); System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo(shareDirectory) { UseShellExecute = true }); }
            catch (Exception ex) { status.Text = "공유 폴더 열기 실패: " + ex.Message; }
        };
        selectSharedFolder.Click += (_, _) =>
        {
            using var dialog = new FolderBrowserDialog
            {
                Description = "HOST와 파일을 주고받을 TARGET 공유 폴더를 선택하세요.",
                UseDescriptionForTitle = true,
                SelectedPath = Directory.Exists(shareDirectory) ? shareDirectory : Environment.GetFolderPath(Environment.SpecialFolder.UserProfile),
                ShowNewFolderButton = true
            };
            if (dialog.ShowDialog(this) != DialogResult.OK) return;
            try
            {
                string previous = shareDirectory;
                shareDirectory = NormalizeShareDirectory(dialog.SelectedPath);
                try { SaveSettings(); }
                catch (Exception ex) when (ex is IOException or UnauthorizedAccessException or ArgumentException or JsonException)
                { shareDirectory = previous; throw; }
                UpdateSharedFolderPath();
                status.Text = "TARGET 공유 폴더가 설정되었습니다.";
            }
            catch (Exception ex) when (ex is IOException or UnauthorizedAccessException or ArgumentException or JsonException)
            {
                UpdateSharedFolderPath();
                status.Text = "공유 폴더 설정 실패: " + ex.Message;
            }
        };
        settings.Controls.Add(new Label { Text = "재접속 횟수 (0=사용 안 함)", AutoSize = true });
        settings.Controls.Add(reconnectAttempts);
        var actions = new FlowLayoutPanel { Dock = DockStyle.Top, AutoSize = true, AutoSizeMode = AutoSizeMode.GrowAndShrink, Padding = new Padding(10) };
        actions.Controls.AddRange(new Control[] { refresh, connect, disconnect, full, new Label { Text = "TARGET 모니터", AutoSize = true }, monitors });
        actions.Controls.Add(secureAttention);
        actions.Controls.Add(transferFiles);
        transferFiles.Click += (_, _) =>
        {
            if (fileClient == null) return;
            if (fileForm != null && !fileForm.IsDisposed) { fileForm.Activate(); return; }
            if (fileClient.IsBusy) { status.Text = "이전 파일 전송을 정리 중입니다. 잠시 후 다시 여세요."; return; }
            fileForm = new FileTransferForm(fileClient); fileForm.Show(this);
        };
        copyRemoteScreen.Click += (_, _) => CopyRemoteScreenToClipboard();
        foreach (var item in new[] { ("전체 캡처 (PrtSc)", "screen"), ("현재 창 (Alt+PrtSc)", "window"),
            ("캡처 저장 (Win+PrtSc)", "save"), ("영역 캡처 (Win+Shift+S)", "region") })
        {
            var button = new AppButton { Text = item.Item1, AutoSize = true };
            button.Click += async (_, _) =>
            {
                if (!paired || targetMode || monitorSwitching || view.Image == null) return;
                await Send(new { type = "input", action = "capture_shortcut", shortcut = item.Item2, monitor = remoteMonitor, desktop_epoch = desktopEpoch });
                view.Focus();
            };
            captureButtons.Add(button); actions.Controls.Add(button);
        }
        actions.Controls.Add(copyRemoteScreen);
        actions.Controls.Add(new Label { Text = "Ctrl+휠: 원격 화면 확대/축소 · Ctrl+0: 원래 크기\n캡처 키는 TARGET으로 전송됩니다. Fn은 전송할 수 없습니다.\nHOST 클립보드 복사는 ‘HOST로 화면 복사’를 사용하세요.", AutoSize = true });
        actions.FlowDirection = FlowDirection.TopDown; actions.WrapContents = false;
        side.Padding = new Padding(10);
        side.Controls.Add(targets); side.Controls.Add(actions);
        Controls.Add(view); Controls.Add(side); Controls.Add(settings); Controls.Add(status);
        DarkTheme.Apply(this);
        passwordEye.MinimumSize = Size.Empty;
        passwordEye.Size = new Size(34, password.PreferredHeight);
        passwordEye.Padding = Padding.Empty;
        passwordEye.Margin = new Padding(0, password.Margin.Top, 3, 3);
        passwordTip.SetToolTip(passwordEye, "비밀번호 표시");
        passwordEye.Click += (_, _) =>
        {
            password.UseSystemPasswordChar = !password.UseSystemPasswordChar;
            string action = password.UseSystemPasswordChar ? "비밀번호 표시" : "비밀번호 숨기기";
            passwordEye.AccessibleName = action;
            passwordTip.SetToolTip(passwordEye, action);
            passwordEye.Invalidate();
        };
        passwordEye.Paint += (_, e) =>
        {
            e.Graphics.SmoothingMode = System.Drawing.Drawing2D.SmoothingMode.AntiAlias;
            float x = passwordEye.ClientSize.Width / 2f, y = passwordEye.ClientSize.Height / 2f;
            using var pen = new Pen(passwordEye.Enabled ? DarkTheme.Ink : SystemColors.GrayText, 1.6f);
            e.Graphics.DrawBezier(pen, x - 10, y, x - 4, y - 9, x + 4, y - 9, x + 10, y);
            e.Graphics.DrawBezier(pen, x - 10, y, x - 4, y + 9, x + 4, y + 9, x + 10, y);
            e.Graphics.DrawEllipse(pen, x - 3, y - 3, 6, 6);
            if (password.UseSystemPasswordChar) e.Graphics.DrawLine(pen, x - 10, y + 8, x + 10, y - 8);
        };
        status.Height = 46; status.BackColor = DarkTheme.Surface;
        view.BackColor = DarkTheme.Editor;
        foreach (Control action in actions.Controls) { action.AutoSize = false; action.Width = 190; action.Height = Math.Max(30, action.PreferredSize.Height); }
        start.Click += async (_, _) => await Start();
        stop.Click += async (_, _) => await Stop();
        refresh.Click += async (_, _) => await Send(new { type = "list" });
        connect.Click += async (_, _) => { if (targets.SelectedItem is Target t) { remoteCancelled = false; desiredTarget = t.Id; await Send(new { type = "connect", id = t.Id }); } };
        disconnect.Click += async (_, _) => await DisconnectRemote();
        full.Click += (_, _) => ToggleFull();
        secureAttention.Click += async (_, _) => { if (paired && serviceTarget) await Send(new { type = "input", action = "sas" }); };
        monitors.SelectionChangeCommitted += async (_, _) =>
        {
            if (monitors.SelectedItem is not MonitorInfo selected || selected.Id == remoteMonitor) return;
            pendingMonitor = selected.Id;
            monitorSwitching = true; UpdateControls();
            await ReleaseRemoteInput();
            ClearMonitorFrame();
            await Send(new { type = "input", action = "select_monitor", monitor = selected.Id });
        };
        heartbeat.Tick += async (_, _) => await Send(new { type = "ping" });
        listing.Tick += async (_, _) =>
        {
            if (!targetMode && connection != null) await Send(new { type = "list" });
            if (targetMode && paired && monitorSubscribed) await PublishMonitors();
        };
        capture.Tick += async (_, _) => await CaptureFrame();
        view.MouseDown += async (_, e) =>
        {
            view.Focus();
            if (!CanInput || view.Image == null ||
                !view.TryMap(e.Location, false, out PointF mappedPosition)) return;
            if (!pointer.Press(e.Button)) return;
            view.Capture = true;
            await Mouse(e, true);
        };
        view.MouseUp += async (_, e) =>
        {
            if (!pointer.Release(e.Button)) return;
            // Queue the release before dropping capture; do not change capture after an await.
            var sending = Mouse(e, false);
            view.Capture = pointer.Dragging;
            await sending;
        };
        view.MouseCaptureChanged += async (_, _) =>
        {
            if (!view.Capture && pointer.Dragging) await ReleaseRemoteInput();
        };
        view.MouseMove += async (_, e) =>
        {
            long interval = pointer.Dragging ? 16 : 35;
            if (Environment.TickCount64 - lastMove >= interval) { lastMove = Environment.TickCount64; await Mouse(e, null); }
        };
        view.MouseWheel += async (_, e) =>
        {
            if ((ModifierKeys & Keys.Control) != 0 && CanInput) { view.ZoomAt(e.Location, e.Delta); return; }
            await Mouse(e, null, e.Delta);
        };
        KeyDown += async (_, e) =>
        {
            if (CanInput && e.Control && (e.KeyCode == Keys.D0 || e.KeyCode == Keys.NumPad0))
            { view.ResetZoom(); e.SuppressKeyPress = true; return; }
            if (e.KeyCode == Keys.F11) { ToggleFull(); e.SuppressKeyPress = true; return; }
            if (e.KeyCode == Keys.Escape && fullScreen) { ToggleFull(); e.SuppressKeyPress = true; return; }
            if (CanInput) { e.SuppressKeyPress = true; await Send(new { type = "input", action = "key", key = (int)e.KeyCode, down = true, monitor = remoteMonitor, desktop_epoch = desktopEpoch }); }
        };
        KeyUp += async (_, e) =>
        {
            if (CanInput && e.Control && (e.KeyCode == Keys.D0 || e.KeyCode == Keys.NumPad0))
            { e.SuppressKeyPress = true; return; }
            if (CanInput && e.KeyCode != Keys.F11)
            { e.SuppressKeyPress = true; await Send(new { type = "input", action = "key", key = (int)e.KeyCode, down = false, monitor = remoteMonitor, desktop_epoch = desktopEpoch }); }
        };
        view.LostFocus += async (_, _) => await ReleaseRemoteInput();
        Deactivate += async (_, _) => await ReleaseRemoteInput();
        trayIcon.Icon = Icon ?? SystemIcons.Application;
        trayMenu.Items.Add("창 열기", null, (_, _) => RestoreFromTray());
        trayMenu.Items.Add("종료", null, (_, _) => Close());
        trayIcon.ContextMenuStrip = trayMenu;
        trayIcon.DoubleClick += (_, _) => RestoreFromTray();
        Resize += (_, _) => HandleMinimize();
        FormClosing += async (_, e) =>
        {
            if (closing) return;
            if (closeRequested) { e.Cancel = true; return; }
            if (stopping && stopOperation == null)
            {
                health.Stop(); WriteHealth("stopped"); closing = true;
                return;
            }
            e.Cancel = true;
            closeRequested = true;
            await Stop();
            health.Stop(); WriteHealth("stopped"); closing = true; Close();
        };
        FormClosed += (_, _) => { trayIcon.Visible = false; trayIcon.Dispose(); trayMenu.Dispose(); passwordTip.Dispose(); transferTip.Dispose(); health.Dispose(); heartbeat.Dispose(); capture.Dispose(); listing.Dispose(); view.Image?.Dispose(); };
        role.SelectedIndexChanged += (_, _) => UpdateControls();
        UpdateControls();
    }
    void HandleMinimize()
    {
        if (handlingMinimize) return;
        if (WindowState != FormWindowState.Minimized) { restoreState = WindowState; return; }
        if (role.SelectedIndex != 1) return;
        handlingMinimize = true;
        try
        {
            if (minimizeToTray == null)
            {
                WindowState = restoreState;
                minimizeToTray = MessageBox.Show(this,
                    "아이콘 트레이로 옮기시겠습니까?\n선택한 방식은 프로그램을 종료할 때까지 적용됩니다.",
                    "TARGET 최소화", MessageBoxButtons.YesNo, MessageBoxIcon.Question) == DialogResult.Yes;
                WindowState = FormWindowState.Minimized;
            }
            if (minimizeToTray == true) { trayIcon.Visible = true; Hide(); }
        }
        finally { handlingMinimize = false; }
    }
    void RestoreFromTray()
    {
        Show();
        WindowState = restoreState;
        trayIcon.Visible = false;
        Activate();
    }
    void ShowReception(int width, int height, bool dark = false)
    {
        string text = $"화면 수신 상태: 해상도 {width}×{height} · " + (dark
            ? "검은 화면 감지 · TARGET의 잠금·모니터·RDP 상태를 확인하세요."
            : "정상 수신 · 화면 클릭 후 제어 · F11 전체화면");
        if (status.Text != text) status.Text = text;
        status.Indicator = dark ? Color.Orange : Color.MediumSeaGreen;
    }
    bool CanInput => paired && !targetMode && !monitorSwitching && view.Focused && view.Image != null;
    async Task ReleaseRemoteInput()
    {
        pointer.Reset();
        view.Capture = false;
        if (paired && !targetMode) await Send(new { type = "input", action = "release" });
    }
    void UpdateSharedFolderPath() => sharedFolderPath.Text = "공유 위치: " + shareDirectory;
    static string NormalizeShareDirectory(string path)
    {
        string normalized = SharedFolderPath.Normalize(path);
        string appData = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "PCRemoteControl");
        SharedFolderPath.EnsureDoesNotContain(normalized, appData, "PCRemoteControl 설정 폴더 또는 그 상위 폴더는 공유할 수 없습니다.");
        return normalized;
    }
    void CopyRemoteScreenToClipboard()
    {
        if (!paired || targetMode) return;
        if (view.Image == null) { status.Text = "복사할 TARGET 화면이 아직 수신되지 않았습니다."; return; }
        try
        {
            using var image = new Bitmap(view.Image);
            Clipboard.SetImage(image);
            status.Text = $"TARGET 화면 {image.Width}×{image.Height}을 HOST 클립보드에 복사했습니다.";
        }
        catch (System.Runtime.InteropServices.ExternalException ex)
        {
            status.Text = "HOST 클립보드 복사 실패: " + ex.Message;
        }
    }
    void UpdateControls()
    {
        bool isTarget = role.SelectedIndex == 1;
        monitors.Enabled = !isTarget && paired && monitors.Items.Count > 0 && !monitorSwitching;
        refresh.Enabled = connect.Enabled = !isTarget && connection != null && !paired && !recovery.Active;
        transferFiles.Enabled = !isTarget && paired && fileClient != null;
        transferTip.SetToolTip(transferFiles, isTarget
            ? "파일 전송은 HOST에서 TARGET에 원격접속한 뒤 사용할 수 있습니다."
            : !paired
                ? "먼저 TARGET을 선택하고 원격접속하세요."
                : fileClient == null
                    ? "파일 전송 협상 실패: HOST와 TARGET v0.3.6 이상, 파일 전송을 지원하는 Relay가 필요합니다."
                    : "업로드는 HOST 파일을 TARGET 공유 폴더로 보냅니다. 다운로드는 TARGET 파일을 선택해 HOST에 저장합니다.");
        copyRemoteScreen.Enabled = !isTarget && paired;
        sharedFolder.Visible = isTarget;
        selectSharedFolder.Visible = sharedFolderPath.Visible = isTarget;
        selectSharedFolder.Enabled = !running;
        reconnectAttempts.Enabled = !running;
        foreach (var button in captureButtons) button.Enabled = paired && !isTarget && !monitorSwitching;
        disconnect.Enabled = paired || recovery.Active; full.Enabled = !isTarget;
        secureAttention.Enabled = paired && !isTarget && serviceTarget;
        targetName.Enabled = isTarget && !running;
        role.Enabled = server.Enabled = connectAddress.Enabled = port.Enabled = password.Enabled = !running;
        useWebRtc.Enabled = !running;
        if (fixedTarget) role.Enabled = false;
        start.Enabled = !running; stop.Enabled = running;
    }
    void LoadSettings()
    {
        try
        {
            using var doc = JsonDocument.Parse(File.ReadAllText(settingsFile));
            var s = doc.RootElement;
            server.Text = s.GetProperty("server").GetString(); port.Value = s.GetProperty("port").GetInt32();
            connectAddress.Text = s.TryGetProperty("connectAddress", out var address) && address.ValueKind == JsonValueKind.String ? address.GetString() : "";
            id = s.GetProperty("id").GetString()!; targetName.Text = s.GetProperty("name").GetString();
            reconnectAttempts.Value = s.TryGetProperty("reconnectAttempts", out var retries) && retries.ValueKind == JsonValueKind.Number && retries.TryGetInt32(out int count) ? Math.Clamp(count, 0, 10) : 3;
            useWebRtc.Checked = s.TryGetProperty("useWebRtc", out var mediaPreference) && mediaPreference.ValueKind == JsonValueKind.True;
            if (s.TryGetProperty("sharedDirectory", out var share) && share.ValueKind == JsonValueKind.String)
            {
                string path = NormalizeShareDirectory(share.GetString()!);
                if (Directory.Exists(path)) shareDirectory = path;
            }
            UpdateSharedFolderPath();
        }
        catch (Exception ex) when (ex is IOException or JsonException or ArgumentException or KeyNotFoundException)
        { shareDirectory = DefaultShareDirectory; UpdateSharedFolderPath(); }
    }
    void SaveSettings()
    {
        Directory.CreateDirectory(Path.GetDirectoryName(settingsFile)!);
        File.WriteAllText(settingsFile, JsonSerializer.Serialize(new
        {
            server = server.Text.Trim(), port = (int)port.Value, id, name = targetName.Text,
            connectAddress = connectAddress.Text.Trim(),
            useWebRtc = useWebRtc.Checked, reconnectAttempts = (int)reconnectAttempts.Value,
            sharedDirectory = shareDirectory
        }));
    }
    async Task Start()
    {
        if (running) return;
        if (!string.IsNullOrWhiteSpace(connectAddress.Text) && !System.Net.IPAddress.TryParse(connectAddress.Text.Trim(), out _)) { status.Text = "접속 IP에는 올바른 IP 주소를 입력하세요 (예: 10.0.0.3)."; return; }
        if (string.IsNullOrWhiteSpace(server.Text) || string.IsNullOrWhiteSpace(password.Text) || string.IsNullOrWhiteSpace(targetName.Text)) { status.Text = "서버 주소, 비밀번호, TARGET 이름을 확인하세요."; return; }
        if (port.Value >= 55000 && port.Value <= 60000) { status.Text = "55000~60000은 기존 스마트폰용 예약 포트입니다. 기본 61000을 사용하세요."; return; }
        try
        {
            SaveSettings();
            if (role.SelectedIndex == 1) TargetRecovery.Save(password.Text);
        }
        catch (Exception ex) { status.Text = "설정 저장 실패: " + ex.Message; return; }
        lifetime = new(); var token = lifetime.Token; running = true; stopping = false;
        targetMode = role.SelectedIndex == 1; negotiatedAttempts = (int)reconnectAttempts.Value;
        resumeToken = null; int failures = 0;
        UpdateControls(); WriteHealth("running");
        do
        {
            bool resuming = recovery.Active;
            if (resuming)
            {
                while (recovery.Active && !recovery.TryAttempt(Environment.TickCount64) && !token.IsCancellationRequested)
                {
                    if (recovery.Exhausted(Environment.TickCount64)) { FinishRemoteSession(); break; }
                    try { await Task.Delay(100, token); } catch (OperationCanceledException) { break; }
                }
                if (!recovery.Active || token.IsCancellationRequested) break;
                status.Text = $"서버 재접속 {recovery.Used}/{recovery.Limit}회 시도 중…";
            }
            using var c = new Connection();
            try
            {
                if (!resuming) status.Text = failures == 0 ? "Relay 서버 연결 중…" : $"서버 재접속 {failures}/{reconnectAttempts.Value}회 시도 중…";
                if (resuming && resumeToken == null) throw new LoginException("자동 재접속에는 v0.3.6 Relay가 필요합니다. 서버 연결을 다시 눌러 인증하세요.");
                await c.Open(server.Text.Trim(), (int)port.Value,
                    new { type = "hello", role = targetMode ? "target" : "host", password = password.Text,
                        id, name = targetName.Text, media = RequestedMedia, file_transfer = FileProtocol.Version, resume_token = resumeToken, reconnect_attempts = (int)reconnectAttempts.Value },
                    RequestEmailCode, token, automaticReconnect: resumeToken != null, connectAddress: connectAddress.Text);
                resumeToken = c.ResumeToken;
                connection = c; heartbeat.Start(); listing.Start(); capture.Start(); UpdateControls();
                if (!recovery.Active)
                {
                    failures = 0;
                    status.Text = targetMode ? "TARGET 연결 유지 중 · HOST 접속 대기" : "인증 완료 · TARGET을 선택하고 원격접속을 누르세요.";
                }
                if (!targetMode)
                {
                    await c.Send(new { type = "list" }, token);
                    if (recovery.Active && desiredTarget != null) await c.Send(new { type = "connect", id = desiredTarget }, token);
                }
                while (!token.IsCancellationRequested) await HandleMessage(await c.Read(token));
            }
            catch (RelayCertificateException ex)
            {
                DiagnosticLog.Write("certificate", ex.Message);
                status.Text = ex.Message; lifetime.Cancel();
            }
            catch (LoginException ex) { status.Text = ex.Message; lifetime.Cancel(); }
            catch (Exception ex)
            {
                if (!token.IsCancellationRequested)
                {
                    DiagnosticLog.Write("connection", ex.GetType().Name + ": " + ex.Message);
                    status.Text = "통신 끊김: " + ex.Message;
                    if (paired || recovery.Active) BeginRecovery();
                    else failures++;
                }
            }
            finally
            {
                connection = null; heartbeat.Stop(); listing.Stop(); capture.Stop();
                if (token.IsCancellationRequested || stopping) FinishRemoteSession();
                else                 EndSession();
                targets.Items.Clear(); UpdateControls();
            }
            if (token.IsCancellationRequested || stopping) break;
            if (recovery.Active) continue;
            if (failures > (int)reconnectAttempts.Value) break;
            // A first authentication may require email; automatic retries never silently bypass it.
            try { await Task.Delay(SessionReconnect.DelayMilliseconds, token); } catch (OperationCanceledException) { break; }
        } while (!token.IsCancellationRequested);
        FinishRemoteSession(); resumeToken = null; running = false; WriteHealth("paused"); UpdateControls();
    }
    string? RequestEmailCode(CancellationToken token)
    {
        status.Text = "비밀번호 확인 완료 · 이메일 인증 대기 중";
        using var dialog = new EmailVerificationDialog(token);
        return dialog.ShowDialog(this) == DialogResult.OK ? dialog.Code : null;
    }
    async Task DisconnectRemote()
    {
        remoteCancelled = true;
        bool hadSession = paired || recovery.Active;
        bool finished = FinishRemoteSession();
        if (hadSession) await Send(new { type = "disconnect" });
        if (finished) status.Text = "원격접속 종료 · TARGET 잠금 요청";
        UpdateControls();
    }
    async Task Stop()
    {
        if (stopOperation != null) { await stopOperation; return; }
        if (stopping) return;
        stopping = true; WriteHealth("paused");
        Task operation = StopCore();
        stopOperation = operation;
        try { await operation; }
        finally { if (ReferenceEquals(stopOperation, operation)) stopOperation = null; }
    }
    async Task StopCore()
    {
        await DisconnectRemote();
        lifetime?.Cancel(); connection?.Dispose(); resumeToken = null;
        if (!targetSessionOpen) status.Text = "연결 중지됨";
    }
    bool FinishRemoteSession()
    {
        recovery.Reset(); desiredTarget = null;
        if (targetSessionOpen)
        {
            try { lockTarget(); targetSessionOpen = false; }
            catch (Exception ex)
            {
                DiagnosticLog.Write("lock", ex.Message);
                status.Text = "TARGET 잠금 실패: " + ex.Message;
                EndSession(); return false;
            }
        }
        EndSession();
        return true;
    }
    void BeginRecovery()
    {
        if (stopping) { FinishRemoteSession(); return; }
        recovery.Begin(Math.Min((int)reconnectAttempts.Value, negotiatedAttempts), Environment.TickCount64);
        EndSession();
        status.Text = $"통신 끊김 · 최대 {recovery.Limit}회 재접속 대기 중 (종료 버튼으로 취소)";
        view.Message = status.Text; UpdateControls();
    }
    async Task RecoverSession()
    {
        if (recoveryBusy) return;
        recoveryBusy = true;
        try
        {
            if (targetSessionOpen && !paired && !recovery.Active) { FinishRemoteSession(); return; }
            if (!recovery.Active) return;
            if (recovery.Exhausted(Environment.TickCount64))
            {
                bool finished = FinishRemoteSession();
                await Send(new { type = "disconnect" });
                if (finished) status.Text = "재접속 횟수 소진 · 원격접속 종료 · TARGET 잠금";
                UpdateControls(); return;
            }
            if (connection != null && !targetMode && desiredTarget != null && recovery.TryAttempt(Environment.TickCount64))
            {
                status.Text = $"TARGET 재접속 {recovery.Used}/{recovery.Limit}회 시도 중…";
                await Send(new { type = "connect", id = desiredTarget });
            }
        }
        finally { recoveryBusy = false; }
    }
    async Task Send(object message)
    {
        var c = connection;
        if (c == null || lifetime == null) return;
        try { await c.Send(message, lifetime.Token); }
        catch (Exception ex) { DiagnosticLog.Write("send", ex.GetType().Name + ": " + ex.Message); status.Text = "전송 실패: " + ex.Message; c.Dispose(); }
    }
    async Task HandleMessage(JsonElement m)
    {
        switch (m.GetProperty("type").GetString())
        {
            case "targets":
                string? selected = (targets.SelectedItem as Target)?.Id;
                targets.BeginUpdate(); targets.Items.Clear();
                foreach (var t in m.GetProperty("targets").EnumerateArray())
                {
                    var item = new Target(t.GetProperty("id").GetString()!, t.GetProperty("name").GetString()!, t.GetProperty("state").GetString()!);
                    targets.Items.Add(item); if (item.Id == selected) targets.SelectedItem = item;
                }
                targets.EndUpdate(); break;
            case "paired":
                if (stopping || (!targetMode && remoteCancelled))
                {
                    await Send(new { type = "disconnect" });
                    break;
                }
                EndSession(); recovery.Reset(); paired = true; pairedAt = Environment.TickCount64;
                if (m.TryGetProperty("id", out var pairedId) && !targetMode) desiredTarget = pairedId.GetString();
                negotiatedAttempts = m.TryGetProperty("reconnect_attempts", out var budget) && budget.TryGetInt32(out int attempts)
                    ? Math.Clamp(attempts, 0, 10) : (int)reconnectAttempts.Value;
                if (targetMode) targetSessionOpen = true;
                if (m.TryGetProperty("file_transfer", out var fileCapability) && fileCapability.GetString() == FileProtocol.Version &&
                    m.TryGetProperty("file_session", out var fileIdentity) && Guid.TryParseExact(fileIdentity.GetString(), "N", out _))
                {
                    fileSession = fileIdentity.GetString();
                    if (targetMode)
                    {
                        try { fileServer = new FileTransferServer(shareDirectory); }
                        catch (Exception ex) { DiagnosticLog.Write("file", "Shared folder initialization failed: " + ex.Message); }
                    }
                    else
                    {
                        var fileConnection = connection;
                        fileClient = new FileTransferClient(fileSession!, (message, token) =>
                            fileConnection?.Send(message, token) ?? Task.FromException(new IOException("연결이 종료되었습니다.")));
                    }
                }
                if (targetMode) activeMonitor = MonitorInfo.Resolve(MonitorInfo.GetAll(), null);
                status.Text = targetMode ? "HOST 접속됨 · WebRTC 미디어 연결 협상 중" : "TARGET 연결됨 · WebRTC 미디어 연결 협상 중";
                view.Message = status.Text;
                DiagnosticLog.Write("paired", targetMode ? "TARGET" : "HOST");
                UpdateControls();
                // Old relays close the TLS socket on an unknown rtc message.
                // Only use WebRTC when the relay explicitly negotiated it for both peers.
                relayFrames = !m.TryGetProperty("media", out var transport) || transport.GetString() != "webrtc-v1";
                if (relayFrames)
                {
                    status.Text = "원격접속됨 · TLS Relay 화면 전송 모드";
                    view.Message = status.Text;
                    DiagnosticLog.Write("media", "TLS Relay compatibility mode");
                }
                else await StartMediaSession();
                if (!targetMode) await Send(new { type = "input", action = "monitors" });
                if (!targetMode && fileClient == null)
                {
                    status.Text = "원격접속됨 · 파일 전송 비활성화 (HOST/TARGET v0.3.6 이상 및 Relay 업데이트 필요)";
                    DiagnosticLog.Write("file", "File transfer was not negotiated by the paired peers and Relay.");
                }
                break;
            case "ended":
                if (!stopping && (paired || recovery.Active) && m.TryGetProperty("reason", out var reason) && reason.GetString() == "connection_lost")
                    BeginRecovery();
                else if (FinishRemoteSession()) status.Text = "원격접속 종료 · TARGET 잠금 · 서버 연결 유지 중";
                UpdateControls(); break;
            case "file" when paired:
                if (fileSession == null || !m.TryGetProperty("session", out var sessionId) || sessionId.GetString() != fileSession) break;
                if (!targetMode && m.GetProperty("side").GetString() == "response") fileClient?.Receive(m);
                else if (targetMode && m.GetProperty("side").GetString() == "request")
                {
                    var fileConnection = connection;
                    string currentSession = fileSession;
                    object reply = fileServer != null ? await fileServer.HandleAsync(m) :
                        new { type = "file", side = "response", session = currentSession, id = m.GetProperty("id").GetString(), ok = false, error = "TARGET 공유 폴더를 열 수 없습니다." };
                    if (paired && fileSession == currentSession && fileConnection != null)
                        await fileConnection.Send(reply, lifetime?.Token ?? CancellationToken.None);
                }
                break;
            case "rtc" when paired:
                if (mediaSession == null)
                {
                    ReportMediaFailure(null, new IOException("WebRTC 세션이 준비되지 않았습니다."));
                    break;
                }
                try { await mediaSession.HandleSignal(m); }
                catch (Exception ex) { ReportMediaFailure(mediaSession, ex); }
                break;
            case "error": status.Text = m.GetProperty("message").GetString(); break;
            case "frame" when !targetMode && paired:
                if (m.TryGetProperty("monitors", out var monitorList))
                {
                    var items = monitorList.Deserialize<MonitorInfo[]>() ?? Array.Empty<MonitorInfo>();
                    string? selectedId = m.GetProperty("selected_monitor").GetString();
                    bool restart = m.TryGetProperty("restart_media", out var restartFlag) && restartFlag.GetBoolean();
                    // A periodic catalog already in flight is not an acknowledgement of our selection.
                    // Keep input blocked until the requested display (or its hot-unplug fallback) arrives.
                    if (monitorSwitching && pendingMonitor != null && selectedId != pendingMonitor &&
                        items.Any(item => item.Id == pendingMonitor)) break;
                    monitors.Items.Clear();
                    foreach (var item in items) { monitors.Items.Add(item); if (item.Id == selectedId) monitors.SelectedItem = item; }
                    remoteMonitor = selectedId;
                    serviceTarget = m.TryGetProperty("secure_desktop_control", out var secureControl) && secureControl.ValueKind == JsonValueKind.True;
                    if (restart)
                    {
                        ClearMonitorFrame();
                        var previous = mediaSession; mediaSession = null; previous?.Dispose();
                        if (!relayFrames) await StartMediaSession();
                    }
                    pendingMonitor = null;
                    monitorSwitching = false; UpdateControls();
                    break;
                }
                if (monitorSwitching || (remoteMonitor != null && m.TryGetProperty("monitor", out var frameMonitor) && frameMonitor.GetString() != remoteMonitor)) break;
                if (m.TryGetProperty("capture_error", out var failure))
                {
                    string message = failure.GetString() ?? "TARGET 화면 캡처 실패";
                    ShowFrameProblem("TARGET 화면 캡처 실패\n" + message);
                    break;
                }
                try
                {
                    var bitmap = FrameCodec.Decode(m.GetProperty("data").GetBytesFromBase64());
                    view.Cursor = RemotePointer.CursorFor(m.TryGetProperty("cursor_shape", out var cursorShape) && cursorShape.ValueKind == JsonValueKind.String
                        ? cursorShape.GetString() : null);
                    desktopEpoch = m.TryGetProperty("desktop_epoch", out var epoch) && epoch.ValueKind == JsonValueKind.String ? epoch.GetString() : null;
                    var old = view.Image; view.Image = bitmap; old?.Dispose(); view.Invalidate();
                    lastFrameAt = Environment.TickCount64; receivedFrames++;
                    if (receivedFrames == 1 || captureError != null)
                        DiagnosticLog.Write("frame-received", $"{bitmap.Width}x{bitmap.Height}");
                    captureError = null;
                    bool dark = m.TryGetProperty("nearly_black", out var black) && black.ValueKind == JsonValueKind.True;
                    ShowReception(bitmap.Width, bitmap.Height, dark);
                }
                catch (Exception ex) when (ex is ArgumentException or IOException or InvalidOperationException or KeyNotFoundException or FormatException or System.Runtime.InteropServices.ExternalException)
                {
                    ShowFrameProblem("수신 화면 해석 실패\n" + ex.Message);
                }
                break;
            case "input" when targetMode && paired:
                string? action = m.GetProperty("action").GetString();
                if (action is "monitors" or "select_monitor")
                {
                    monitorSubscribed = true;
                    await PublishMonitors(action == "select_monitor" ? m.GetProperty("monitor").GetString() : null, true);
                    break;
                }
                if (action == "release") { Desktop.Release(); break; }
                if (monitorBusy || (m.TryGetProperty("monitor", out var inputMonitor) && inputMonitor.ValueKind == JsonValueKind.String && inputMonitor.GetString() != activeMonitor?.Id)) break;
                if (activeMonitor == null || !MonitorInfo.GetAll().Contains(activeMonitor)) break;
                try { Desktop.Apply(m, activeMonitor.Bounds); } catch (Exception ex) { status.Text = "입력 처리 실패: " + ex.Message; }
                break;
        }
    }
    void ClearMonitorFrame()
    {
        var old = view.Image; view.Image = null; old?.Dispose();
        view.ResetZoom();
        view.Cursor = Cursors.Default;
        view.Message = "선택한 모니터 화면을 기다리는 중입니다.";
        status.Text = "화면 수신 상태: 선택한 모니터 대기 중";
        lastFrameAt = 0; pairedAt = Environment.TickCount64; captureError = null;
    }
    async Task PublishMonitors(string? requested = null, bool force = false)
    {
        int generation = sessionGeneration;
        while (monitorBusy && force && paired && generation == sessionGeneration) await Task.Delay(20);
        if (monitorBusy || !paired || generation != sessionGeneration) return;
        monitorBusy = true;
        try
        {
            // Drain the previous capture/encode before replacing its media session.
            while (sendingFrame && paired && generation == sessionGeneration) await Task.Delay(20);
            if (!paired || generation != sessionGeneration) return;
            var current = MonitorInfo.GetAll();
            var selected = MonitorInfo.Resolve(current, requested ?? activeMonitor?.Id);
            bool changed = selected != activeMonitor;
            if (!force && !changed && current.SequenceEqual(localMonitors)) return;
            if (changed)
            {
                Desktop.Release();
                activeMonitor = selected;
                nextCaptureAt = 0;
                var previous = mediaSession; mediaSession = null; previous?.Dispose();
                if (!relayFrames) await StartMediaSession();
            }
            localMonitors = current;
            await Send(new { type = "frame", monitors = current, selected_monitor = selected?.Id, restart_media = changed });
        }
        finally { monitorBusy = false; }
    }
    void EndSession()
    {
        fileForm?.SessionClosed(); fileForm = null;
        fileClient?.Dispose(); fileClient = null; fileServer?.Dispose(); fileServer = null; fileSession = null;
        status.Indicator = Color.Gray;
        serviceTarget = false; desktopEpoch = null;
        monitors.Items.Clear(); remoteMonitor = pendingMonitor = null; activeMonitor = null;
        localMonitors = Array.Empty<MonitorInfo>(); monitorSubscribed = monitorSwitching = false;
        sessionGeneration++;
        lastFrameAt = pairedAt = receivedFrames = sentFrames = nextCaptureAt = 0;
        captureError = null;
        relayFrames = false;
        mediaSession?.Dispose();
        mediaSession = null;
        paired = false; pointer.Reset(); view.Capture = false;
        if (targetMode) Desktop.Release();
        var old = view.Image; view.Image = null; old?.Dispose();
        view.ResetZoom();
        view.Cursor = Cursors.Default;
        view.Message = targetMode ? "TARGET 화면 공유 대기 중입니다." : "HOST에서 TARGET을 선택한 뒤 원격접속을 누르세요.";
    }
    void ShowFrameProblem(string message)
    {
        if (captureError != message)
        {
            DiagnosticLog.Write("frame-error", message);
            _ = Send(new { type = "input", action = "release" });
        }
        captureError = message;
        var old = view.Image; view.Image = null; old?.Dispose();
        view.Cursor = Cursors.Default;
        view.Message = message; status.Text = message.Replace('\n', ' ');
        status.Indicator = Color.IndianRed;
    }
    void CheckFrameHealth()
    {
        if (!paired || targetMode || captureError != null) return;
        long age = Environment.TickCount64 - (lastFrameAt == 0 ? pairedAt : lastFrameAt);
        if (age < 10000) return;
        if (!relayFrames)
        {
            ShowFrameProblem("WebRTC 화면이 10초 동안 도착하지 않았습니다.\n외부망의 NAT·방화벽 또는 TARGET 상태를 확인하세요. ‘연결 중지’ 후 ‘WebRTC 고속 화면’을 해제하고 서버에 다시 연결하면 TLS Relay로 화면을 받습니다.");
            return;
        }
        ShowFrameProblem(lastFrameAt == 0
            ? "TARGET에 연결됐지만 10초 동안 화면이 도착하지 않았습니다.\nTARGET 상태 표시줄과 client.log를 확인하세요."
            : "10초 동안 새 화면이 도착하지 않아 제어를 일시 중지했습니다.\nTARGET의 잠금·모니터·네트워크 상태를 확인하세요.");
    }
    async Task CaptureFrame()
    {
        var session = mediaSession;
        if (!targetMode || !paired || monitorBusy || (!relayFrames && (session == null || !session.IsConnected)) || sendingFrame ||
            Environment.TickCount64 < nextCaptureAt) return;
        if ((fileServer?.IsBusy == true || fileClient?.IsBusy == true) && Environment.TickCount64 - sentFramesAt < 500) return;
        sendingFrame = true; sentFramesAt = Environment.TickCount64;
        int generation = sessionGeneration;
        var token = lifetime?.Token ?? CancellationToken.None;
        try
        {
            var selectedMonitor = activeMonitor ?? throw new IOException("활성 모니터를 찾을 수 없습니다.");
            if (!MonitorInfo.GetAll().Contains(selectedMonitor)) return;
            Rectangle bounds = selectedMonitor.Bounds;
            if (relayFrames)
            {
                var c = connection;
                if (c == null) return;
                CapturedFrame jpeg = await Task.Run(() => Desktop.Capture(bounds), token);
                if (!paired || generation != sessionGeneration || !ReferenceEquals(c, connection)) return;
                await c.Send(new { type = "frame", data = jpeg.Data, width = jpeg.Width, height = jpeg.Height, nearly_black = jpeg.NearlyBlack, monitor = selectedMonitor.Id }, token);
                if (generation != sessionGeneration) return;
                sentFrames++;
                if (sentFrames == 1 || captureError != null)
                    DiagnosticLog.Write("frame-sent", $"{jpeg.Width}x{jpeg.Height} transport=TLS Relay");
                captureError = null;
                status.Text = $"화면 전송 {sentFrames}회 · {jpeg.Width}×{jpeg.Height} · TLS Relay";
                view.Message = status.Text;
                nextCaptureAt = Environment.TickCount64 + 150;
                return;
            }
            RawVideoFrame frame = await Task.Run(() => Desktop.CaptureVideo(bounds), token);
            if (paired && ReferenceEquals(session, mediaSession) && generation == sessionGeneration)
            {
                await Task.Run(() => session!.SendFrame(frame), token);
                if (generation != sessionGeneration || !ReferenceEquals(session, mediaSession)) return;
                sentFrames++;
                if (sentFrames == 1 || captureError != null)
                    DiagnosticLog.Write("frame-sent", $"{frame.Width}x{frame.Height} bytes={frame.Data.Length} transport=WebRTC");
                captureError = null;
                status.Text = $"화면 전송 {sentFrames}회 · {frame.Width}×{frame.Height} · WebRTC VP8";
                view.Message = status.Text;
            }
        }
        catch (OperationCanceledException) when (token.IsCancellationRequested) { }
        catch (Exception ex)
        {
            if (generation == sessionGeneration && ReferenceEquals(session, mediaSession))
            {
                string message = "화면 캡처/인코딩 실패: " + ex.Message;
                if (captureError != message) DiagnosticLog.Write("capture-error", ex.GetType().Name + ": " + ex.Message);
                captureError = message;
                status.Text = message;
                view.Message = message;
                nextCaptureAt = Environment.TickCount64 + 2000;
                // Diagnostics still travel over TLS when video uses WebRTC.
                await Send(new { type = "frame", data = "", capture_error = message, monitor = activeMonitor?.Id });
            }
        }
        finally { sendingFrame = false; }
    }

    async Task StartMediaSession()
    {
        WebRtcSession? session = null;
        try
        {
            var c = connection ?? throw new IOException("Relay 연결이 끊겼습니다.");
            var token = lifetime?.Token ?? throw new IOException("연결 수명이 끝났습니다.");
            session = new WebRtcSession(targetMode, targetMode ? null : Guid.NewGuid().ToString("N"),
                message => c.Send(message, token));
            mediaSession = session;
            session.FrameReceived += frame => DisplayMediaFrame(session, frame);
            session.StatusChanged += message => UpdateMediaStatus(session, message);
            session.Failed += ex => ReportMediaFailure(session, ex);
            if (!targetMode) await session.CreateOffer();
        }
        catch (Exception ex)
        {
            ReportMediaFailure(session, ex);
        }
    }

    void DisplayMediaFrame(WebRtcSession session, Bitmap frame)
    {
        if (IsDisposed || Disposing)
        {
            frame.Dispose();
            return;
        }
        try
        {
            if (InvokeRequired) BeginInvoke(new Action(() => DisplayMediaFrame(session, frame)));
            else
            {
                if (!paired || monitorSwitching || !ReferenceEquals(session, mediaSession)) { frame.Dispose(); return; }
                var old = view.Image;
                view.Image = frame;
                old?.Dispose();
                view.Invalidate();
                lastFrameAt = Environment.TickCount64;
                receivedFrames++;
                if (receivedFrames == 1 || captureError != null)
                    DiagnosticLog.Write("frame-received", $"{frame.Width}x{frame.Height} transport=WebRTC");
                captureError = null;
                ShowReception(frame.Width, frame.Height);
            }
        }
        catch (InvalidOperationException) { frame.Dispose(); }
    }

    void UpdateMediaStatus(WebRtcSession session, string message)
    {
        if (IsDisposed || Disposing) return;
        try
        {
            if (InvokeRequired) BeginInvoke(new Action(() => UpdateMediaStatus(session, message)));
            else if (ReferenceEquals(session, mediaSession) && (targetMode || lastFrameAt == 0)) status.Text = message;
        }
        catch (InvalidOperationException) { }
    }

    void ReportMediaFailure(WebRtcSession? session, Exception ex)
    {
        string message = "WebRTC 미디어 오류: " + ex.Message + "\n‘연결 중지’ 후 ‘WebRTC 고속 화면’을 해제하고 서버에 다시 연결하세요.";
        DiagnosticLog.Write("webrtc", ex.GetType().Name + ": " + ex.Message);
        if (IsDisposed || Disposing) return;
        try
        {
            if (InvokeRequired) BeginInvoke(new Action(() => ReportMediaFailure(session, ex)));
            else if (session == null || ReferenceEquals(session, mediaSession))
            {
                if (targetMode)
                {
                    status.Text = message;
                    view.Message = message;
                    if (paired) _ = Send(new { type = "frame", data = "", capture_error = message, monitor = activeMonitor?.Id });
                }
                else ShowFrameProblem(message);
            }
        }
        catch (InvalidOperationException) { }
    }
    async Task Mouse(MouseEventArgs e, bool? down, int wheel = 0)
    {
        if (!CanInput || view.Image == null) return;
        if (!view.TryMap(e.Location, pointer.Dragging || down == false, out var position)) return;
        var m = new Dictionary<string, object> { ["type"] = "input", ["action"] = "mouse", ["x"] = position.X, ["y"] = position.Y };
        if (remoteMonitor != null) m["monitor"] = remoteMonitor;
        if (desktopEpoch != null) m["desktop_epoch"] = desktopEpoch;
        if (down.HasValue) { m["button"] = e.Button switch { MouseButtons.Left => "left", MouseButtons.Right => "right", _ => "middle" }; m["down"] = down.Value; }
        if (wheel != 0) m["wheel"] = wheel;
        await Send(m);
    }
    void ToggleFull()
    {
        if (role.SelectedIndex == 1) return;
        if (!fullScreen)
        {
            oldBounds = Bounds; oldState = WindowState; WindowState = FormWindowState.Normal;
            FormBorderStyle = FormBorderStyle.None; Bounds = Screen.FromControl(this).Bounds;
            settings.Visible = side.Visible = false; fullScreen = true; view.Focus();
            using var hint = new FullscreenHintDialog();
            hint.ShowDialog(this);
            if (IsDisposed || Disposing) return;
            if (hint.ExitFullscreen && fullScreen) ToggleFull();
            view.Focus();
        }
        else
        {
            FormBorderStyle = FormBorderStyle.Sizable; Bounds = oldBounds; WindowState = oldState;
            settings.Visible = side.Visible = true; fullScreen = false;
        }
    }
}
