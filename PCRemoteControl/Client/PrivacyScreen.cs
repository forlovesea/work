using System.ComponentModel;
using System.Runtime.InteropServices;
using System.Text;

namespace PCRemoteControl;

// Visual privacy on the interactive desktop; not a replacement for a display driver
// or a security boundary against a person using the local keyboard/system UI.
sealed class PrivacyScreen : IDisposable
{
    [DllImport("user32.dll", SetLastError = true)] static extern bool SetWindowDisplayAffinity(IntPtr window, uint affinity);
    [DllImport("user32.dll", SetLastError = true)] static extern bool SetWindowPos(IntPtr window, IntPtr after, int x, int y, int cx, int cy, uint flags);
    [DllImport("user32.dll", SetLastError = true)] static extern IntPtr OpenInputDesktop(uint flags, bool inherit, uint access);
    [DllImport("user32.dll")] static extern bool CloseDesktop(IntPtr desktop);
    [DllImport("user32.dll", CharSet = CharSet.Unicode, SetLastError = true)] static extern bool GetUserObjectInformation(IntPtr handle, int index, StringBuilder name, int bytes, out int required);
    [DllImport("user32.dll", SetLastError = true)] static extern bool SetLayeredWindowAttributes(IntPtr window, uint key, byte alpha, uint flags);
    [DllImport("dwmapi.dll")] static extern int DwmFlush();
    readonly Thread thread;
    readonly TaskCompletionSource<Control> ready = new(TaskCreationOptions.RunContinuationsAsynchronously);
    readonly List<Cover> covers = new();
    Control? dispatcher;
    Exception? failure;
    bool disposed;

    public PrivacyScreen()
    {
        if (!OperatingSystem.IsWindowsVersionAtLeast(10, 0, 19041))
            throw new IOException("화면 감추기는 Windows 10 2004 이상에서 지원됩니다.");
        EnsureInteractiveDesktop();
        thread = new Thread(Run) { IsBackground = true, Name = "TARGET privacy screen" };
        thread.SetApartmentState(ApartmentState.STA);
        thread.Start();
        try { dispatcher = ready.Task.GetAwaiter().GetResult(); }
        catch { thread.Join(); throw; }
    }

    public static void EnsureInteractiveDesktop()
    {
        IntPtr desktop = OpenInputDesktop(0, false, 1);
        if (desktop == IntPtr.Zero) throw new IOException("화면 감추기 중에는 잠금/UAC 보안 화면을 제어할 수 없습니다.");
        try
        {
            var name = new StringBuilder(256);
            if (!GetUserObjectInformation(desktop, 2, name, 512, out _) ||
                !string.Equals(name.ToString(), "Default", StringComparison.OrdinalIgnoreCase))
                throw new IOException("화면 감추기 중에는 잠금/UAC 보안 화면을 제어할 수 없습니다.");
        }
        finally { CloseDesktop(desktop); }
    }

    void Run()
    {
        try
        {
            using var control = new Control();
            _ = control.Handle;
            RefreshCovers();
            using var timer = new System.Windows.Forms.Timer { Interval = 100 };
            timer.Tick += (_, _) =>
            {
                try { RefreshCovers(); }
                catch (Exception ex) { failure = ex; timer.Stop(); }
            };
            timer.Start();
            ready.TrySetResult(control);
            Application.Run();
        }
        catch (Exception ex) { failure = ex; ready.TrySetException(ex); }
        finally { foreach (var cover in covers) cover.Dispose(); covers.Clear(); }
    }

    void RefreshCovers()
    {
        var bounds = Screen.AllScreens.Select(s => s.Bounds).ToArray();
        // Add coverage before removing obsolete displays.
        foreach (var rectangle in bounds)
        {
            if (covers.Any(c => c.Bounds == rectangle)) continue;
            var cover = new Cover { Bounds = rectangle };
            try
            {
                _ = cover.Handle;
                if (!SetLayeredWindowAttributes(cover.Handle, 0, 255, 2)) throw new Win32Exception(Marshal.GetLastWin32Error());
                if (!SetWindowDisplayAffinity(cover.Handle, 0x11)) throw new Win32Exception(Marshal.GetLastWin32Error());
                cover.Show();
                covers.Add(cover);
            }
            catch { cover.Dispose(); throw; }
        }
        foreach (var cover in covers.Where(c => !bounds.Contains(c.Bounds)).ToArray())
        { covers.Remove(cover); cover.Dispose(); }
        foreach (var cover in covers)
            if (!SetWindowPos(cover.Handle, new IntPtr(-1), 0, 0, 0, 0, 0x13))
                throw new Win32Exception(Marshal.GetLastWin32Error());
        if (covers.Count == 0) throw new IOException("감출 모니터를 찾을 수 없습니다.");
        Marshal.ThrowExceptionForHR(DwmFlush());
    }

    public void EnsureReady()
    {
        ObjectDisposedException.ThrowIf(disposed, this);
        EnsureInteractiveDesktop();
        if (failure != null || !thread.IsAlive) throw new IOException("TARGET 화면 감추기 실패", failure);
        dispatcher!.Invoke((Action)(() =>
        {
            if (failure != null) throw new IOException("TARGET 화면 감추기 실패", failure);
            RefreshCovers();
        }));
    }

    public void Dispose()
    {
        if (disposed) return;
        disposed = true;
        if (thread.IsAlive && dispatcher != null)
        {
            try { dispatcher.Invoke((Action)Application.ExitThread); }
            catch (InvalidOperationException) { }
            thread.Join();
        }
    }

    sealed class Cover : Form
    {
        public Cover()
        {
            FormBorderStyle = FormBorderStyle.None;
            StartPosition = FormStartPosition.Manual;
            BackColor = Color.Black;
            ShowInTaskbar = false;
            TopMost = true;
            AutoScaleMode = AutoScaleMode.None;
        }
        protected override bool ShowWithoutActivation => true;
        protected override CreateParams CreateParams
        {
            get
            {
                var value = base.CreateParams;
                // Layered + transparent lets remote clicks reach the applications below.
                value.ExStyle |= 0x08000000 | 0x80 | 0x80000 | 0x20;
                return value;
            }
        }
    }
}
