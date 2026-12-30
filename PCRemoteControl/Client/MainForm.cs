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
    readonly NumericUpDown reconnectAttempts = new() { Minimum = 0, Maximum = 10, Value = 3, Width = 55, AccessibleName = "재접속 횟수" };
    readonly SessionReconnect recovery = new();
    readonly List<Button> captureButtons = new();
    string? desiredTarget, resumeToken;
    int negotiatedAttempts = 3;
    bool stopping, closing, closeRequested, recoveryBusy, remoteCancelled;
    Task? stopOperation;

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
    FileTransferClient? fileClient;
    FileTransferForm? fileForm;
    ClipboardSync? clipboard;
    readonly System.Windows.Forms.Timer clipboardTimer = new() { Interval = 120 };
    async Task PushClipboard()
    {
        if (paired && clipboard?.Exchange() is object packet) await Send(packet);
    }
    string? fileSession;
    string? desktopEpoch;
    bool serviceTarget;
    readonly ReceptionStatusLabel status = new() { Dock = DockStyle.Bottom, Height = 32, Text = "서버 주소를 입력하세요.", Padding = new Padding(8) };
    readonly ListBox targets = new() { Dock = DockStyle.Fill, DisplayMember = "Label" };
    readonly ComboBox monitors = new() { DropDownStyle = ComboBoxStyle.DropDownList, DisplayMember = "Label", Width = 190, DropDownWidth = 300, AccessibleName = "TARGET 모니터 선택" };
    string? remoteMonitor;
    string? pendingMonitor;
    bool monitorSwitching;
    readonly Panel side = new() { Dock = DockStyle.Left, Width = 250 };
    readonly FlowLayoutPanel settings = new() { Dock = DockStyle.Top, AutoSize = true, AutoSizeMode = AutoSizeMode.GrowAndShrink, Padding = new Padding(10) };
    readonly RemoteView view = new() { Dock = DockStyle.Fill, BackColor = Color.FromArgb(25, 28, 34), SizeMode = PictureBoxSizeMode.Zoom };
    readonly System.Windows.Forms.Timer heartbeat = new() { Interval = 10000 };
    readonly System.Windows.Forms.Timer listing = new() { Interval = 5000 };
    readonly string settingsFile = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "PCRemoteControl", "settings.json");
    string id = Guid.NewGuid().ToString("N");
    CancellationTokenSource? lifetime;
    Connection? connection;
    bool paired, fullScreen, running;
    Rectangle oldBounds;
    FormWindowState oldState;
    long lastMove;
    readonly RemotePointer pointer = new();
    long lastFrameAt, pairedAt, receivedFrames;
    string? captureError;
    readonly System.Windows.Forms.Timer health = new() { Interval = 2000 };
    record Target(string Id, string Name, string State) { public string Label => $"{Name} [{(State == "busy" ? "사용 중" : "연결 가능")}]"; }

    public MainForm()
    {
        Text = "PCRemoteControl v0.4.8 · HOST";
        Size = new Size(1180, 780); MinimumSize = new Size(800, 500); KeyPreview = true;
        LoadSettings();
        clipboardTimer.Tick += async (_, _) => await PushClipboard();
        Disposed += (_, _) => clipboardTimer.Dispose();
        health.Tick += async (_, _) => { CheckFrameHealth(); await RecoverSession(); };
        health.Start();
        var passwordGroup = new FlowLayoutPanel { AutoSize = true, AutoSizeMode = AutoSizeMode.GrowAndShrink, WrapContents = false, Margin = Padding.Empty };
        passwordGroup.Controls.AddRange(new Control[] { password, passwordEye });
        settings.Controls.AddRange(new Control[] { new Label { Text = "Relay 주소", AutoSize = true }, server, port, new Label { Text = "비밀번호", AutoSize = true }, passwordGroup, start, stop });
        settings.Controls.Add(new Label { Text = "접속 IP (선택)", AutoSize = true });
        settings.Controls.Add(connectAddress);
        settings.Controls.Add(new Label { Text = "빈칸이면 Relay 주소로 접속 · 인증서는 Relay 주소로 검증", AutoSize = true });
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
                if (!paired || monitorSwitching || view.Image == null) return;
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
            if (monitors.SelectedItem is MonitorInfo selected) await SelectMonitor(selected);
        };
        heartbeat.Tick += async (_, _) => await Send(new { type = "ping" });
        listing.Tick += async (_, _) =>
        {
            if (connection != null) await Send(new { type = "list" });
        };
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
            if (e.KeyData == Keys.F12 && CanChooseMonitor)
            {
                e.SuppressKeyPress = true;
                await ChooseMonitor();
                return;
            }
            if (CanInput && e.Control && (e.KeyCode == Keys.D0 || e.KeyCode == Keys.NumPad0))
            { view.ResetZoom(); e.SuppressKeyPress = true; return; }
            if (e.KeyCode == Keys.F11) { ToggleFull(); e.SuppressKeyPress = true; return; }
            if (e.KeyCode == Keys.Escape && fullScreen) { ToggleFull(); e.SuppressKeyPress = true; return; }
            if (CanInput && e.Control && e.KeyCode == Keys.V) _ = PushClipboard();
            if (CanInput) { e.SuppressKeyPress = true; await Send(new { type = "input", action = "key", key = (int)e.KeyCode, down = true, monitor = remoteMonitor, desktop_epoch = desktopEpoch }); }
        };
        KeyUp += async (_, e) =>
        {
            if (e.KeyData == Keys.F12 && CanChooseMonitor) { e.SuppressKeyPress = true; return; }
            if (CanInput && e.Control && (e.KeyCode == Keys.D0 || e.KeyCode == Keys.NumPad0))
            { e.SuppressKeyPress = true; return; }
            if (CanInput && e.KeyCode != Keys.F11)
            { e.SuppressKeyPress = true; await Send(new { type = "input", action = "key", key = (int)e.KeyCode, down = false, monitor = remoteMonitor, desktop_epoch = desktopEpoch }); }
        };
        view.LostFocus += async (_, _) => await ReleaseRemoteInput();
        Deactivate += async (_, _) => await ReleaseRemoteInput();
        FormClosing += async (_, e) =>
        {
            if (closing) return;
            if (closeRequested) { e.Cancel = true; return; }
            if (stopping && stopOperation == null)
            {
                health.Stop(); closing = true;
                return;
            }
            e.Cancel = true;
            closeRequested = true;
            await Stop();
            health.Stop(); closing = true; Close();
        };
        FormClosed += (_, _) => { passwordTip.Dispose(); transferTip.Dispose(); health.Dispose(); heartbeat.Dispose(); listing.Dispose(); view.Image?.Dispose(); };
        UpdateControls();
    }
    void ShowReception(int width, int height, bool dark = false)
    {
        string text = $"화면 수신 상태: 해상도 {width}×{height} · " + (dark
            ? "검은 화면 감지 · TARGET의 잠금·모니터·RDP 상태를 확인하세요."
            : "정상 수신 · 화면 클릭 후 제어 · F11 전체화면");
        if (status.Text != text) status.Text = text;
        status.Indicator = dark ? Color.Orange : Color.MediumSeaGreen;
    }
    bool CanInput => paired && !monitorSwitching && view.Focused && view.Image != null;
    async Task ReleaseRemoteInput()
    {
        pointer.Reset();
        view.Capture = false;
        if (paired) await Send(new { type = "input", action = "release" });
    }
    void CopyRemoteScreenToClipboard()
    {
        if (!paired) return;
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
        monitors.Enabled = paired && monitors.Items.Count > 0 && !monitorSwitching;
        refresh.Enabled = connect.Enabled = connection != null && !paired && !recovery.Active;
        transferFiles.Enabled = paired && fileClient != null;
        transferTip.SetToolTip(transferFiles, !paired
                ? "먼저 TARGET을 선택하고 원격접속하세요."
                : fileClient == null
                    ? "파일 전송 협상 실패: HOST와 TARGET v0.3.6 이상, 파일 전송을 지원하는 Relay가 필요합니다."
                    : "업로드는 HOST 파일을 TARGET 공유 폴더로 보냅니다. 다운로드는 TARGET 파일을 선택해 HOST에 저장합니다.");
        copyRemoteScreen.Enabled = paired;
        reconnectAttempts.Enabled = !running;
        foreach (var button in captureButtons) button.Enabled = paired && !monitorSwitching;
        disconnect.Enabled = paired || recovery.Active;
        secureAttention.Enabled = paired && serviceTarget;
        server.Enabled = connectAddress.Enabled = port.Enabled = password.Enabled = !running;
        start.Enabled = !running; stop.Enabled = running;
    }
    void LoadSettings()
    {
        try
        {
            if (!File.Exists(settingsFile)) return;
            using var doc = JsonDocument.Parse(File.ReadAllText(settingsFile));
            var s = doc.RootElement;
            server.Text = s.GetProperty("server").GetString(); port.Value = s.GetProperty("port").GetInt32();
            connectAddress.Text = s.TryGetProperty("connectAddress", out var address) && address.ValueKind == JsonValueKind.String ? address.GetString() : "";
            id = s.GetProperty("id").GetString()!;
            reconnectAttempts.Value = s.TryGetProperty("reconnectAttempts", out var retries) && retries.ValueKind == JsonValueKind.Number && retries.TryGetInt32(out int count) ? Math.Clamp(count, 0, 10) : 3;
        }
        catch (Exception ex) when (ex is IOException or JsonException or ArgumentException or KeyNotFoundException)
        { status.Text = "저장된 설정을 읽지 못했습니다."; }
    }
    void SaveSettings()
    {
        Directory.CreateDirectory(Path.GetDirectoryName(settingsFile)!);
        File.WriteAllText(settingsFile, JsonSerializer.Serialize(new
        {
            server = server.Text.Trim(), port = (int)port.Value, id,
            connectAddress = connectAddress.Text.Trim(),
            reconnectAttempts = (int)reconnectAttempts.Value,
        }));
    }
    async Task Start()
    {
        if (running) return;
        if (!string.IsNullOrWhiteSpace(connectAddress.Text) && !System.Net.IPAddress.TryParse(connectAddress.Text.Trim(), out _)) { status.Text = "접속 IP에는 올바른 IP 주소를 입력하세요 (예: 10.0.0.3)."; return; }
        if (string.IsNullOrWhiteSpace(server.Text) || string.IsNullOrWhiteSpace(password.Text)) { status.Text = "서버 주소와 비밀번호를 확인하세요."; return; }
        if (port.Value >= 55000 && port.Value <= 60000) { status.Text = "55000~60000은 기존 스마트폰용 예약 포트입니다. 기본 61000을 사용하세요."; return; }
        try
        {
            SaveSettings();
        }
        catch (Exception ex) { status.Text = "설정 저장 실패: " + ex.Message; return; }
        lifetime = new(); var token = lifetime.Token; running = true; stopping = false;
        negotiatedAttempts = (int)reconnectAttempts.Value;
        resumeToken = null; int failures = 0;
        UpdateControls();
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
                    new { type = "hello", role = "host", password = password.Text,
                        id, name = Environment.MachineName, media = "relay-jpeg", file_transfer = FileProtocol.Version, clipboard = ClipboardSync.Version, resume_token = resumeToken, reconnect_attempts = (int)reconnectAttempts.Value },
                    RequestEmailCode, token, automaticReconnect: resumeToken != null, connectAddress: connectAddress.Text);
                resumeToken = c.ResumeToken;
                connection = c; heartbeat.Start(); listing.Start(); UpdateControls();
                if (!recovery.Active)
                {
                    failures = 0;
                    status.Text = "인증 완료 · TARGET을 선택하고 원격접속을 누르세요.";
                }
                await c.Send(new { type = "list" }, token);
                if (recovery.Active && desiredTarget != null) await c.Send(new { type = "connect", id = desiredTarget }, token);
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
                connection = null; heartbeat.Stop(); listing.Stop();
                if (token.IsCancellationRequested || stopping) FinishRemoteSession();
                else EndSession();
                targets.Items.Clear(); UpdateControls();
            }
            if (token.IsCancellationRequested || stopping) break;
            if (recovery.Active) continue;
            if (failures > (int)reconnectAttempts.Value) break;
            // A first authentication may require email; automatic retries never silently bypass it.
            try { await Task.Delay(SessionReconnect.DelayMilliseconds, token); } catch (OperationCanceledException) { break; }
        } while (!token.IsCancellationRequested);
        FinishRemoteSession(); resumeToken = null; running = false; UpdateControls();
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
        FinishRemoteSession();
        if (hadSession) await Send(new { type = "disconnect" });
        status.Text = "원격접속 종료 · TARGET 잠금 요청";
        UpdateControls();
    }
    async Task Stop()
    {
        if (stopOperation != null) { await stopOperation; return; }
        if (stopping) return;
        stopping = true;
        Task operation = StopCore();
        stopOperation = operation;
        try { await operation; }
        finally { if (ReferenceEquals(stopOperation, operation)) stopOperation = null; }
    }
    async Task StopCore()
    {
        await DisconnectRemote();
        lifetime?.Cancel(); connection?.Dispose(); resumeToken = null;
        status.Text = "연결 중지됨";
    }
    void FinishRemoteSession()
    {
        recovery.Reset(); desiredTarget = null;
        EndSession();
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
            if (!recovery.Active) return;
            if (recovery.Exhausted(Environment.TickCount64))
            {
                FinishRemoteSession();
                await Send(new { type = "disconnect" });
                status.Text = "재접속 횟수 소진 · 원격접속 종료 · TARGET 잠금";
                UpdateControls(); return;
            }
            if (connection != null && desiredTarget != null && recovery.TryAttempt(Environment.TickCount64))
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
                if (stopping || remoteCancelled)
                {
                    await Send(new { type = "disconnect" });
                    break;
                }
                EndSession(); recovery.Reset(); paired = true; pairedAt = Environment.TickCount64;
                if (m.TryGetProperty("id", out var pairedId)) desiredTarget = pairedId.GetString();
                negotiatedAttempts = m.TryGetProperty("reconnect_attempts", out var budget) && budget.TryGetInt32(out int attempts)
                    ? Math.Clamp(attempts, 0, 10) : (int)reconnectAttempts.Value;
                if (m.TryGetProperty("file_transfer", out var fileCapability) && fileCapability.GetString() == FileProtocol.Version &&
                    m.TryGetProperty("file_session", out var fileIdentity) && Guid.TryParseExact(fileIdentity.GetString(), "N", out _))
                {
                    fileSession = fileIdentity.GetString();
                    var fileConnection = connection;
                    fileClient = new FileTransferClient(fileSession!, (message, token) =>
                        fileConnection?.Send(message, token) ?? Task.FromException(new IOException("연결이 종료되었습니다.")));
                }
                if (ClipboardSync.Negotiate(m) is string clipboardId)
                {
                    clipboard = new(clipboardId);
                    clipboardTimer.Start();
                }
                DiagnosticLog.Write("paired", "HOST");
                UpdateControls();
                status.Text = "원격접속됨 · TLS Relay 화면 전송 모드";
                view.Message = status.Text;
                DiagnosticLog.Write("media", "TLS Relay JPEG");
                await Send(new { type = "input", action = "monitors" });
                if (fileClient == null)
                {
                    status.Text = "원격접속됨 · 파일 전송 비활성화 (HOST/TARGET v0.3.6 이상 및 Relay 업데이트 필요)";
                    DiagnosticLog.Write("file", "File transfer was not negotiated by the paired peers and Relay.");
                }
                break;
            case "ended":
                if (!stopping && (paired || recovery.Active) && m.TryGetProperty("reason", out var reason) && reason.GetString() == "connection_lost")
                    BeginRecovery();
                else { FinishRemoteSession(); status.Text = "원격접속 종료 · 서버 연결 유지 중"; }
                UpdateControls(); break;
            case "clipboard" when paired:
                clipboard?.Exchange(m);
                break;
            case "file" when paired:
                if (fileSession == null || !m.TryGetProperty("session", out var sessionId) || sessionId.GetString() != fileSession) break;
                if (m.GetProperty("side").GetString() == "response") fileClient?.Receive(m);
                break;
            case "error": status.Text = m.GetProperty("message").GetString(); break;
            case "frame" when paired:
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
    void EndSession()
    {
        clipboardTimer.Stop(); clipboard = null;
        fileForm?.SessionClosed(); fileForm = null;
        fileClient?.Dispose(); fileClient = null; fileSession = null;
        status.Indicator = Color.Gray;
        serviceTarget = false; desktopEpoch = null;
        monitors.Items.Clear(); remoteMonitor = pendingMonitor = null;
        monitorSwitching = false;
        lastFrameAt = pairedAt = receivedFrames = 0;
        captureError = null;
        paired = false; pointer.Reset(); view.Capture = false;
        var old = view.Image; view.Image = null; old?.Dispose();
        view.ResetZoom();
        view.Cursor = Cursors.Default;
        view.Message = "HOST에서 TARGET을 선택한 뒤 원격접속을 누르세요.";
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
        if (!paired || captureError != null) return;
        long age = Environment.TickCount64 - (lastFrameAt == 0 ? pairedAt : lastFrameAt);
        if (age < 10000) return;
        ShowFrameProblem(lastFrameAt == 0
            ? "TARGET에 연결됐지만 10초 동안 화면이 도착하지 않았습니다.\nTARGET 서비스 상태와 로그를 확인하세요."
            : "10초 동안 새 화면이 도착하지 않아 제어를 일시 중지했습니다.\nTARGET의 잠금·모니터·네트워크 상태를 확인하세요.");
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
    bool CanChooseMonitor => fullScreen && paired && monitors.Items.Count > 1;

    async Task SelectMonitor(MonitorInfo selected)
    {
        if (!paired || monitorSwitching || selected.Id == remoteMonitor ||
            !monitors.Items.Cast<MonitorInfo>().Any(item => item.Id == selected.Id)) return;
        pendingMonitor = selected.Id;
        monitorSwitching = true; UpdateControls();
        await ReleaseRemoteInput();
        ClearMonitorFrame();
        await Send(new { type = "input", action = "select_monitor", monitor = selected.Id });
    }

    async Task ChooseMonitor()
    {
        if (!CanChooseMonitor || monitorSwitching) return;
        using var picker = new Form
        {
            Text = "TARGET 모니터 선택 · 숫자 키 또는 클릭",
            StartPosition = FormStartPosition.CenterParent, ShowInTaskbar = false,
            FormBorderStyle = FormBorderStyle.FixedDialog, MaximizeBox = false,
            MinimizeBox = false, KeyPreview = true, AutoSize = true,
            AutoSizeMode = AutoSizeMode.GrowAndShrink
        };
        var list = new FlowLayoutPanel
        {
            AutoSize = true, FlowDirection = FlowDirection.TopDown,
            Padding = new Padding(10), Height = Math.Min(500, view.Height / 2)
        };
        picker.Controls.Add(list);
        var items = monitors.Items.Cast<MonitorInfo>().ToArray();
        MonitorInfo? choice = null;
        void Choose(MonitorInfo item) { choice = item; picker.Close(); }
        for (int i = 0; i < items.Length; i++)
        {
            var item = items[i];
            var button = new AppButton
            {
                Text = $"{i + 1}    {item.Label}", AutoSize = true, MinimumSize = new Size(320, 36),
                Variant = item.Id == remoteMonitor ? AppButtonVariant.Primary : AppButtonVariant.Secondary
            };
            button.Click += (_, _) => Choose(item);
            list.Controls.Add(button);
        }
        static int ShortcutIndex(Keys key) => key switch
        {
            >= Keys.D1 and <= Keys.D9 => key - Keys.D1,
            >= Keys.NumPad1 and <= Keys.NumPad9 => key - Keys.NumPad1,
            _ => -1
        };
        // Keep repeated key presses inside the dialog until the key is released.
        picker.KeyDown += (_, e) =>
        {
            if (e.KeyCode == Keys.Escape || ShortcutIndex(e.KeyCode) >= 0) e.Handled = true;
        };
        picker.KeyUp += (_, e) =>
        {
            if (e.KeyCode == Keys.Escape) { e.SuppressKeyPress = true; picker.Close(); return; }
            int index = ShortcutIndex(e.KeyCode);
            if (index >= 0 && index < items.Length)
            {
                e.SuppressKeyPress = true;
                Choose(items[index]);
            }
        };
        DarkTheme.Apply(picker);
        picker.ShowDialog(this);
        if (IsDisposed || Disposing || !fullScreen) return;
        view.Focus();
        if (choice != null) await SelectMonitor(choice);
    }

    void ToggleFull()
    {
        if (!fullScreen)
        {
            oldBounds = Bounds; oldState = WindowState; WindowState = FormWindowState.Normal;
            FormBorderStyle = FormBorderStyle.None; Bounds = Screen.FromControl(this).Bounds;
            settings.Visible = side.Visible = false; fullScreen = true; view.Focus();
            using var hint = new FullscreenHintDialog(CanChooseMonitor);
            hint.ShowDialog(this);
            if (IsDisposed || Disposing) return;
            if (hint.ExitFullscreen && fullScreen) ToggleFull();
            view.Focus();
            if (hint.ChooseMonitor) _ = ChooseMonitor();
        }
        else
        {
            FormBorderStyle = FormBorderStyle.Sizable; Bounds = oldBounds; WindowState = oldState;
            settings.Visible = side.Visible = true; fullScreen = false;
        }
    }
}
