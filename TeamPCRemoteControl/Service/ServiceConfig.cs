using System.Text.Json;

namespace TeamPCRemoteControl;

sealed record ServiceConfig(string Server, int Port, string Id, string Name, string ProtectedKey)
{
    public string Email { get; init; } = "";
    public string ConnectAddress { get; init; } = "";
    internal static string NormalizeConnectAddress(string? address)
    {
        string value = address?.Trim() ?? "";
        if (value.Length != 0 && !System.Net.IPAddress.TryParse(value, out _))
            throw new ArgumentException("접속 IP에는 올바른 IP 주소를 입력하세요 (예: 10.0.0.3).");
        return value;
    }
    public int ReconnectAttempts { get; init; } = SessionReconnect.DefaultAttempts;
    public string SharedDirectory { get; init; } = Path.Combine(Program.DataDirectory, "Files");
    public static ServiceConfig Load()
    {
        var value = JsonSerializer.Deserialize<ServiceConfig>(File.ReadAllText(Path.Combine(Program.DataDirectory, "config.json")))
            ?? throw new IOException("Service configuration missing.");
        if (string.IsNullOrWhiteSpace(value.Server) || value.Server.Length > 255 || value.Port is < 1 or > 65535 ||
            value.ReconnectAttempts is < 0 or > SessionReconnect.MaxAttempts || value.Id.Length is < 1 or > 80 || value.Name.Length is < 1 or > 80)
            throw new IOException("Invalid service configuration.");
        try
        {
            string sharedDirectory = SharedFolderPath.Normalize(value.SharedDirectory);
            SharedFolderPath.EnsureDoesNotContain(sharedDirectory, Program.DataDirectory,
                "The service configuration directory cannot be shared.");
            return value with { SharedDirectory = sharedDirectory, ConnectAddress = NormalizeConnectAddress(value.ConnectAddress) };
        }
        catch (IOException ex) { throw new IOException("Invalid service shared folder.", ex); }
    }
}
