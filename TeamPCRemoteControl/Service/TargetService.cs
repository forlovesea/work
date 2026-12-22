using System.Text.Json;

namespace TeamPCRemoteControl;

sealed class TargetService
{
    static void Registration(string message)
    {
        try { File.WriteAllText(Path.Combine(Program.DataDirectory, "enrollment.txt"), message); }
        catch (IOException) { }
    }
    readonly ServiceWatchdog watchdog = new();
    FileTransferServer? files;
    string? fileSession;
    void ResetFiles() { files?.Dispose(); files = null; fileSession = null; }
    readonly SessionReconnect recovery = new();
    WorkerBroker worker = null!;
    bool sessionOpen, paired, ending;
    int attempts = 3, negotiatedAttempts = 3;
    long holdAt;
    void BeginRecovery()
    {
        ResetFiles();
        if (ending) return;
        paired = false;
        recovery.Begin(Math.Min(attempts, negotiatedAttempts), Environment.TickCount64);
        DiagnosticLog.Write("reconnect", $"HOST recovery waiting; limit={recovery.Limit}");
    }
    async Task FinishSession()
    {
        ResetFiles();
        ending = true; paired = false; recovery.Reset();
        if (!sessionOpen) return;
        try
        {
            using var timeout = new CancellationTokenSource(TimeSpan.FromSeconds(10));
            var result = await worker.Request(new { action = "lock" }, timeout.Token);
            if (result.TryGetProperty("error", out var error)) throw new IOException(error.GetString());
            sessionOpen = false;
            worker.Dispose();
            DiagnosticLog.Write("session", "TARGET locked; session ended");
        }
        catch (Exception ex) { DiagnosticLog.Write("lock", "TARGET lock failed: " + ex.Message); }
    }
    async Task HoldSession(CancellationToken token)
    {
        if (!sessionOpen || Environment.TickCount64 < holdAt) return;
        holdAt = Environment.TickCount64 + 5000;
        try { await worker.Request(new { action = "hold" }, token); }
        catch (Exception ex) when (!token.IsCancellationRequested) { DiagnosticLog.Write("hold", ex.Message); }
    }
    public async Task Run(CancellationToken token)
    {
        using var monitor = watchdog;
        monitor.Start(token);
        DiagnosticLog.Write("service", $"TARGET started pid={Environment.ProcessId}; watchdog enabled");
        var config = ServiceConfig.Load();
        var marker = Path.Combine(Program.DataDirectory, "enroll.once");
        bool enroll = File.Exists(marker);
        if (enroll) File.Delete(marker);
        attempts = negotiatedAttempts = config.ReconnectAttempts;
        using var broker = new WorkerBroker();
        worker = broker;
        string key = WindowsSession.Unprotect(config.ProtectedKey);
        if (key.Length != 64) throw new IOException("Invalid device key.");
        try
        {
            while (!token.IsCancellationRequested)
            {
                watchdog.Pulse();
                if (recovery.Active)
                {
                    while (recovery.Active && !recovery.TryAttempt(Environment.TickCount64))
                    {
                        watchdog.Pulse();
                        if (recovery.Exhausted(Environment.TickCount64)) { await FinishSession(); break; }
                        await HoldSession(token);
                        await Task.Delay(100, token);
                    }
                    if (recovery.Active) DiagnosticLog.Write("reconnect", $"Relay attempt {recovery.Used}/{recovery.Limit}");
                }
                try
                {
                    using var connection = new Connection();
                    await connection.Open(config.Server, config.Port,
                        new { type = "hello", role = "target", email = config.Email, enroll, id = config.Id, name = config.Name, media = "relay-jpeg", file_transfer = FileProtocol.Version, device_key = key,
                            reconnect_attempts = config.ReconnectAttempts }, request =>
                            {
                                watchdog.Suspend();
                                Registration($"등록 번호 {request} · 5분 안에 이메일 링크에서 이 번호를 입력하세요.");
                            }, token, deviceAuthentication: true,
                        connectAddress: config.ConnectAddress);
                    enroll = false; watchdog.Pulse(); Registration($"인증 완료 · {config.Email} · HOST 접속 대기");
                    DiagnosticLog.Write("service", "TARGET authenticated; awaiting HOST");
                    await Connected(connection, config, token);
                }
                catch (OperationCanceledException) when (token.IsCancellationRequested) { break; }
                catch (RelayCertificateException ex)
                {
                    Registration(ex.Message);
                    DiagnosticLog.Write("certificate", ex.Message);
                    await FinishSession();
                    watchdog.Suspend(); // Requires administrator intervention.
                    await Task.Delay(Timeout.Infinite, token);
                }
                catch (LoginException ex)
                {
                    Registration(ex.Message + " · 설치 / 인증으로 재시도하세요.");
                    DiagnosticLog.Write("authentication", ex.Message);
                    await FinishSession();
                    watchdog.Suspend(); // Requires administrator intervention.
                    await Task.Delay(Timeout.Infinite, token);
                }
                catch (Exception ex)
                {
                    Registration("Relay 재연결 대기 중 · " + ex.Message);
                    DiagnosticLog.Write("connection", ex.GetType().Name + ": " + ex.Message);
                    if (sessionOpen) BeginRecovery();
                }
                if (!recovery.Active) await Task.Delay(TimeSpan.FromSeconds(5), token);
            }
        }
        finally { await FinishSession(); }
    }
    async Task Connected(Connection connection, ServiceConfig config, CancellationToken token)
    {
        using var reads = CancellationTokenSource.CreateLinkedTokenSource(token);
        Task<JsonElement> incoming = connection.Read(reads.Token);
        string? catalog = null, lastError = null;
        long pingAt = 0, captureAt = 0, sasAt = 0;
        try
        {
            while (!token.IsCancellationRequested)
            {
                watchdog.Pulse();
                long now = Environment.TickCount64;
                if (recovery.Exhausted(now))
                {
                    await FinishSession();
                    await connection.Send(new { type = "disconnect" }, token);
                }
                if (!paired)
                {
                    if (recovery.Active) await HoldSession(token);
                    else if (sessionOpen && now >= holdAt) { holdAt = now + 5000; await FinishSession(); }
                }
                if (now >= pingAt) { await connection.Send(new { type = "ping" }, token); pingAt = now + 10000; }
                if (incoming.IsCompleted)
                {
                    var message = await incoming;
                    string? type = message.GetProperty("type").GetString();
                    if (type == "paired")
                    {
                        ResetFiles(); ending = false; paired = sessionOpen = true; recovery.Reset();
                        if (message.TryGetProperty("file_transfer", out var capability) && capability.GetString() == FileProtocol.Version &&
                            message.TryGetProperty("file_session", out var identity) && Guid.TryParseExact(identity.GetString(), "N", out _))
                        {
                            fileSession = identity.GetString();
                            try { files = new FileTransferServer(config.SharedDirectory); }
                            catch (Exception ex) { DiagnosticLog.Write("file", ex.Message); }
                        }
                        negotiatedAttempts = message.TryGetProperty("reconnect_attempts", out var budget) && budget.TryGetInt32(out int count)
                            ? Math.Clamp(count, 0, 10) : attempts;
                        catalog = lastError = null; captureAt = 0; DiagnosticLog.Write("session", "HOST paired");
                    }
                    else if (type == "ended")
                    {
                        if (sessionOpen && message.TryGetProperty("reason", out var reason) && reason.GetString() == "connection_lost") BeginRecovery();
                        else await FinishSession();
                        catalog = null;
                    }
                    else if (type == "file" && paired && fileSession != null &&
                        message.GetProperty("session").GetString() == fileSession && message.GetProperty("side").GetString() == "request")
                    {
                        Task<object> operation = files != null ? files.HandleAsync(message) : Task.FromResult<object>(new { type = "file", side = "response", session = fileSession,
                            id = message.GetProperty("id").GetString(), ok = false, error = "TARGET 공유 폴더를 열 수 없습니다." });
                        try
                        {
                            // Disk flushes can outlast the worker/Relay idle timeout.
                            // Keep both alive while final file verification is pending.
                            while (!operation.IsCompleted)
                            {
                                watchdog.Pulse();
                                await Task.WhenAny(operation, Task.Delay(1000, token));
                                token.ThrowIfCancellationRequested();
                                if (Environment.TickCount64 >= pingAt)
                                { await connection.Send(new { type = "ping" }, token); pingAt = Environment.TickCount64 + 10000; }
                                if (!operation.IsCompleted) await HoldSession(token);
                            }
                            await connection.Send(await operation, token);
                        }
                        catch
                        {
                            files?.Dispose();
                            _ = operation.ContinueWith(t => _ = t.Exception, TaskContinuationOptions.OnlyOnFaulted);
                            throw;
                        }
                    }
                    else if (type == "input" && paired)
                    {
                        string? action = message.GetProperty("action").GetString();
                        try
                        {
                            if (action == "sas")
                            {
                                if (now >= sasAt)
                                {
                                    await worker.Request(new { action = "release" }, token);
                                    WindowsSession.SecureAttention(worker.Session);
                                    sasAt = now + 3000;
                                }
                            }
                            else if (action is "monitors" or "select_monitor" or "release" or "key" or "mouse" or "capture_shortcut")
                            {
                                var result = await worker.Request(message, token);
                                if (result.TryGetProperty("error", out var error)) throw new IOException(error.GetString());
                                if (action is "monitors" or "select_monitor")
                                {
                                    await PublishCatalog(connection, result, true, token);
                                    catalog = Catalog(result); captureAt = 0;
                                }
                            }
                        }
                        catch (Exception ex) when (!token.IsCancellationRequested)
                        {
                            await connection.Send(new { type = "frame", capture_error = "서비스 입력 처리 실패: " + ex.Message }, token);
                        }
                    }
                    incoming = connection.Read(reads.Token);
                }
                now = Environment.TickCount64;
                if (paired && now >= captureAt)
                {
                    try
                    {
                        var result = await worker.Request(new { action = "capture" }, token);
                        if (result.TryGetProperty("error", out var error)) throw new IOException(error.GetString());
                        string current = Catalog(result);
                        if (current != catalog) { await PublishCatalog(connection, result, true, token); catalog = current; }
                        await connection.Send(new { type = "frame", data = result.GetProperty("data"), width = result.GetProperty("width"),
                            height = result.GetProperty("height"), nearly_black = result.GetProperty("nearly_black"),
                            monitor = result.GetProperty("selected_monitor"), desktop_epoch = result.GetProperty("desktop_epoch"),
                            cursor_shape = result.GetProperty("cursor_shape") }, token);
                        lastError = null; captureAt = Environment.TickCount64 + (files?.IsBusy == true ? 500 : 150);
                    }
                    catch (Exception ex) when (!token.IsCancellationRequested)
                    {
                        if (lastError != ex.Message) DiagnosticLog.Write("capture", ex.GetType().Name + ": " + ex.Message);
                        lastError = ex.Message;
                        await connection.Send(new { type = "frame", capture_error = "TARGET 서비스 캡처 실패: " + ex.Message }, token);
                        captureAt = Environment.TickCount64 + 2000;
                    }
                }
                await Task.WhenAny(incoming, Task.Delay(20, token));
            }
        }
        finally
        {
            ResetFiles(); reads.Cancel();
            try { await incoming; } catch (Exception) { }
        }
    }
    static string Catalog(JsonElement value) => value.GetProperty("monitors").GetRawText() + value.GetProperty("selected_monitor").GetRawText() + value.GetProperty("desktop_epoch").GetRawText();
    static Task PublishCatalog(Connection connection, JsonElement value, bool restart, CancellationToken token) =>
        connection.Send(new { type = "frame", monitors = value.GetProperty("monitors"), selected_monitor = value.GetProperty("selected_monitor"),
            desktop_epoch = value.GetProperty("desktop_epoch"), secure_desktop_control = true, restart_media = restart }, token);
}
