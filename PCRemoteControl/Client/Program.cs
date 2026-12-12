namespace PCRemoteControl;
static class Program
{
    [STAThread]
    static void Main(string[] args)
    {
        ApplicationConfiguration.Initialize();
        bool target = args.Contains("--target");
        using var singleInstance = new Mutex(false,
            target ? "Local\\PCRemoteControl.Target" : "Local\\PCRemoteControl.Host");
        bool owns = false;
        try { owns = singleInstance.WaitOne(0); } catch (AbandonedMutexException) { owns = true; }
        if (!owns) return;
        try
        {
            int index = Array.IndexOf(args, "--watchdog-dir");
            string? folder = index >= 0 && index + 1 < args.Length ? args[index + 1] : null;
            Application.Run(new MainForm(target, args.Contains("--auto-connect"), folder));
        }
        finally { singleInstance.ReleaseMutex(); }
    }
}
