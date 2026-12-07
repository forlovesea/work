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
    readonly NumericUpDown port = new() { Minimum = 1, Maximum = 65535, Value = 61000, Dock = DockStyle.Fill };
    readonly TextBox name = new() { Text = Environment.MachineName + " (Service)", Dock = DockStyle.Fill, MaxLength = 80 };
    readonly CheckBox hideTargetScreen = new() { Text = "HOST 접속 중 TARGET 모니터 화면 감추기 (잠금/UAC 제어 제한)", AutoSize = true, Checked = true };
    readonly NumericUpDown reconnectAttempts = new() { Minimum = 0, Maximum = 10, Value = 3, Width = 60, AccessibleName = "재접속 횟수" };
    readonly Label status = new() { AutoSize = true, Text = "서비스 상태 확인 중…", Margin = new Padding(6, 12, 6, 12) };
    readonly TextBox registration = new() { Multiline = true, ReadOnly = true, ScrollBars = ScrollBars.Vertical, Dock = DockStyle.Fill };
    readonly TextBox details = new() { Multiline = true, ReadOnly = true, ScrollBars = ScrollBars.Vertical, Dock = DockStyle.Fill };
    readonly AppButton install = new() { Text = "설치 / 설정 저장 후 시작", AutoSize = true };
    readonly AppButton start = new() { Text = "시작", AutoSize = true };
    readonly AppButton stop = new() { Text = "중지", AutoSize = true };
    readonly AppButton remove = new() { Text = "서비스 제거", AutoSize = true };
    readonly AppButton copy = new() { Text = "서버 등록 정보 복사", AutoSize = true };
    readonly System.Windows.Forms.Timer timer = new() { Interval = 3000 };
    readonly NotifyIcon trayIcon = new() { Text = "PCRemoteControl TARGET" };
    readonly ContextMenuStrip trayMenu = new();
    bool? minimizeToTray;
    bool handlingMinimize;
    FormWindowState restoreState = FormWindowState.Normal;
    bool busy;

    public ServiceManagerForm()
    {
        Text = "PCRemoteControl v0.3.6 · TARGET 서비스 관리";
        Size = new Size(820, 750); MinimumSize = new Size(720, 650); StartPosition = FormStartPosition.CenterScreen;
        var layout = new TableLayoutPanel { Dock = DockStyle.Fill, Padding = new Padding(16), ColumnCount = 2, RowCount = 10 };
        layout.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute, 130)); layout.ColumnStyles.Add(new ColumnStyle(SizeType.Percent, 100));
        for (int i = 0; i < 10; i++) layout.RowStyles.Add(new RowStyle(SizeType.AutoSize));
        layout.RowStyles[7] = new RowStyle(SizeType.Percent, 40); layout.RowStyles[9] = new RowStyle(SizeType.Percent, 60);
        void Wide(Control control, int row) { layout.Controls.Add(control, 0, row); layout.SetColumnSpan(control, 2); }
        Wide(new Label { Text = "최초 한 번 설치하면 로그인 전에도 자동 실행됩니다. 이 관리 창을 닫아도 서비스는 계속 동작합니다.", AutoSize = true, MaximumSize = new Size(740, 0) }, 0);
        layout.Controls.Add(new Label { Text = "Relay 주소", AutoSize = true }, 0, 1); layout.Controls.Add(server, 1, 1);
        layout.Controls.Add(new Label { Text = "포트", AutoSize = true }, 0, 2); layout.Controls.Add(port, 1, 2);
        layout.Controls.Add(new Label { Text = "TARGET 이름", AutoSize = true }, 0, 3); layout.Controls.Add(name, 1, 3);
        var privacyOptions = new FlowLayoutPanel { AutoSize = true, Dock = DockStyle.Fill, FlowDirection = FlowDirection.TopDown };
        privacyOptions.Controls.Add(hideTargetScreen);
        var retries = new FlowLayoutPanel { AutoSize = true };
        retries.Controls.Add(new Label { Text = "재접속 횟수 (0=사용 안 함)", AutoSize = true }); retries.Controls.Add(reconnectAttempts);
        privacyOptions.Controls.Add(retries); privacyOptions.Controls.Add(status);
        var sharedFiles = new AppButton { Text = "TARGET 공유 폴더 열기 (관리자)", AutoSize = true };
        privacyOptions.Controls.Add(sharedFiles);
        sharedFiles.Click += (_, _) =>
        {
            try
            {
                if (!File.Exists(Path.Combine(Program.DataDirectory, "config.json"))) throw new IOException("서비스를 먼저 설치하세요.");
                string folder = Path.Combine(Program.DataDirectory, "Files"); Directory.CreateDirectory(folder);
                Process.Start(new ProcessStartInfo(folder) { UseShellExecute = true });
            }
            catch (Exception ex) { status.Text = "공유 폴더 열기 실패: " + ex.Message; }
        };
        Wide(privacyOptions, 4);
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
        copy.Click += (_, _) => { if (registration.Text.Length > 0) Clipboard.SetText(registration.Text); };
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
    void LoadConfiguration()
    {
        try
        {
            if (File.Exists(Path.Combine(Program.DataDirectory, "config.json")))
            { var config = ServiceConfig.Load(); server.Text = config.Server; port.Value = config.Port; name.Text = config.Name; hideTargetScreen.Checked = config.HideTargetScreen; reconnectAttempts.Value = config.ReconnectAttempts; }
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
        busy = true; timer.Stop(); install.Enabled = start.Enabled = stop.Enabled = remove.Enabled = false;
        server.Enabled = port.Enabled = name.Enabled = hideTargetScreen.Enabled = reconnectAttempts.Enabled = false; status.Text = "TARGET 서비스 작업 중…";
        try
        {
            string result = await ServiceManagement.Execute(action, server.Text.Trim(), (int)port.Value, name.Text.Trim(), hideTargetScreen.Checked, (int)reconnectAttempts.Value);
            details.Text = "작업 완료" + Environment.NewLine + result;
            if (action != "Remove")
            {
                string log = Path.Combine(Program.DataDirectory, "service.log");
                if (File.Exists(log)) details.AppendText(Environment.NewLine + string.Join(Environment.NewLine, File.ReadLines(log).TakeLast(12)));
            }
        }
        catch (Exception ex) { details.Text = "작업 실패: " + ex.Message; MessageBox.Show(this, details.Text, "TARGET 서비스", MessageBoxButtons.OK, MessageBoxIcon.Error); }
        finally { busy = false; install.Enabled = true; server.Enabled = port.Enabled = name.Enabled = hideTargetScreen.Enabled = reconnectAttempts.Enabled = true; RefreshState(); timer.Start(); }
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
    internal static ProcessStartInfo Command(string script, string action, string server, int port, string name, bool hideTargetScreen = true, int reconnectAttempts = 3)
    {
        if (action is not ("Install" or "Start" or "Stop" or "Remove")) throw new ArgumentException("Unknown service action.");
        var info = new ProcessStartInfo(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.System), @"WindowsPowerShell\v1.0\powershell.exe"))
        { UseShellExecute = false, CreateNoWindow = true, RedirectStandardOutput = true, RedirectStandardError = true, StandardOutputEncoding = Encoding.UTF8, StandardErrorEncoding = Encoding.UTF8 };
        foreach (string argument in new[] { "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", script, "-Action", action, "-Server", server, "-Port", port.ToString(System.Globalization.CultureInfo.InvariantCulture), "-Name", name })
            info.ArgumentList.Add(argument);
        if (reconnectAttempts is < 0 or > 10) throw new ArgumentOutOfRangeException(nameof(reconnectAttempts));
        info.ArgumentList.Add("-ReconnectAttempts");
        info.ArgumentList.Add(reconnectAttempts.ToString(System.Globalization.CultureInfo.InvariantCulture));
        info.ArgumentList.Add("-HideTargetScreen");
        info.ArgumentList.Add(hideTargetScreen ? "true" : "false");
        return info;
    }
    public static async Task<string> Execute(string action, string server, int port, string name, bool hideTargetScreen = true, int reconnectAttempts = 3)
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
            using var process = Process.Start(Command(script, action, server, port, name, hideTargetScreen, reconnectAttempts)) ?? throw new IOException("설치 작업을 시작하지 못했습니다.");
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
