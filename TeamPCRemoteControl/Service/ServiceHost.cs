using System.Runtime.InteropServices;

namespace TeamPCRemoteControl;

static class ServiceHost
{
    [StructLayout(LayoutKind.Sequential)] struct Entry { [MarshalAs(UnmanagedType.LPWStr)] public string? Name; public ServiceMain? Main; }
    [StructLayout(LayoutKind.Sequential)] struct Status { public uint Type, State, Accepted, Win32Exit, SpecificExit, Checkpoint, WaitHint; }
    [UnmanagedFunctionPointer(CallingConvention.Winapi)] delegate void ServiceMain(uint count, IntPtr args);
    [UnmanagedFunctionPointer(CallingConvention.Winapi)] delegate uint Handler(uint control, uint eventType, IntPtr eventData, IntPtr context);
    [DllImport("advapi32.dll", CharSet = CharSet.Unicode, SetLastError = true)] static extern bool StartServiceCtrlDispatcher(Entry[] table);
    [DllImport("advapi32.dll", CharSet = CharSet.Unicode, SetLastError = true)] static extern IntPtr RegisterServiceCtrlHandlerEx(string name, Handler handler, IntPtr context);
    [DllImport("advapi32.dll", SetLastError = true)] static extern bool SetServiceStatus(IntPtr handle, ref Status status);
    static readonly ServiceMain MainCallback = OnStart;
    static readonly Handler ControlCallback = Control;
    static readonly CancellationTokenSource Stop = new();
    static Func<CancellationToken, Task> work = token => new TargetService().Run(token);
    static IntPtr handle;
    static void SetState(uint state, uint error = 0)
    {
        var status = new Status { Type = 0x10, State = state, Accepted = state == 4 ? 5u : 0u, Win32Exit = error, WaitHint = state == 3 ? 15000u : 0u };
        if (handle != IntPtr.Zero) SetServiceStatus(handle, ref status);
    }
    public static void Run(Func<CancellationToken, Task>? action = null)
    {
        if (action != null) work = action;
        if (!StartServiceCtrlDispatcher(new[] { new Entry { Name = Program.ServiceName, Main = MainCallback }, new Entry() }))
            throw new System.ComponentModel.Win32Exception(Marshal.GetLastWin32Error());
    }
    static uint Control(uint control, uint eventType, IntPtr eventData, IntPtr context)
    {
        if (control is 1 or 5) { SetState(3); Stop.Cancel(); }
        return 0;
    }
    static void OnStart(uint count, IntPtr args)
    {
        uint error = 0;
        handle = RegisterServiceCtrlHandlerEx(Program.ServiceName, ControlCallback, IntPtr.Zero);
        if (handle == IntPtr.Zero) return;
        try
        {
            SetState(4);
            work(Stop.Token).GetAwaiter().GetResult();
        }
        catch (OperationCanceledException) when (Stop.IsCancellationRequested) { }
        catch (Exception ex) when (!Stop.IsCancellationRequested) { error = 1064; DiagnosticLog.Write("service", ex.GetType().Name + ": " + ex.Message); }
        catch (Exception ex) { DiagnosticLog.Write("stop", ex.Message); }
        finally { SetState(1, Stop.IsCancellationRequested ? 0 : error); }
    }
}
