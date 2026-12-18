using System.Runtime.InteropServices;
using System.Text;

namespace SafeChild;

internal static class StartupDiagnostics
{
    private static int _reporting;

    internal static string Advice(Exception error)
    {
        var cause = error.GetBaseException();
        return cause switch
        {
            UnauthorizedAccessException => "관리자 권한과 ProgramData\\SafeChild 폴더 접근 권한을 확인하세요.",
            System.Text.Json.JsonException => "설정 파일 형식이 손상되었습니다. ProgramData\\SafeChild\\settings.json을 백업한 뒤 복구하세요. 설정은 자동으로 삭제하지 않습니다.",
            DllNotFoundException or FileNotFoundException or BadImageFormatException or TypeLoadException =>
                "설치 구성요소가 누락되었거나 호환되지 않습니다. Windows x64용 최신 설치 파일로 다시 설치하고 보안 프로그램의 차단 기록을 확인하세요.",
            IOException => "파일 사용 중, 디스크 공간 또는 폴더 접근 문제를 확인하세요.",
            _ => "아래 오류와 진단 로그를 확인하세요. Windows 보안의 보호 기록에서 실행 차단 여부도 확인할 수 있습니다."
        };
    }

    internal static string? WriteLog(Exception error, string stage)
    {
        var details = $"{DateTimeOffset.Now:O}\n단계: {stage}\nOS: {RuntimeInformation.OSDescription}\n" +
            $"프로세스: {RuntimeInformation.ProcessArchitecture}, .NET: {Environment.Version}\n경로: {AppContext.BaseDirectory}\n{error}\n";
        foreach (var root in new[] { Environment.GetFolderPath(Environment.SpecialFolder.CommonApplicationData),
                     Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), Path.GetTempPath() })
        {
            try
            {
                var folder = Path.Combine(root, "SafeChild", "Logs");
                Directory.CreateDirectory(folder);
                var path = Path.Combine(folder, $"error-{DateTime.Now:yyyyMMdd-HHmmss}-{Guid.NewGuid():N}.log");
                File.WriteAllText(path, details, Encoding.UTF8);
                return path;
            }
            catch { /* Fall back when the original failure is a permissions/disk error. */ }
        }
        return null;
    }

    internal static void Report(Exception error, string stage)
    {
        if (Interlocked.Exchange(ref _reporting, 1) != 0) return;
        try
        {
            var path = WriteLog(error, stage);
            var message = $"SafeChild 오류 ({stage})\n\n{error.GetBaseException().Message}\n\n{Advice(error)}\n\n" +
                (path is null ? "로그를 저장할 수 없습니다. 이 오류 내용을 기록해 주세요." : $"진단 로그: {path}");
            // Windows native dialog also works when WinForms initialization failed.
            MessageBoxW(IntPtr.Zero, message, "SafeChild 실행 오류", 0x10 | 0x10000);
        }
        finally { Volatile.Write(ref _reporting, 0); }
    }

    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    private static extern int MessageBoxW(IntPtr owner, string text, string caption, uint type);
}
