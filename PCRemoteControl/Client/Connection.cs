using System.Buffers.Binary;
using System.Net.Security;
using System.Net.Sockets;
using System.Security.Authentication;
using System.Security.Cryptography.X509Certificates;
using System.Text.Json;

namespace PCRemoteControl;
sealed class LoginException(string message) : IOException(message);
sealed class RelayCertificateException(string message, Exception inner) : IOException(message, inner);

sealed class Connection : IDisposable
{
    public string? ResumeToken { get; private set; }
    readonly TcpClient tcp = new() { NoDelay = true };
    readonly SemaphoreSlim gate = new(1);
    SslStream stream = null!;
    public async Task Open(string host, int port, object hello, Func<CancellationToken, string?> requestCode, CancellationToken token, bool deviceAuthentication = false, bool automaticReconnect = false, string? connectAddress = null)
    {
        string endpoint = string.IsNullOrWhiteSpace(connectAddress) ? host : connectAddress.Trim();
        if (!string.IsNullOrWhiteSpace(connectAddress) && !System.Net.IPAddress.TryParse(endpoint, out _))
            throw new ArgumentException("접속 IP에는 올바른 IP 주소를 입력하세요.", nameof(connectAddress));
        using var timeout = CancellationTokenSource.CreateLinkedTokenSource(token);
        timeout.CancelAfter(TimeSpan.FromSeconds(15));
        try { await tcp.ConnectAsync(endpoint, port, timeout.Token); }
        catch (SocketException ex)
        {
            throw new IOException($"Relay TCP 연결 실패 ({endpoint}:{port}, {ex.SocketErrorCode}). 서버 주소·포트와 방화벽을 확인하세요. 모니터와 무관한 서버 접속 단계 오류입니다.", ex);
        }
        catch (OperationCanceledException ex) when (!token.IsCancellationRequested)
        {
            throw new IOException($"Relay TCP 연결 시간 초과 ({endpoint}:{port}). 해당 포트에 접근 가능한지 확인하세요.", ex);
        }
        DiagnosticLog.Write("connection-stage", $"TCP connected to {endpoint}:{port}; starting TLS for {host}");
        string? certificateError = null;
        stream = new SslStream(tcp.GetStream(), false, (_, certificate, chain, errors) =>
        {
            if (errors == SslPolicyErrors.None) return true;
            var flags = chain?.ChainStatus.Aggregate(X509ChainStatusFlags.NoError, (value, item) => value | item.Status)
                ?? X509ChainStatusFlags.NoError;
            bool timeError = (flags & (X509ChainStatusFlags.NotTimeValid | X509ChainStatusFlags.NotTimeNested)) != 0;
            certificateError = timeError
                ? "Relay 인증서 유효기간 오류입니다. Windows 설정 → 시간 및 언어 → 날짜 및 시간에서 시간을 동기화하세요. 시간이 맞으면 서버 인증서 체인을 갱신하고 Relay를 재시작해야 합니다."
                : "Relay 인증서 검증 실패입니다. 서버 주소와 인증서의 이름·신뢰 체인을 확인하세요.";
            certificateError += $"\n이 PC 현재 시각(UTC): {DateTimeOffset.UtcNow:yyyy-MM-dd HH:mm:ss}";
            if (certificate != null)
            {
                using var cert = new X509Certificate2(certificate);
                certificateError += $"\n서버 인증서 유효기간(UTC): {cert.NotBefore.ToUniversalTime():yyyy-MM-dd HH:mm:ss} ~ {cert.NotAfter.ToUniversalTime():yyyy-MM-dd HH:mm:ss}";
            }
            certificateError += $"\n검증 결과: {errors} / {flags}\n자동 재연결을 중지했습니다. 조치 후 ‘서버 연결’을 누르세요.";
            return false;
        });
        try
        {
            await stream.AuthenticateAsClientAsync(new SslClientAuthenticationOptions { TargetHost = host }, timeout.Token);
        }
        catch (AuthenticationException ex) when (certificateError != null)
        {
            throw new RelayCertificateException(certificateError, ex);
        }
        catch (OperationCanceledException ex) when (!token.IsCancellationRequested)
        {
            throw new IOException("Relay TLS 연결 시간 초과. 서버 TLS 설정과 네트워크 상태를 확인하세요.", ex);
        }
        DiagnosticLog.Write("connection-stage", "TLS verified; starting authentication");
        await Send(hello, timeout.Token);
        var answer = await Read(automaticReconnect || deviceAuthentication ? timeout.Token : token);
        if (deviceAuthentication)
        {
            if (answer.TryGetProperty("message", out var registrationError) && registrationError.GetString() == "Target ID already online")
                throw new IOException("기존 TARGET 연결 정리 대기 중 · 재접속을 시도합니다.");
            if (answer.GetProperty("type").GetString() != "ok")
                throw new LoginException("TARGET 서비스 기기 인증 실패. Relay의 기기 키 등록과 서버 버전을 확인하세요.");
            DiagnosticLog.Write("connection-stage", "Device authentication completed");
            return;
        }
        if (automaticReconnect)
        {
            if (answer.GetProperty("type").GetString() != "ok" ||
                !answer.TryGetProperty("resume_token", out var resumed) || resumed.ValueKind != JsonValueKind.String)
                throw new LoginException("자동 재접속 인증 실패 · Relay 업데이트 또는 새 이메일 인증이 필요합니다. 서버 연결을 다시 누르세요.");
            ResumeToken = resumed.GetString();
            return;
        }
        if (answer.GetProperty("type").GetString() != "email_required")
            throw new LoginException(answer.TryGetProperty("message", out var error) ? error.GetString() ?? "인증 실패" : "이메일 인증을 지원하는 서버로 업데이트하세요.");
        using var verification = CancellationTokenSource.CreateLinkedTokenSource(token);
        verification.CancelAfter(TimeSpan.FromSeconds(295));
        var code = requestCode(verification.Token);
        if (code == null || verification.IsCancellationRequested)
            throw new LoginException("이메일 인증이 취소되었거나 만료되었습니다. 서버 연결을 다시 눌러주세요.");
        await Send(new { type = "verify_email", code }, verification.Token);
        answer = await Read(verification.Token);
        if (answer.GetProperty("type").GetString() != "ok")
            throw new LoginException(answer.GetProperty("message").GetString() ?? "이메일 인증 실패");
        ResumeToken = answer.TryGetProperty("resume_token", out var resume) ? resume.GetString() : null;
        DiagnosticLog.Write("connection-stage", "Authentication completed");
    }
    public async Task Send(object message, CancellationToken token)
    {
        byte[] raw = JsonSerializer.SerializeToUtf8Bytes(message);
        if (raw.Length > 8 * 1024 * 1024) throw new IOException("Frame too large");
        using var timeout = CancellationTokenSource.CreateLinkedTokenSource(token);
        timeout.CancelAfter(TimeSpan.FromSeconds(10));
        await gate.WaitAsync(timeout.Token);
        try
        {
            byte[] header = new byte[4];
            BinaryPrimitives.WriteInt32BigEndian(header, raw.Length);
            await stream.WriteAsync(header, timeout.Token);
            await stream.WriteAsync(raw, timeout.Token);
        }
        catch { Dispose(); throw; } // A partial packet must never be followed by a new packet.
        finally { gate.Release(); }
    }
    public async Task<JsonElement> Read(CancellationToken token)
    {
        using var timeout = CancellationTokenSource.CreateLinkedTokenSource(token);
        timeout.CancelAfter(TimeSpan.FromSeconds(35));
        byte[] header = new byte[4];
        try { await stream.ReadExactlyAsync(header, timeout.Token); }
        catch (EndOfStreamException ex)
        {
            throw new IOException("Relay 서버가 연결을 종료했습니다. 서버 로그와 HOST/TARGET 버전을 확인하세요.", ex);
        }
        int length = BinaryPrimitives.ReadInt32BigEndian(header);
        if (length <= 0 || length > 8 * 1024 * 1024) throw new IOException("Invalid message length");
        byte[] raw = new byte[length];
        await stream.ReadExactlyAsync(raw, timeout.Token);
        using var doc = JsonDocument.Parse(raw);
        return doc.RootElement.Clone();
    }
    public void Dispose() { tcp.Dispose(); stream?.Dispose(); }
}
