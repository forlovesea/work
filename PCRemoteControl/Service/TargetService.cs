using System.Text.Json;

namespace PCRemoteControl;

sealed class TargetService
{
    public async Task Run(CancellationToken token)
    {
        var config = ServiceConfig.Load();
        string key = WindowsSession.Unprotect(config.ProtectedKey);
        if (key.Length != 64) throw new IOException("Invalid device key.");
        while (!token.IsCancellationRequested)
        {
            try
            {
                using var connection = new Connection();
                await connection.Open(config.Server, config.Port,
                    new { type = "hello", role = "target", id = config.Id, name = config.Name, media = "relay-jpeg", device_key = key },
                    _ => null, token, deviceAuthentication: true);
                DiagnosticLog.Write("service", "TARGET authenticated; awaiting HOST");
                await Connected(connection, token);
            }
            catch (OperationCanceledException) when (token.IsCancellationRequested) { break; }
            catch (RelayCertificateException ex)
            {
                DiagnosticLog.Write("certificate", ex.Message);
                // Fail closed until the administrator fixes the certificate and restarts the service.
                await Task.Delay(Timeout.Infinite, token);
            }
            catch (Exception ex) { DiagnosticLog.Write("connection", ex.GetType().Name + ": " + ex.Message); }
            await Task.Delay(TimeSpan.FromSeconds(15), token);
        }
    }
    static async Task Connected(Connection connection, CancellationToken token)
    {
        using var worker = new WorkerBroker();
        using var reads = CancellationTokenSource.CreateLinkedTokenSource(token);
        Task<JsonElement> incoming = connection.Read(reads.Token);
        bool paired = false;
        string? catalog = null, lastError = null;
        long pingAt = 0, captureAt = 0, sasAt = 0;
        try
        {
            while (!token.IsCancellationRequested)
            {
                long now = Environment.TickCount64;
                if (now >= pingAt) { await connection.Send(new { type = "ping" }, token); pingAt = now + 10000; }
                if (incoming.IsCompleted)
                {
                    var message = await incoming;
                    string? type = message.GetProperty("type").GetString();
                    if (type == "paired") { paired = true; catalog = lastError = null; captureAt = 0; DiagnosticLog.Write("session", "HOST paired"); }
                    else if (type == "ended") { paired = false; worker.Dispose(); catalog = null; DiagnosticLog.Write("session", "HOST disconnected"); }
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
                            else if (action is "monitors" or "select_monitor" or "release" or "key" or "mouse")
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
                            monitor = result.GetProperty("selected_monitor"), desktop_epoch = result.GetProperty("desktop_epoch") }, token);
                        lastError = null; captureAt = Environment.TickCount64 + 150;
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
            reads.Cancel();
            try { await incoming; } catch (Exception) { }
        }
    }
    static string Catalog(JsonElement value) => value.GetProperty("monitors").GetRawText() + value.GetProperty("selected_monitor").GetRawText() + value.GetProperty("desktop_epoch").GetRawText();
    static Task PublishCatalog(Connection connection, JsonElement value, bool restart, CancellationToken token) =>
        connection.Send(new { type = "frame", monitors = value.GetProperty("monitors"), selected_monitor = value.GetProperty("selected_monitor"),
            desktop_epoch = value.GetProperty("desktop_epoch"), secure_desktop_control = true, restart_media = restart }, token);
}
