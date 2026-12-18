// Uses the .NET Framework included with Windows, independently of the bundled .NET 8 host.
using System;
using System.Diagnostics;
using System.IO;
using System.Text;
using System.Windows.Forms;

internal static class Launcher
{
    [STAThread]
    private static int Main(string[] args)
    {
        try
        {
            var root = AppDomain.CurrentDomain.BaseDirectory;
            foreach (var name in new[] { "SafeChild.exe", "SafeChild.dll", "SafeChild.runtimeconfig.json",
                "SafeChild.deps.json", "hostfxr.dll", "hostpolicy.dll", "coreclr.dll",
                "System.Private.CoreLib.dll", "System.Windows.Forms.dll", "e_sqlite3.dll" })
                if (!File.Exists(Path.Combine(root, name)))
                    throw new FileNotFoundException("설치 구성요소가 없습니다. 최신 설치 파일로 다시 설치하세요.", name);
            var check = args.Length == 1 && args[0] == "--startup-check";
            var info = new ProcessStartInfo(Path.Combine(root, "SafeChild.exe"), check ? "--startup-check" : "")
            {
                WorkingDirectory = root, UseShellExecute = false, CreateNoWindow = true,
                RedirectStandardError = true
            };
            var errors = new StringBuilder();
            using (var process = new Process { StartInfo = info })
            {
                process.ErrorDataReceived += delegate(object sender, DataReceivedEventArgs e)
                {
                    if (e.Data != null) lock (errors) { if (errors.Length < 32768) errors.AppendLine(e.Data); }
                };
                if (!process.Start()) throw new InvalidOperationException("프로그램 프로세스를 시작하지 못했습니다.");
                process.BeginErrorReadLine();
                var timer = Stopwatch.StartNew();
                var ready = false;
                while (!process.WaitForExit(250))
                {
                    try
                    {
                        process.Refresh();
                        if (process.MainWindowHandle != IntPtr.Zero) ready = true;
                    }
                    catch (InvalidOperationException)
                    {
                        // The child can exit between WaitForExit and reading its window handle.
                        if (process.HasExited) break;
                        throw;
                    }
                    if (!ready && timer.Elapsed.TotalSeconds >= 60)
                    {
                        ShowError("60초 동안 시작 창이 나타나지 않았습니다. 프로세스는 종료하지 않았습니다.\n" +
                            "작업 관리자에서 SafeChild 상태와 Windows 보안의 보호 기록을 확인하세요.");
                        ready = true;
                    }
                }
                process.WaitForExit();
                if (process.ExitCode != 0 && process.ExitCode != 10)
                {
                    string detail;
                    lock (errors) detail = errors.ToString();
                    ShowError("SafeChild가 비정상 종료되었습니다. 종료 코드: 0x" + process.ExitCode.ToString("X8") +
                        "\n\n" + detail + "\n최신 설치 파일로 다시 설치하세요. 보안 프로그램의 차단 기록도 확인하세요.");
                }
                return process.ExitCode;
            }
        }
        catch (Exception ex)
        {
            ShowError(ex.ToString());
            return 1;
        }
    }

    private static void ShowError(string detail)
    {
        string log = null;
        foreach (var root in new[] { Environment.GetFolderPath(Environment.SpecialFolder.CommonApplicationData),
            Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), Path.GetTempPath() })
        {
            try
            {
                var folder = Path.Combine(root, "SafeChild", "Logs");
                Directory.CreateDirectory(folder);
                log = Path.Combine(folder, "launcher-" + Guid.NewGuid().ToString("N") + ".log");
                File.WriteAllText(log, DateTimeOffset.Now.ToString("O") + "\n" + Environment.OSVersion +
                    "\n" + AppDomain.CurrentDomain.BaseDirectory + "\n" + detail, Encoding.UTF8);
                break;
            }
            catch { log = null; }
        }
        MessageBox.Show(detail + "\n\n" + (log == null ? "진단 로그를 저장하지 못했습니다." : "진단 로그: " + log),
            "SafeChild 실행 진단", MessageBoxButtons.OK, MessageBoxIcon.Error, MessageBoxDefaultButton.Button1,
            MessageBoxOptions.DefaultDesktopOnly);
    }
}
