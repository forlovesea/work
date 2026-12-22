namespace TeamPCRemoteControl;

// Only the service work loop advances this timestamp, never a periodic timer.
sealed class ServiceWatchdog : IDisposable
{
    readonly ManualResetEvent shutdown = new(false);
    Thread? thread;
    long lastProgress = -1;
    long suspect = -1;

    public void Pulse() => Pulse(Environment.TickCount64);
    internal void Pulse(long now) => Interlocked.Exchange(ref lastProgress, now);
    public void Suspend() => Interlocked.Exchange(ref lastProgress, -1);

    internal bool ShouldRecover(long now, bool stopping)
    {
        long progress = Interlocked.Read(ref lastProgress);
        if (stopping || progress < 0 || now - progress < 90_000)
        {
            suspect = -1;
            return false;
        }
        if (suspect == progress) return true;
        suspect = progress;
        return false;
    }

    public void Start(CancellationToken stop)
    {
        Pulse();
        thread = new Thread(() =>
        {
            while (!shutdown.WaitOne(5000) && !stop.IsCancellationRequested)
            {
                if (!ShouldRecover(Environment.TickCount64, stop.IsCancellationRequested)) continue;
                // Even a blocked log writer must not prevent recovery.
                var log = Task.Run(() => DiagnosticLog.Write("watchdog", "No service loop progress for 90s; requesting SCM recovery"));
                Task.WaitAny(new[] { log }, 1000);
                if (shutdown.WaitOne(0) || !ShouldRecover(Environment.TickCount64, stop.IsCancellationRequested)) continue;
                // End only this service instance. SCM owns restart delays and operator controls.
                Environment.Exit(1);
            }
        }) { IsBackground = true, Name = "TARGET service watchdog" };
        thread.Start();
    }

    public void Dispose()
    {
        shutdown.Set();
        thread?.Join();
        shutdown.Dispose();
    }
}
