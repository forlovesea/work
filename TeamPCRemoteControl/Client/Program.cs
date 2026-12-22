namespace TeamPCRemoteControl;
static class Program
{
    [STAThread]
    static void Main()
    {
        ApplicationConfiguration.Initialize();
        using var singleInstance = new Mutex(false, @"Local\TeamPCRemoteControl.Host");
        bool owns = false;
        try { owns = singleInstance.WaitOne(0); } catch (AbandonedMutexException) { owns = true; }
        if (!owns) return;
        try { Application.Run(new MainForm()); }
        finally { singleInstance.ReleaseMutex(); }
    }
}
