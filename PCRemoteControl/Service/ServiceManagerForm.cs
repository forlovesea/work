using System.Diagnostics;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Security.AccessControl;
using System.Security.Principal;
using System.Text;

namespace PCRemoteControl;

sealed class ServiceManagerForm : Form
{
    readonly TextBox server = new() { Text = "61.105.141.21", Dock = DockStyle.Fill, MaxLength = 255 };
    readonly TextBox connectAddress = new() { Width = 280, MaxLength = 45, PlaceholderText = "선택: 10.0.0.3", AccessibleName = "접속 IP (선택)" };
    readonly NumericUpDown port = new() { Minimum = 1, Maximum = 65535, Value = 61000, Dock = DockStyle.Fill };
    readonly TextBox name = new() { Text = Environment.MachineName + " (Service)", Dock = DockStyle.Fill, MaxLength = 80 };
    readonly NumericUpDown reconnectAttempts = new() { Minimum = 0, Maximum = 10, Value = 3, Width = 60, AccessibleName = "재접속 횟수" };
    readonly Label status = new() { AutoSize = true, Text = "서비스 상태 확인 중…", Margin = new Padding(6, 12, 6, 12) };
    readonly Label sharedDirectoryLabel = new() { AutoSize = true, MaximumSize = new Size(700, 0) };
    readonly TextBox registration = new() { Multiline = true, ReadOnly = true, ScrollBars = ScrollBars.Vertical, Dock = DockStyle.Fill };
    readonly TextBox details = new() { Multiline = true, ReadOnly = true, ScrollBars = ScrollBars.Vertical, Dock = DockStyle.Fill };
    readonly AppButton install = new() { Text = "설치 / 설정 저장 후 시작", AutoSize = true, Variant = AppButtonVariant.Primary };
    readonly AppButton start = new() { Text = "시작", AutoSize = true, Variant = AppButtonVariant.Primary };
    readonly AppButton stop = new() { Text = "중지", AutoSize = true };
    readonly AppButton remove = new() { Text = "서비스 제거", AutoSize = true, Variant = AppButtonVariant.Danger };
    readonly AppButton copy = new() { Text = "서버 등록 정보 복사", AutoSize = true };
    readonly AppButton selectSharedFolder = new() { Text = "공유 폴더 선택...", AutoSize = true };
    readonly AppButton openSharedFolder = new() { Text = "TARGET 공유 폴더 열기 (관리자)", AutoSize = true };
    readonly System.Windows.Forms.Timer timer = new() { Interval = 3000 };
    readonly NotifyIcon trayIcon = new() { Text = "PCRemoteControl TARGET" };
    readonly ContextMenuStrip trayMenu = new();
    bool? minimizeToTray;
    bool handlingMinimize;
    FormWindowState restoreState = FormWindowState.Normal;
    bool busy;
    string sharedDirectory = Path.Combine(Program.DataDirectory, "Files");

