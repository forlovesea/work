namespace TeamPCRemoteControl;

// Shared, deterministic retry budget. A successful TLS connection alone does not
// reset it: only an authenticated pairing completes session recovery.
sealed class SessionReconnect
{
    public const int DefaultAttempts = 3, MaxAttempts = 10;
    public const int DelayMilliseconds = 5000, AttemptMilliseconds = 20000;
    public bool Active { get; private set; }
    public int Limit { get; private set; }
    public int Used { get; private set; }
    public long NextAttemptAt { get; private set; }
    public long Deadline { get; private set; }
    public void Begin(int attempts, long now)
    {
        if (Active) return;
        Limit = Math.Clamp(attempts, 0, MaxAttempts);
        Used = 0; Active = true;
        NextAttemptAt = now + DelayMilliseconds;
        Deadline = now + DelayMilliseconds + Limit * AttemptMilliseconds;
    }
    public bool Exhausted(long now) => Active && (Limit == 0 || now >= Deadline || (Used >= Limit && now >= NextAttemptAt));
    public bool TryAttempt(long now)
    {
        if (!Active || Exhausted(now) || Used >= Limit || now < NextAttemptAt) return false;
        Used++; NextAttemptAt = now + AttemptMilliseconds;
        return true;
    }
    public void Reset() { Active = false; Used = 0; Deadline = NextAttemptAt = 0; }
}

static class CaptureShortcut
{
    public static int[] KeysFor(string name) => name switch
    {
        "screen" => new[] { 0x2C },
        "window" => new[] { 0x12, 0x2C },
        "save" => new[] { 0x5B, 0x2C },
        "region" => new[] { 0x5B, 0x10, 0x53 },
        _ => throw new ArgumentException("지원하지 않는 캡처 키입니다.")
    };
    public static void Send(string name, Action<int, bool> send)
    {
        var keys = KeysFor(name);
        var pressed = new List<int>();
        try { foreach (int key in keys) { pressed.Add(key); send(key, true); } }
        finally { foreach (int key in pressed.AsEnumerable().Reverse()) { try { send(key, false); } catch (IOException) { } } }
    }
}
