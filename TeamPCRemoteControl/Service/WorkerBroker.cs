using System.Diagnostics;
using System.IO.Pipes;
using System.Text.Json;

namespace TeamPCRemoteControl;

sealed class WorkerBroker : IDisposable
{
    internal const string PipePrefix = "TeamPCRemoteControl-";
    internal static bool ValidPipe(string name) => name.StartsWith(PipePrefix, StringComparison.Ordinal) &&
        Guid.TryParseExact(name[PipePrefix.Length..], "N", out _);
    readonly bool lockOnExit;
    public WorkerBroker(bool lockOnExit = true) => this.lockOnExit = lockOnExit;
    NamedPipeServerStream? pipe;
    Process? child;
    uint session = uint.MaxValue;
    public uint Session => session;
    public async Task<JsonElement> Request(object command, CancellationToken token)
    {
        using var deadline = CancellationTokenSource.CreateLinkedTokenSource(token);
        deadline.CancelAfter(TimeSpan.FromSeconds(10));
        try
        {
            uint active = WindowsSession.WTSGetActiveConsoleSessionId();
            if (active == uint.MaxValue || active == 0) throw new IOException("활성 콘솔 세션을 찾을 수 없습니다. 잠시 후 다시 시도합니다.");
            if (pipe == null || child == null || child.HasExited || session != active)
            {
                Dispose();
                string name = PipePrefix + Guid.NewGuid().ToString("N");
                // LocalSystem only. Random name + first instance + OS PID check prevent pipe substitution.
                pipe = new NamedPipeServerStream(name, PipeDirection.InOut, 1, PipeTransmissionMode.Byte,
                    PipeOptions.Asynchronous | PipeOptions.CurrentUserOnly | PipeOptions.FirstPipeInstance);
                child = WindowsSession.Launch(active, name);
                session = active;
                await pipe.WaitForConnectionAsync(deadline.Token);
                if (!WindowsSession.GetNamedPipeClientProcessId(pipe.SafePipeHandle, out uint pid) || pid != child.Id)
                    throw new UnauthorizedAccessException("Unexpected desktop worker.");
                DiagnosticLog.Write("worker", $"Connected console session {session}");
            }
            var request = JsonSerializer.Deserialize<Dictionary<string, JsonElement>>(JsonSerializer.Serialize(command))!;
            request["lock_on_exit"] = JsonSerializer.SerializeToElement(lockOnExit);
            await Wire.Write(pipe, request, deadline.Token);
            return await Wire.Read(pipe, deadline.Token);
        }
        catch { Dispose(); throw; }
    }
    public void Dispose()
    {
        // Closing IPC lets the worker release held input; force termination only if it cannot exit.
        pipe?.Dispose(); pipe = null;
        if (child != null)
        {
            try { if (!child.HasExited && !child.WaitForExit(5000)) { child.Kill(); child.WaitForExit(1000); } }
            catch (InvalidOperationException) { }
            catch (System.ComponentModel.Win32Exception) { }
            child.Dispose(); child = null;
        }
        session = uint.MaxValue;
    }
}