    public ServiceManagerForm()
    {
        Text = "PCRemoteControl v0.4.5 · TARGET 서비스 관리";
        Size = new Size(820, 820); MinimumSize = new Size(720, 740); StartPosition = FormStartPosition.CenterScreen;
        var layout = new TableLayoutPanel { Dock = DockStyle.Fill, Padding = new Padding(16), ColumnCount = 2, RowCount = 10 };
        layout.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute, 130)); layout.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
        for (int i = 0; i < 10; i++) layout.RowStyles.Add(new RowStyle(SizeType.AutoSize));
        layout.RowStyles[7] = new RowStyle(SizeType.Percent, 40); layout.RowStyles[9] = new RowStyle(SizeType.Percent, 60);
        void Wide(Control control, int row) { layout.Controls.Add(control, 0, row); layout.SetColumnSpan(control, 2); }
        Wide(new Label { Text = "로그인 전에도 자동 실행됩니다. 서비스 장애 시 자동 복구합니다. 중지하려면 서비스 중지 버튼을 사용하세요.", AutoSize = true, MaximumSize = new Size(740, 0) }, 0);
        layout.Controls.Add(new Label { Text = "Relay 주소", AutoSize = true }, 0, 1); layout.Controls.Add(server, 1, 1);
        layout.Controls.Add(new Label { Text = "포트", AutoSize = true }, 0, 2); layout.Controls.Add(port, 1, 2);
        layout.Controls.Add(new Label { Text = "TARGET 이름", AutoSize = true }, 0, 3); layout.Controls.Add(name, 1, 3);
        var serviceOptions = new FlowLayoutPanel { AutoSize = true, Dock = DockStyle.Fill, FlowDirection = FlowDirection.TopDown };
        var route = new FlowLayoutPanel { AutoSize = true };
        route.Controls.Add(new Label { Text = "접속 IP (선택)", AutoSize = true }); route.Controls.Add(connectAddress);
        serviceOptions.Controls.Add(route);
        serviceOptions.Controls.Add(new Label { Text = "내부망: 접속 IP로 연결, 인증서는 Relay 주소로 검증 · 빈칸이면 Relay 주소로 연결", AutoSize = true, MaximumSize = new Size(680, 0) });
        var retries = new FlowLayoutPanel { AutoSize = true };
        retries.Controls.Add(new Label { Text = "재접속 횟수 (0=사용 안 함)", AutoSize = true }); retries.Controls.Add(reconnectAttempts);
        serviceOptions.Controls.Add(retries); serviceOptions.Controls.Add(status);
        serviceOptions.Controls.Add(new Label { Text = "선택한 폴더를 HOST와 공유합니다. LocalSystem 계정에 해당 폴더 읽기/쓰기 권한이 있어야 합니다.", AutoSize = true, MaximumSize = new Size(700, 0) });
        serviceOptions.Controls.Add(sharedDirectoryLabel);
        serviceOptions.Controls.AddRange(new Control[] { selectSharedFolder, openSharedFolder });
        UpdateSharedDirectoryLabel();
        selectSharedFolder.Click += (_, _) =>
        {
            using var dialog = new FolderBrowserDialog
            {
                Description = "HOST와 파일을 주고받을 TARGET 공유 폴더를 선택하세요.",
                UseDescriptionForTitle = true,
                SelectedPath = Directory.Exists(sharedDirectory) ? sharedDirectory : Environment.GetFolderPath(Environment.SpecialFolder.UserProfile),
                ShowNewFolderButton = true
            };
            if (dialog.ShowDialog(this) != DialogResult.OK) return;
            try
            {
                string selected = SharedFolderPath.Normalize(dialog.SelectedPath);
                SharedFolderPath.EnsureDoesNotContain(selected, Program.DataDirectory,
                    "서비스 설정 폴더 또는 그 상위 폴더는 공유할 수 없습니다.");
                sharedDirectory = selected;
                UpdateSharedDirectoryLabel();
                status.Text = "공유 폴더 선택됨 · ‘설치 / 설정 저장 후 시작’을 눌러 서비스에 적용하세요.";
            }
            catch (Exception ex) when (ex is IOException or UnauthorizedAccessException or ArgumentException)
            { status.Text = "공유 폴더 설정 실패: " + ex.Message; }
        };
        openSharedFolder.Click += (_, _) =>
        {
            try
            {
                if (!File.Exists(Path.Combine(Program.DataDirectory, "config.json"))) throw new IOException("서비스를 먼저 설치하세요.");
                Directory.CreateDirectory(sharedDirectory);
                Process.Start(new ProcessStartInfo(sharedDirectory) { UseShellExecute = true });
            }
            catch (Exception ex) { status.Text = "공유 폴더 열기 실패: " + ex.Message; }
        };
        Wide(serviceOptions, 4);
        var actions = new FlowLayoutPanel { AutoSize = true, Dock = DockStyle.Fill };
        actions.Controls.AddRange(new Control[] { install, start, stop, remove }); Wide(actions, 5);
        var registrationActions = new FlowLayoutPanel { AutoSize = true, Dock = DockStyle.Fill };
        registrationActions.Controls.Add(new Label { Text = "최초 설치 후 아래 정보를 Relay에 한 번 등록하세요.", AutoSize = true });
        registrationActions.Controls.Add(copy); Wide(registrationActions, 6); Wide(registration, 7);
        Wide(new Label { Text = "작업 결과 / 최근 서비스 로그 (Windows 서비스 실행과 Relay 연결 성공은 별도입니다)", AutoSize = true }, 8);
        Wide(details, 9); Controls.Add(layout); DarkTheme.Apply(this);
        install.Click += async (_, _) => await Execute("Install");
        start.Click += async (_, _) => await Execute("Start");
        stop.Click += async (_, _) => await Execute("Stop");
        remove.Click += async (_, _) =>
        {
            if (MessageBox.Show(this, "TARGET 서비스를 중지하고 제거할까요? 설정과 기기 키는 보존됩니다.", "서비스 제거", MessageBoxButtons.YesNo, MessageBoxIcon.Question) == DialogResult.Yes)
                await Execute("Remove");
        };
        copy.Click += (_, _) => CopyRegistration();
        Shown += (_, _) => { LoadConfiguration(); RefreshState(); timer.Start(); };
        timer.Tick += (_, _) => { if (!busy) RefreshState(); };
        trayIcon.Icon = Icon ?? SystemIcons.Application;
        trayMenu.Items.Add("창 열기", null, (_, _) => RestoreFromTray());
        trayMenu.Items.Add("종료", null, (_, _) => Close());
        trayIcon.ContextMenuStrip = trayMenu;
        trayIcon.DoubleClick += (_, _) => RestoreFromTray();
        Resize += (_, _) => HandleMinimize();
        FormClosing += (_, e) => { if (busy) { e.Cancel = true; status.Text = "설치/관리 작업이 끝날 때까지 잠시 기다려 주세요."; } };
        FormClosed += (_, _) => { trayIcon.Visible = false; trayIcon.Dispose(); trayMenu.Dispose(); timer.Dispose(); };
    }
    void HandleMinimize()
    {
        if (handlingMinimize) return;
        if (WindowState != FormWindowState.Minimized) { restoreState = WindowState; return; }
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
    void UpdateSharedDirectoryLabel() => sharedDirectoryLabel.Text = "공유 위치: " + sharedDirectory;
    void CopyRegistration()
    {
        if (string.IsNullOrWhiteSpace(registration.Text))
        {
            MessageBox.Show(this, "복사할 등록 정보가 없습니다. 먼저 TARGET 서비스를 설치하세요.",
                "서버 등록 정보", MessageBoxButtons.OK, MessageBoxIcon.Information);
            return;
        }
        try { Clipboard.SetText(registration.Text); }
        catch (System.Runtime.InteropServices.ExternalException ex)
        {
            MessageBox.Show(this, "클립보드 복사 실패: " + ex.Message,
                "서버 등록 정보", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return;
        }
        MessageBox.Show(this,
            "등록 정보(JSON)를 클립보드에 복사했습니다.\n\n" +
            "1. Relay 서버에 SSH로 접속합니다.\n" +
            "2. TARGET 키 파일을 엽니다:\n" +
            "   sudo vi /etc/pcremote/target-keys.json\n" +
            "3. 복사한 ID와 키 해시를 JSON 객체에 추가합니다. 기존 TARGET 항목이 있으면 같은 객체에 합치고, 기존 항목은 삭제하거나 덮어쓰지 마세요.\n" +
            "4. 저장한 뒤 Relay를 재시작합니다:\n" +
            "   sudo systemctl restart pcremote-relay",
            "서버 등록 정보 적용 방법", MessageBoxButtons.OK, MessageBoxIcon.Information);
    }
    void LoadConfiguration()
    {
        try
        {
            if (File.Exists(Path.Combine(Program.DataDirectory, "config.json")))
            {
                var config = ServiceConfig.Load(); server.Text = config.Server; port.Value = config.Port;
                connectAddress.Text = config.ConnectAddress;
                name.Text = config.Name; reconnectAttempts.Value = config.ReconnectAttempts;
                sharedDirectory = config.SharedDirectory; UpdateSharedDirectoryLabel();
            }
        }
        catch (Exception ex) { details.Text = "기존 설정 읽기 실패: " + ex.Message; }
    }
    void RefreshState()
    {
        try
        {
            uint state = ServiceManagement.State();
            status.Text = state switch { 0 => "설치되지 않음 · 주소와 이름을 확인하고 설치 버튼을 누르세요.", 1 => "Windows 서비스 중지됨", 4 => "Windows 서비스 실행 중 · PC 재부팅 후에도 자동 시작", _ => "Windows 서비스 상태 전환 중…" };
            start.Enabled = !busy && state == 1; stop.Enabled = !busy && state == 4; remove.Enabled = !busy && state is 1 or 4;
            string path = Path.Combine(Program.DataDirectory, "relay-registration.json");
            registration.Text = File.Exists(path) ? File.ReadAllText(path) : ""; copy.Enabled = registration.Text.Length > 0;
        }
        catch (Exception ex) { status.Text = "서비스 상태 확인 실패: " + ex.Message; start.Enabled = stop.Enabled = remove.Enabled = false; }
    }
    async Task Execute(string action)
    {
        if (busy) return;
        if (action == "Install" && (string.IsNullOrWhiteSpace(server.Text) || string.IsNullOrWhiteSpace(name.Text)))
        { MessageBox.Show(this, "Relay 주소와 TARGET 이름을 입력하세요."); return; }
        if (action == "Install")
        {
            try { ServiceConfig.NormalizeConnectAddress(connectAddress.Text); }
            catch (ArgumentException ex) { MessageBox.Show(this, ex.Message); return; }
        }
        busy = true; timer.Stop(); install.Enabled = start.Enabled = stop.Enabled = remove.Enabled = false;
        selectSharedFolder.Enabled = openSharedFolder.Enabled = false;
        server.Enabled = connectAddress.Enabled = port.Enabled = name.Enabled = reconnectAttempts.Enabled = false; status.Text = "TARGET 서비스 작업 중…";
        try
        {
            string result = await ServiceManagement.Execute(action, server.Text.Trim(), (int)port.Value, name.Text.Trim(),
                (int)reconnectAttempts.Value, sharedDirectory, connectAddress.Text);
            details.Text = "작업 완료" + Environment.NewLine + result;
            if (action != "Remove")
            {
                string log = Path.Combine(Program.DataDirectory, "service.log");
                if (File.Exists(log)) details.AppendText(Environment.NewLine + string.Join(Environment.NewLine, File.ReadLines(log).TakeLast(12)));
            }
        }
        catch (Exception ex) { details.Text = "작업 실패: " + ex.Message; MessageBox.Show(this, details.Text, "TARGET 서비스", MessageBoxButtons.OK, MessageBoxIcon.Error); }
        finally
        {
            busy = false; install.Enabled = true; selectSharedFolder.Enabled = openSharedFolder.Enabled = true;
            server.Enabled = connectAddress.Enabled = port.Enabled = name.Enabled = reconnectAttempts.Enabled = true; RefreshState(); timer.Start();
        }
    }
}

static class ServiceManagement
{
    [StructLayout(LayoutKind.Sequential)] struct ServiceStatus { public uint Type, State, Accepted, Exit, Specific, Checkpoint, WaitHint; }
    [DllImport("advapi32.dll", CharSet = CharSet.Unicode, SetLastError = true)] static extern IntPtr OpenSCManager(string? machine, string? database, uint access);
    [DllImport("advapi32.dll", CharSet = CharSet.Unicode, SetLastError = true)] static extern IntPtr OpenService(IntPtr manager, string name, uint access);
    [DllImport("advapi32.dll", SetLastError = true)] static extern bool QueryServiceStatus(IntPtr service, out ServiceStatus status);
    [DllImport("advapi32.dll")] static extern bool CloseServiceHandle(IntPtr handle);
    public static uint State()
    {
        IntPtr manager = OpenSCManager(null, null, 1);
        if (manager == IntPtr.Zero) throw new System.ComponentModel.Win32Exception(Marshal.GetLastWin32Error());
        try
        {
            IntPtr service = OpenService(manager, Program.ServiceName, 4);
            if (service == IntPtr.Zero)
            { int error = Marshal.GetLastWin32Error(); if (error == 1060) return 0; throw new System.ComponentModel.Win32Exception(error); }
            try { if (!QueryServiceStatus(service, out var status)) throw new System.ComponentModel.Win32Exception(Marshal.GetLastWin32Error()); return status.State; }
            finally { CloseServiceHandle(service); }
        }
        finally { CloseServiceHandle(manager); }
    }
    internal static ProcessStartInfo Command(string script, string action, string server, int port, string name, int reconnectAttempts = 3, string sharedDirectory = "", string connectAddress = "")
    {
        if (action is not ("Install" or "Start" or "Stop" or "Remove")) throw new ArgumentException("Unknown service action.");
        var info = new ProcessStartInfo(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.System), @"WindowsPowerShell\v1.0\powershell.exe"))
        { UseShellExecute = false, CreateNoWindow = true, RedirectStandardOutput = true, RedirectStandardError = true, StandardOutputEncoding = Encoding.UTF8, StandardErrorEncoding = Encoding.UTF8 };
        foreach (string argument in new[] { "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", script, "-Action", action, "-Server", server, "-Port", port.ToString(System.Globalization.CultureInfo.InvariantCulture), "-Name", name })
            info.ArgumentList.Add(argument);
        if (reconnectAttempts is < 0 or > 10) throw new ArgumentOutOfRangeException(nameof(reconnectAttempts));
        info.ArgumentList.Add("-ReconnectAttempts");
        info.ArgumentList.Add(reconnectAttempts.ToString(System.Globalization.CultureInfo.InvariantCulture));
        info.ArgumentList.Add("-SharedDirectory");
        info.ArgumentList.Add(string.IsNullOrWhiteSpace(sharedDirectory) ? "" : SharedFolderPath.Normalize(sharedDirectory));
        if (action == "Install")
        {
            info.ArgumentList.Add("-ConnectAddress");
            info.ArgumentList.Add(ServiceConfig.NormalizeConnectAddress(connectAddress));
        }
        return info;
    }
    public static async Task<string> Execute(string action, string server, int port, string name, int reconnectAttempts = 3, string sharedDirectory = "", string connectAddress = "")
    {
#pragma warning disable IL3000 // Installation intentionally requires the bundled distribution.
        if (typeof(ServiceManagement).Assembly.Location.Length != 0) throw new IOException("배포 폴더의 단일 EXE를 실행하세요. 개발용 빌드는 서비스 설치에 사용할 수 없습니다.");
#pragma warning restore IL3000
        string folder = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles), "PCRemoteControlSetup-" + Guid.NewGuid().ToString("N"));
        var acl = new DirectorySecurity(); acl.SetAccessRuleProtection(true, false);
        acl.SetOwner(new SecurityIdentifier(WellKnownSidType.BuiltinAdministratorsSid, null));
        foreach (var sid in new[] { WellKnownSidType.LocalSystemSid, WellKnownSidType.BuiltinAdministratorsSid })
            acl.AddAccessRule(new FileSystemAccessRule(new SecurityIdentifier(sid, null), FileSystemRights.FullControl,
                InheritanceFlags.ContainerInherit | InheritanceFlags.ObjectInherit, PropagationFlags.None, AccessControlType.Allow));
        FileSystemAclExtensions.Create(new DirectoryInfo(folder), acl);
        try
        {
            string script = Path.Combine(folder, "install-service.ps1");
            using var embedded = Assembly.GetExecutingAssembly().GetManifestResourceStream("PCRemoteControl.InstallService.ps1") ?? throw new IOException("내장 설치 파일이 없습니다.");
            using var reader = new StreamReader(embedded);
            await File.WriteAllTextAsync(script, await reader.ReadToEndAsync(), new UTF8Encoding(true));
            File.Copy(Environment.ProcessPath!, Path.Combine(folder, "PCRemoteControl.Service.exe"));
            using var process = Process.Start(Command(script, action, server, port, name, reconnectAttempts, sharedDirectory, connectAddress)) ?? throw new IOException("설치 작업을 시작하지 못했습니다.");
            Task<string> output = process.StandardOutput.ReadToEndAsync(), error = process.StandardError.ReadToEndAsync();
            await process.WaitForExitAsync();
            string result = (await output) + (await error);
            if (process.ExitCode != 0) throw new IOException(result.Length == 0 ? $"설치 작업 오류 ({process.ExitCode})" : result);
            return result;
        }
        finally
        {
            // Fresh random child of Program Files, created with admin/SYSTEM-only ACL above.
            try { Directory.Delete(folder, true); } catch (IOException) { } catch (UnauthorizedAccessException) { }
        }
    }
}
