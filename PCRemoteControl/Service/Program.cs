using System.Security.Principal;
using System.Text.Json;

namespace PCRemoteControl;

static class Program
{
    public static string ServiceName { get; private set; } = "PCRemoteControlTarget";
    static bool probe;
    public static string DataDirectory => probe ? Path.Combine(AppContext.BaseDirectory, "probe-data") :
        Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.CommonApplicationData), "PCRemoteControlService");
    [STAThread]
    static int Main(string[] args)
    {
        try
        {
            if (args.Length == 3 && args[0] == "--worker")
            {
                if (!WindowsIdentity.GetCurrent().IsSystem) throw new UnauthorizedAccessException("Worker requires LocalSystem.");
                // The manager entry point is STA. COM may create hidden STA windows,
                // which prevent SetThreadDesktop. Capture must use a fresh MTA thread.
                Exception? workerError = null;
                uint serverPid = uint.Parse(args[2]);
                var worker = new Thread(() =>
                {
                    try { DesktopWorker.Run(args[1], serverPid); }
                    catch (Exception ex) { workerError = ex; }
                });
                worker.SetApartmentState(ApartmentState.MTA);
                worker.Start(); worker.Join();
                if (workerError != null) throw workerError;
                return 0;
            }
            if (args.SequenceEqual(new[] { "--service" }))
            {
                if (!WindowsIdentity.GetCurrent().IsSystem) throw new UnauthorizedAccessException("Service requires LocalSystem.");
                ServiceHost.Run();
                return 0;
            }
            if (args.SequenceEqual(new[] { "--probe-service" }))
            {
                if (!WindowsIdentity.GetCurrent().IsSystem) throw new UnauthorizedAccessException("Probe requires LocalSystem.");
                probe = true; ServiceName = "PCRemoteControlProbe";
                ServiceHost.Run(async token =>
                {
                    try
                    {
                        using var broker = new WorkerBroker();
                        var result = await broker.Request(new { action = "capture" }, token);
                        if (result.TryGetProperty("error", out var error)) throw new IOException(error.GetString());
                        await broker.Request(new { action = "release" }, token);
                        // Evidence only: no image, input or credential is saved.
                        File.WriteAllText(Path.Combine(DataDirectory, "result.json"), JsonSerializer.Serialize(new {
                            success = true, session = broker.Session, desktop = result.GetProperty("desktop"),
                            width = result.GetProperty("width"), height = result.GetProperty("height"),
                            monitors = result.GetProperty("monitors").GetArrayLength() }));
                    }
                    catch (Exception ex)
                    {
                        File.WriteAllText(Path.Combine(DataDirectory, "result.json"), JsonSerializer.Serialize(new { success = false, error = ex.Message }));
                        throw;
                    }
                });
                return 0;
            }
            if (args.Length != 0) throw new ArgumentException("지원하지 않는 실행 옵션입니다.");
            if (!new WindowsPrincipal(WindowsIdentity.GetCurrent()).IsInRole(WindowsBuiltInRole.Administrator))
            {
                try
                {
                    System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo(Environment.ProcessPath!)
                    { UseShellExecute = true, Verb = "runas", WorkingDirectory = AppContext.BaseDirectory });
                }
                catch (System.ComponentModel.Win32Exception ex) when (ex.NativeErrorCode == 1223)
                { MessageBox.Show("TARGET 서비스 관리에는 관리자 권한이 필요합니다. 실행 파일을 다시 열어 권한 요청을 허용하세요.", "권한 요청 취소"); }
                return 0;
            }
            ApplicationConfiguration.Initialize();
            Application.Run(new ServiceManagerForm());
            return 0;
        }
        catch (Exception ex)
        {
            DiagnosticLog.Write("fatal", ex.GetType().Name + ": " + ex.Message);
            if (args.Length == 0) MessageBox.Show(ex.Message, "TARGET 서비스 오류", MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
    }
}

// The service has its own protected log. Never log frame/input payloads or secrets.
static class DiagnosticLog
{
    static readonly object Gate = new();
    public static void Write(string stage, string detail)
    {
        try
        {
            lock (Gate)
            {
                string path = Path.Combine(Program.DataDirectory, "service.log");
                if (File.Exists(path) && new FileInfo(path).Length > 512000) File.Move(path, path + ".old", true);
                File.AppendAllText(path, $"{DateTimeOffset.Now:O} {stage} {detail.Replace('\n', ' ').Replace('\r', ' ')}{Environment.NewLine}");
            }
        }
        catch (IOException) { }
        catch (UnauthorizedAccessException) { }
    }
}

sealed record ServiceConfig(string Server, int Port, string Id, string Name, string ProtectedKey)
{
    public static ServiceConfig Load()
    {
        var value = JsonSerializer.Deserialize<ServiceConfig>(File.ReadAllText(Path.Combine(Program.DataDirectory, "config.json")))
            ?? throw new IOException("Service configuration missing.");
        if (string.IsNullOrWhiteSpace(value.Server) || value.Server.Length > 255 || value.Port is < 1 or > 65535 ||
            value.Id.Length is < 1 or > 80 || value.Name.Length is < 1 or > 80)
            throw new IOException("Invalid service configuration.");
        return value;
    }
}
