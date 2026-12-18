namespace SafeChild;

static class Program
{
    [STAThread]
    static int Main(string[] args)
    {
        AppDomain.CurrentDomain.UnhandledException += (_, e) =>
            StartupDiagnostics.Report(e.ExceptionObject as Exception ?? new Exception("알 수 없는 오류"), "백그라운드 작업");
        try
        {
            // Keep application type loading/JIT inside the protected call.
            return Run(args);
        }
        catch (SettingsRecoveryCancelledException) { return 0; }
        catch (Exception ex)
        {
            StartupDiagnostics.Report(ex, "프로그램 시작");
            return 10; // The launcher must not display a second error dialog.
        }
    }

    [System.Runtime.CompilerServices.MethodImpl(System.Runtime.CompilerServices.MethodImplOptions.NoInlining)]
    private static int Run(string[] args)
    {
        Application.SetUnhandledExceptionMode(UnhandledExceptionMode.CatchException);
        Application.ThreadException += (_, e) => StartupDiagnostics.Report(e.Exception, "화면 처리");
        // Read-only deployment check: does not load settings or apply protection rules.
        if (args.Contains("--startup-check"))
        {
            ApplicationConfiguration.Initialize();
            using var connection = new Microsoft.Data.Sqlite.SqliteConnection("Data Source=:memory:");
            connection.Open();
            using var qr = new QRCoder.QRCodeGenerator();
            using var data = qr.CreateQrCode("SafeChild", QRCoder.QRCodeGenerator.ECCLevel.L);
            using var form = new Form();
            _ = form.Handle;
            return 0;
        }
        using var mutex = new Mutex(true, @"Global\SafeChild.ParentalControl", out var created);
        if (!created)
        {
            MessageBox.Show("이미 Safe Child가 실행 중입니다.", "Safe Child");
            return 0;
        }
        ApplicationConfiguration.Initialize();
        var store = new SettingsStore(SettingsStore.DataDirectory, message =>
            MessageBox.Show(message, "SafeChild 설정 복구", MessageBoxButtons.YesNo,
                MessageBoxIcon.Warning, MessageBoxDefaultButton.Button2) == DialogResult.Yes);
        if (store.RecoveryNotice is { } notice)
            MessageBox.Show(notice, "SafeChild 설정 복구", MessageBoxButtons.OK, MessageBoxIcon.Warning);
        Application.Run(new MainForm(store));
        return 0;
    }
}
