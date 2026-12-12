using System.Runtime.InteropServices;
using System.Text.Json;
using System.ComponentModel;
using System.Text;

namespace PCRemoteControl;
static class Desktop
{
    [StructLayout(LayoutKind.Sequential)] struct MouseInput { public int x, y; public uint data, flags, time; public UIntPtr extra; }
    [StructLayout(LayoutKind.Sequential)] struct KeyInput { public ushort key, scan; public uint flags, time; public UIntPtr extra; }
    [StructLayout(LayoutKind.Explicit)] struct InputUnion { [FieldOffset(0)] public MouseInput mouse; [FieldOffset(0)] public KeyInput key; }
    [StructLayout(LayoutKind.Sequential)] struct Input { public uint type; public InputUnion value; }
    [StructLayout(LayoutKind.Sequential)] struct CursorInfo { public uint Size, Flags; public IntPtr Cursor; public Point Position; }
    [DllImport("user32.dll", SetLastError = true)] static extern uint SendInput(uint count, Input[] inputs, int size);
    [DllImport("user32.dll", SetLastError = true)] static extern bool GetCursorInfo(ref CursorInfo info);
    [DllImport("user32.dll")] static extern IntPtr LoadCursor(IntPtr instance, IntPtr cursorName);
    [DllImport("user32.dll", SetLastError = true)] static extern IntPtr GetDC(IntPtr hwnd);
    [DllImport("user32.dll")] static extern int ReleaseDC(IntPtr hwnd, IntPtr dc);
    [DllImport("gdi32.dll", SetLastError = true)] static extern bool BitBlt(IntPtr destination, int x, int y, int width, int height, IntPtr source, int sourceX, int sourceY, uint operation);
    [DllImport("user32.dll", SetLastError = true)] static extern IntPtr OpenInputDesktop(uint flags, bool inherit, uint access);
    [DllImport("user32.dll")] static extern bool CloseDesktop(IntPtr desktop);
    [DllImport("user32.dll", CharSet = CharSet.Unicode, SetLastError = true)] static extern bool GetUserObjectInformation(IntPtr handle, int index, StringBuilder name, int bytes, out int required);
    [DllImport("user32.dll")] static extern IntPtr GetThreadDesktop(uint threadId);
    [DllImport("kernel32.dll")] static extern uint GetCurrentThreadId();
    [DllImport("user32.dll", SetLastError = true)] static extern bool LockWorkStation();
    [DllImport("wtsapi32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    static extern bool WTSQuerySessionInformation(IntPtr server, int session, int infoClass, out IntPtr buffer, out uint bytes);
    [DllImport("wtsapi32.dll")] static extern void WTSFreeMemory(IntPtr buffer);
    // WTSINFOEXW prefix: Level, 8-byte-aligned union, SessionId, State, Flags.
    // The full union contains LARGE_INTEGER fields; use native alignment, not a packed prefix.
    [StructLayout(LayoutKind.Explicit, Size = 24)]
    struct SessionInfo
    {
        [FieldOffset(0)] public uint Level;
        [FieldOffset(8)] public uint SessionId;
        [FieldOffset(12)] public int State;
        [FieldOffset(16)] public int Flags;
    }
    public static bool IsLocked()
    {
        int session = System.Diagnostics.Process.GetCurrentProcess().SessionId;
        if (!WTSQuerySessionInformation(IntPtr.Zero, session, 25, out var buffer, out uint bytes))
            throw new Win32Exception(Marshal.GetLastWin32Error(), "TARGET 잠금 상태 확인 실패");
        try
        {
            if (bytes < Marshal.SizeOf<SessionInfo>()) throw new IOException("Invalid WTS session information.");
            var info = Marshal.PtrToStructure<SessionInfo>(buffer);
            if (info.Level != 1 || info.SessionId != session || info.Flags is not (0 or 1))
                throw new IOException("TARGET 잠금 상태를 확인할 수 없습니다.");
            return info.Flags == 0;
        }
        finally { WTSFreeMemory(buffer); }
    }
    public static void Lock()
    {
        Release();
        if (IsLocked()) return;
        if (!LockWorkStation()) throw new Win32Exception(Marshal.GetLastWin32Error(), "TARGET 잠금 요청 실패");
        // LockWorkStation is asynchronous. UAC also switches desktops, so verify
        // the session's actual lock state before removing the privacy cover.
        long until = Environment.TickCount64 + 3000;
        while (!IsLocked() && Environment.TickCount64 < until) Thread.Sleep(50);
        if (!IsLocked()) throw new IOException("TARGET 잠금 확인 시간 초과");
    }
    static readonly HashSet<int> keys = new();
    static readonly HashSet<string> buttons = new();
    static readonly IntPtr sizeNwse = LoadCursor(IntPtr.Zero, new IntPtr(32642));
    static readonly IntPtr sizeNesw = LoadCursor(IntPtr.Zero, new IntPtr(32643));
    static readonly IntPtr sizeWe = LoadCursor(IntPtr.Zero, new IntPtr(32644));
    static readonly IntPtr sizeNs = LoadCursor(IntPtr.Zero, new IntPtr(32645));

    static string CursorShape(Rectangle bounds)
    {
        var info = new CursorInfo { Size = (uint)Marshal.SizeOf<CursorInfo>() };
        if (!GetCursorInfo(ref info) || (info.Flags & 1) == 0 || !bounds.Contains(info.Position)) return "arrow";
        if (info.Cursor == sizeNwse) return "size_nwse";
        if (info.Cursor == sizeNesw) return "size_nesw";
        if (info.Cursor == sizeWe) return "size_we";
        if (info.Cursor == sizeNs) return "size_ns";
        return "arrow";
    }

    static void Send(Input input)
    {
        if (SendInput(1, new[] { input }, Marshal.SizeOf<Input>()) != 1)
            throw new IOException("Windows가 입력을 차단했습니다. 관리자 창/잠금 화면 여부를 확인하세요.");
    }
    static void Key(int code, bool down) => Send(new Input { type = 1, value = new InputUnion { key = new KeyInput { key = (ushort)code, flags = (down ? 0u : 2u) | (code is 33 or 34 or 35 or 36 or 37 or 38 or 39 or 40 or 45 or 46 or 91 or 92 or 111 or 163 or 165 ? 1u : 0u) } } });
    static uint ButtonFlag(string button, bool down) => button switch { "left" => down ? 2u : 4u, "right" => down ? 8u : 16u, "middle" => down ? 32u : 64u, _ => 0u };
    public static void Release()
    {
        foreach (int key in keys.ToArray()) { try { Key(key, false); } catch (IOException) { } }
        foreach (string button in buttons.ToArray()) { try { Send(new Input { value = new InputUnion { mouse = new MouseInput { flags = ButtonFlag(button, false) } } }); } catch (IOException) { } }
        keys.Clear(); buttons.Clear();
    }
    public static void Apply(JsonElement m, Rectangle bounds, Rectangle? virtualBounds = null)
    {
        string? action = m.GetProperty("action").GetString();
        if (action == "release") { Release(); return; }
        if (action == "capture_shortcut")
        {
            Release();
            CaptureShortcut.Send(m.GetProperty("shortcut").GetString() ?? "", (code, down) =>
            {
                if (down) keys.Add(code);
                Key(code, down);
                if (!down) keys.Remove(code);
            });
            return;
        }
        if (action == "key")
        {
            int code = m.GetProperty("key").GetInt32();
            if (code < 1 || code > 254) return;
            bool down = m.GetProperty("down").GetBoolean();
            Key(code, down);
            if (down) keys.Add(code); else keys.Remove(code);
            return;
        }
        if (action != "mouse") return;
        double x = m.GetProperty("x").GetDouble(), y = m.GetProperty("y").GetDouble();
        if (!double.IsFinite(x) || !double.IsFinite(y)) return;
        Point position = MonitorInfo.MapInput(bounds, virtualBounds ?? SystemInformation.VirtualScreen, x, y);
        uint flags = 0x8000 | 0x4000 | 1, data = 0;
        if (m.TryGetProperty("button", out var b))
        {
            string button = b.GetString() ?? "";
            bool down = m.GetProperty("down").GetBoolean();
            flags |= ButtonFlag(button, down);
            if (down) buttons.Add(button); else buttons.Remove(button);
        }
        if (m.TryGetProperty("wheel", out var wheel)) { flags |= 0x800; data = unchecked((uint)Math.Clamp(wheel.GetInt32(), -1200, 1200)); }
        Send(new Input { value = new InputUnion { mouse = new MouseInput {
            x = position.X, y = position.Y, flags = flags, data = data } } });
    }
    public static CapturedFrame Capture(Rectangle bounds)
    {
        using var original = CaptureBitmap(bounds);
        return FrameCodec.Encode(original, CursorShape(bounds));
    }
    public static RawVideoFrame CaptureVideo(Rectangle bounds)
    {
        using var original = CaptureBitmap(bounds);
        return FrameCodec.ToVideoFrame(original);
    }
    static Bitmap CaptureBitmap(Rectangle bounds)
    {
        if (bounds.Width <= 0 || bounds.Height <= 0) throw new IOException("활성 모니터를 찾을 수 없습니다.");
        IntPtr input = OpenInputDesktop(0, false, 1); // Read desktop metadata only; never switch desktops.
        if (input == IntPtr.Zero) throw new Win32Exception(Marshal.GetLastWin32Error(), "TARGET의 잠금 화면 또는 보안 화면을 해제하세요.");
        try
        {
            var inputName = new StringBuilder(256);
            var threadName = new StringBuilder(256);
            if (!GetUserObjectInformation(input, 2, inputName, 512, out _) ||
                !GetUserObjectInformation(GetThreadDesktop(GetCurrentThreadId()), 2, threadName, 512, out _))
                throw new Win32Exception(Marshal.GetLastWin32Error());
            if (!string.Equals(inputName.ToString(), threadName.ToString(), StringComparison.OrdinalIgnoreCase))
                throw new IOException("TARGET의 잠금 화면 또는 UAC 보안 화면을 해제하세요.");
        }
        finally { CloseDesktop(input); }
        var original = FrameCodec.CreateSurface(bounds.Width, bounds.Height);
        try
        {
            using (var g = Graphics.FromImage(original))
            {
                IntPtr source = GetDC(IntPtr.Zero);
                if (source == IntPtr.Zero) throw new Win32Exception(Marshal.GetLastWin32Error());
                try
                {
                    IntPtr destination = g.GetHdc();
                    try
                    {
                        const uint sourceCopy = 0x00CC0020, captureLayered = 0x40000000;
                        if (!BitBlt(destination, 0, 0, bounds.Width, bounds.Height, source, bounds.X, bounds.Y, sourceCopy | captureLayered) &&
                            !BitBlt(destination, 0, 0, bounds.Width, bounds.Height, source, bounds.X, bounds.Y, sourceCopy))
                            throw new Win32Exception(Marshal.GetLastWin32Error(), "화면 캡처 실패. TARGET 로그인 상태와 모니터 연결을 확인하세요.");
                    }
                    finally { g.ReleaseHdc(destination); }
                }
                finally { ReleaseDC(IntPtr.Zero, source); }
            }
            return original;
        }
        catch { original.Dispose(); throw; }
    }
}
