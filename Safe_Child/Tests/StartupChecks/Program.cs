using SafeChild;

static void Check(bool condition, string name)
{
    if (!condition) throw new Exception(name);
    Console.WriteLine("PASS: " + name);
}

Check(StartupDiagnostics.Advice(new TypeInitializationException("Settings", new UnauthorizedAccessException())).Contains("권한"), "wrapped permissions failure");
Check(StartupDiagnostics.Advice(new System.Text.Json.JsonException()).Contains("자동으로 삭제하지 않습니다"), "preserve corrupt settings");
foreach (var error in new Exception[] { new DllNotFoundException(), new FileNotFoundException(), new BadImageFormatException(), new TypeLoadException() })
    Check(StartupDiagnostics.Advice(error).Contains("다시 설치"), error.GetType().Name);
Check(StartupDiagnostics.Advice(new IOException()).Contains("디스크"), "disk failure guidance");
Check(StartupDiagnostics.Advice(new Exception()).Contains("진단 로그"), "unknown failure guidance");
