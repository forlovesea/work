using System.ComponentModel;
using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Text;
using Microsoft.Win32.SafeHandles;

namespace TeamPCRemoteControl;

static class WindowsSession
{
    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)] struct StartupInfo
    {
        public int Size; public string? Reserved, Desktop, Title;
        public int X, Y, Width, Height, XChars, YChars, Fill, Flags;
        public short Show, ReservedSize; public IntPtr ReservedData, Input, Output, Error;
    }
    [StructLayout(LayoutKind.Sequential)] struct ProcessInfo { public IntPtr Process, Thread; public uint Id, ThreadId; }
    [StructLayout(LayoutKind.Sequential)] struct Luid { public uint Low; public int High; }
    [StructLayout(LayoutKind.Sequential)] struct Privilege { public uint Count; public Luid Id; public uint Attributes; }
    [StructLayout(LayoutKind.Sequential)] struct Blob { public int Length; public IntPtr Data; }
    [DllImport("kernel32.dll")] public static extern uint WTSGetActiveConsoleSessionId();
    [DllImport("kernel32.dll", SetLastError = true)] public static extern bool CloseHandle(IntPtr handle);
    [DllImport("advapi32.dll", SetLastError = true)] static extern bool OpenProcessToken(IntPtr process, uint access, out IntPtr token);
    [DllImport("advapi32.dll", SetLastError = true)] static extern bool DuplicateTokenEx(IntPtr token, uint access, IntPtr attributes, int level, int type, out IntPtr duplicate);
    [DllImport("advapi32.dll", SetLastError = true)] static extern bool SetTokenInformation(IntPtr token, int kind, ref uint value, int size);
    [DllImport("advapi32.dll", CharSet = CharSet.Unicode, SetLastError = true)] static extern bool LookupPrivilegeValue(string? system, string name, out Luid luid);
    [DllImport("advapi32.dll", SetLastError = true)] static extern bool AdjustTokenPrivileges(IntPtr token, bool disableAll, ref Privilege state, uint size, IntPtr previous, IntPtr returned);
    [DllImport("advapi32.dll", CharSet = CharSet.Unicode, SetLastError = true)] static extern bool CreateProcessAsUser(IntPtr token, string application, StringBuilder command, IntPtr processAttributes, IntPtr threadAttributes, bool inherit, uint flags, IntPtr environment, string directory, ref StartupInfo startup, out ProcessInfo process);
    [DllImport("advapi32.dll", SetLastError = true)] static extern bool ImpersonateLoggedOnUser(IntPtr token);
    [DllImport("advapi32.dll", SetLastError = true)] static extern bool RevertToSelf();
    [DllImport("sas.dll")] static extern void SendSAS(bool asUser);
    [DllImport("kernel32.dll", SetLastError = true)] public static extern bool GetNamedPipeClientProcessId(SafePipeHandle pipe, out uint id);
    [DllImport("kernel32.dll", SetLastError = true)] public static extern bool GetNamedPipeServerProcessId(SafePipeHandle pipe, out uint id);
    [DllImport("crypt32.dll", SetLastError = true)] static extern bool CryptUnprotectData(ref Blob input, IntPtr description, IntPtr entropy, IntPtr reserved, IntPtr prompt, uint flags, out Blob output);
    [DllImport("kernel32.dll")] static extern IntPtr LocalFree(IntPtr memory);
    static void Check(bool success) { if (!success) throw new Win32Exception(Marshal.GetLastWin32Error()); }
    public static string Unprotect(string value)
    {
        byte[] raw = Convert.FromBase64String(value);
        var input = new Blob { Length = raw.Length, Data = Marshal.AllocHGlobal(raw.Length) };
        Blob output = default;
        try
        {
            Marshal.Copy(raw, 0, input.Data, raw.Length);
            Check(CryptUnprotectData(ref input, IntPtr.Zero, IntPtr.Zero, IntPtr.Zero, IntPtr.Zero, 1, out output));
            byte[] plain = new byte[output.Length];
            Marshal.Copy(output.Data, plain, 0, plain.Length);
            try { return Encoding.UTF8.GetString(plain); }
            finally { System.Security.Cryptography.CryptographicOperations.ZeroMemory(plain); }
        }
        finally { Marshal.FreeHGlobal(input.Data); if (output.Data != IntPtr.Zero) LocalFree(output.Data); }
    }
    static IntPtr SessionToken(uint session)
    {
        Check(OpenProcessToken(Process.GetCurrentProcess().Handle, 0x002B, out var token));
        try
        {
            foreach (string name in new[] { "SeTcbPrivilege", "SeAssignPrimaryTokenPrivilege", "SeIncreaseQuotaPrivilege" })
            {
                Check(LookupPrivilegeValue(null, name, out var luid));
                var privilege = new Privilege { Count = 1, Id = luid, Attributes = 2 };
                Check(AdjustTokenPrivileges(token, false, ref privilege, 0, IntPtr.Zero, IntPtr.Zero));
                if (Marshal.GetLastWin32Error() == 1300) throw new Win32Exception(1300);
            }
            Check(DuplicateTokenEx(token, 0xF01FF, IntPtr.Zero, 2, 1, out var duplicate));
            try { Check(SetTokenInformation(duplicate, 12, ref session, sizeof(uint))); return duplicate; }
            catch { CloseHandle(duplicate); throw; }
        }
        finally { CloseHandle(token); }
    }
    public static Process Launch(uint session, string pipe)
    {
        IntPtr token = SessionToken(session);
        try
        {
            string exe = Environment.ProcessPath ?? throw new IOException("Service executable missing.");
            var startup = new StartupInfo { Size = Marshal.SizeOf<StartupInfo>(), Desktop = @"winsta0\default", Flags = 1, Show = 0 };
            var command = new StringBuilder($"\"{exe}\" --worker {pipe} {Environment.ProcessId}");
            Check(CreateProcessAsUser(token, exe, command, IntPtr.Zero, IntPtr.Zero, false, 0x08000000, IntPtr.Zero, AppContext.BaseDirectory, ref startup, out var process));
            try { return Process.GetProcessById(checked((int)process.Id)); }
            finally { CloseHandle(process.Process); CloseHandle(process.Thread); }
        }
        finally { CloseHandle(token); }
    }
    public static void SecureAttention(uint session)
    {
        // Called only by the SCM service after HOST authentication and pairing.
        using var policy = Microsoft.Win32.Registry.LocalMachine.OpenSubKey(@"SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System");
        if (policy?.GetValue("SoftwareSASGeneration") is not int allowed || allowed is not (1 or 3))
            throw new IOException("Ctrl+Alt+Del 전송을 위해 TARGET의 ‘소프트웨어 보안 주의 시퀀스 사용 안 함 또는 사용’ 정책에서 서비스를 허용해야 합니다.");
        IntPtr token = SessionToken(session);
        try
        {
            Check(ImpersonateLoggedOnUser(token));
            try { SendSAS(false); }
            finally { if (!RevertToSelf()) Environment.FailFast("Unable to revert service impersonation."); }
        }
        finally { CloseHandle(token); }
    }
}
