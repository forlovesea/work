using System.ComponentModel;
using System.IO.Pipes;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.Json;

namespace PCRemoteControl;

static class DesktopWorker
{
    [StructLayout(LayoutKind.Sequential)] struct Rect { public int Left, Top, Right, Bottom; }
    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)] struct MonitorData
    {
        public int Size; public Rect Monitor, Work; public uint Flags;
        [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 32)] public string Device;
    }
    delegate bool MonitorCallback(IntPtr monitor, IntPtr dc, ref Rect bounds, IntPtr state);
    [DllImport("user32.dll", SetLastError = true)] static extern IntPtr OpenInputDesktop(uint flags, bool inherit, uint access);
    [DllImport("user32.dll", SetLastError = true)] static extern bool SetThreadDesktop(IntPtr desktop);
    [DllImport("user32.dll")] static extern bool CloseDesktop(IntPtr desktop);
    [DllImport("user32.dll")] static extern IntPtr GetThreadDesktop(uint id);
    [DllImport("kernel32.dll")] static extern uint GetCurrentThreadId();
    [DllImport("user32.dll", SetLastError = true)] static extern bool SetProcessDpiAwarenessContext(IntPtr context);
    [DllImport("user32.dll", CharSet = CharSet.Unicode, SetLastError = true)] static extern bool GetUserObjectInformation(IntPtr handle, int index, StringBuilder value, int bytes, out int required);
    [DllImport("user32.dll", SetLastError = true)] static extern bool EnumDisplayMonitors(IntPtr dc, IntPtr clip, MonitorCallback callback, IntPtr state);
    [DllImport("user32.dll", CharSet = CharSet.Unicode, SetLastError = true)] static extern bool GetMonitorInfo(IntPtr monitor, ref MonitorData data);
    static MonitorInfo[] Monitors()
    {
        var result = new List<MonitorInfo>();
        Exception? error = null;
        bool Callback(IntPtr monitor, IntPtr dc, ref Rect bounds, IntPtr state)
        {
            var data = new MonitorData { Size = Marshal.SizeOf<MonitorData>(), Device = "" };
            if (!GetMonitorInfo(monitor, ref data)) { error = new Win32Exception(Marshal.GetLastWin32Error()); return false; }
            result.Add(new(data.Device, data.Monitor.Left, data.Monitor.Top, data.Monitor.Right - data.Monitor.Left,
                data.Monitor.Bottom - data.Monitor.Top, (data.Flags & 1) != 0));
            return true;
        }
        if (!EnumDisplayMonitors(IntPtr.Zero, IntPtr.Zero, Callback, IntPtr.Zero))
            throw error ?? new Win32Exception(Marshal.GetLastWin32Error());
        return result.OrderBy(m => m.Id, StringComparer.OrdinalIgnoreCase).ToArray();
    }
    static string Name(IntPtr desktop)
    {
        var value = new StringBuilder(256);
        if (!GetUserObjectInformation(desktop, 2, value, 512, out _)) throw new Win32Exception(Marshal.GetLastWin32Error());
        return value.ToString();
    }
    public static void Run(string pipeName, uint serverPid)
    {
        if (!SetProcessDpiAwarenessContext(new IntPtr(-4)))
            throw new Win32Exception(Marshal.GetLastWin32Error(), "DPI awareness initialization failed.");
        if (!pipeName.StartsWith("PCRemoteControl-", StringComparison.Ordinal) ||
            !Guid.TryParseExact(pipeName[16..], "N", out _)) throw new IOException("Invalid worker pipe.");
        using var pipe = new NamedPipeClientStream(".", pipeName, PipeDirection.InOut, PipeOptions.Asynchronous,
            System.Security.Principal.TokenImpersonationLevel.Identification);
        pipe.Connect(10000);
        if (!WindowsSession.GetNamedPipeServerProcessId(pipe.SafePipeHandle, out uint pid) || pid != serverPid)
            throw new UnauthorizedAccessException("Unexpected worker controller.");
        IntPtr original = GetThreadDesktop(GetCurrentThreadId()), current = IntPtr.Zero;
        string desktopName = "", epoch = Guid.NewGuid().ToString("N");
        string? selected = null;
        ClipboardSync? clipboard = null;
        bool sessionActive = false;
        try
        {
            while (true)
            {
                // All desktop/GDI/input calls run on this one windowless OS thread.
                JsonElement request;
                using (var idle = new CancellationTokenSource(TimeSpan.FromSeconds(35)))
                    request = Wire.Read(pipe, idle.Token).GetAwaiter().GetResult();
                object response;
                try
                {
                    string action = request.GetProperty("action").GetString() ?? "";
                    if (action == "lock")
                    {
                        // Always issue the request from the interactive Default desktop.
                        if (!SetThreadDesktop(original)) throw new Win32Exception(Marshal.GetLastWin32Error());
                        Desktop.Lock(); sessionActive = false;
                        response = new { ok = true };
                    }
                    else if (action == "hold") { Desktop.Release(); response = new { ok = true }; }
                    else
                    {
                    sessionActive |= !request.TryGetProperty("lock_on_exit", out var lockOnExit) || lockOnExit.ValueKind != JsonValueKind.False;
                    IntPtr input = OpenInputDesktop(0, false, 0x02000000);
                    if (input == IntPtr.Zero) throw new Win32Exception(Marshal.GetLastWin32Error(), "입력 데스크톱 접근 실패");
                    try
                    {
                        string name = Name(input);
                        if (current == IntPtr.Zero || name != desktopName)
                        {
                            Desktop.Release();
                            if (!SetThreadDesktop(input)) throw new Win32Exception(Marshal.GetLastWin32Error(), "입력 데스크톱 전환 실패");
                            if (current != IntPtr.Zero) CloseDesktop(current);
                            current = input; input = IntPtr.Zero;
                            clipboard = null;
                            desktopName = name; epoch = Guid.NewGuid().ToString("N");
                        }
                    }
                    finally { if (input != IntPtr.Zero) CloseDesktop(input); }
                    var monitors = Monitors();
                    if (action == "select_monitor")
                    {
                        Desktop.Release();
                        selected = request.GetProperty("monitor").GetString();
                    }
                    var active = MonitorInfo.Resolve(monitors, selected) ?? throw new IOException("활성 모니터가 없습니다.");
                    selected = active.Id;
                    if (action == "clipboard")
                    {
                        object? packet = null;
                        if (desktopName.Equals("Default", StringComparison.OrdinalIgnoreCase))
                        {
                            string id = request.GetProperty("session").GetString()!;
                            if (clipboard?.Session != id) clipboard = new(id);
                            packet = clipboard.Exchange(request.TryGetProperty("packet", out var value) ? value : null);
                        }
                        response = new { packet };
                    }
                    else if (action is "key" or "mouse" or "capture_shortcut")
                    {
                        if (InputPolicy.Allows(request, active.Id, epoch))
                        {
                            var virtualBounds = monitors.Select(m => m.Bounds).Aggregate(Rectangle.Union);
                            Desktop.Apply(request, active.Bounds, virtualBounds);
                        }
                        else Desktop.Release();
                        response = new { ok = true };
                    }
                    else if (action == "release") { Desktop.Release(); response = new { ok = true }; }
                    else if (action is "monitors" or "select_monitor")
                        response = new { monitors, selected_monitor = selected, desktop_epoch = epoch };
                    else if (action == "capture")
                    {
                        if ((long)active.Width * active.Height > 40_000_000) throw new IOException("화면 해상도 제한 초과");
                        var frame = Desktop.Capture(active.Bounds);
                        response = new { monitors, selected_monitor = selected, desktop_epoch = epoch, desktop = desktopName,
                            data = frame.Data, width = frame.Width, height = frame.Height, nearly_black = frame.NearlyBlack,
                            cursor_shape = frame.CursorShape };
                    }
                    else throw new IOException("Unsupported desktop operation.");
                    }
                }
                catch (Exception ex) when (ex is IOException or Win32Exception or ArgumentException or InvalidOperationException or KeyNotFoundException or ExternalException or FormatException or OverflowException)
                {
                    Desktop.Release();
                    response = new { error = ex.Message };
                }
                using var writeTimeout = new CancellationTokenSource(TimeSpan.FromSeconds(10));
                Wire.Write(pipe, response, writeTimeout.Token).GetAwaiter().GetResult();
            }
        }
        catch (Exception ex) when (ex is IOException or OperationCanceledException) { }
        finally
        {
            if (sessionActive)
            {
                try { SetThreadDesktop(original); Desktop.Lock(); }
                catch (Exception ex) { DiagnosticLog.Write("lock", "Worker shutdown lock failed: " + ex.Message); }
            }
            Desktop.Release();
            if (SetThreadDesktop(original) && current != IntPtr.Zero) CloseDesktop(current);
        }
    }
}

static class InputPolicy
{
    public static bool Allows(JsonElement message, string monitor, string epoch) =>
        message.TryGetProperty("monitor", out var screen) && screen.ValueKind == JsonValueKind.String && screen.GetString() == monitor &&
        message.TryGetProperty("desktop_epoch", out var revision) && revision.ValueKind == JsonValueKind.String && revision.GetString() == epoch;
}
