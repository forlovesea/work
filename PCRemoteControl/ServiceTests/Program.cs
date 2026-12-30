using System.Buffers.Binary;
using System.Text.Json;
using PCRemoteControl;

static class Program
{
    public const string ServiceName = "PCRemoteControlTest";
    public static string DataDirectory { get; } = Path.Combine(Path.GetTempPath(), "PCRemoteControlTests-" + Guid.NewGuid().ToString("N"));
    [STAThread]
    static void Main(string[] args)
    {
        try { Run(args.Contains("--no-ui")).GetAwaiter().GetResult(); }
        catch (Exception ex) { Console.Error.WriteLine(ex); Environment.ExitCode = 1; }
    }
    static async Task Run(bool noUi)
    {
        string pairId = Guid.NewGuid().ToString("N");
        Check(ClipboardSync.Negotiate(JsonSerializer.SerializeToElement(new { file_session = pairId })) == null,
            "legacy relay disables clipboard sharing");
        Check(ClipboardSync.Negotiate(JsonSerializer.SerializeToElement(new { file_session = pairId, clipboard = ClipboardSync.Version })) == pairId,
            "clipboard uses the negotiated pair identity");
        using (var screenshot = new Bitmap(100, 80))
        using (var png = new MemoryStream())
        {
            screenshot.Save(png, System.Drawing.Imaging.ImageFormat.Png);
            byte[] bytes = png.ToArray();
            Check(ClipboardSync.ValidHeader(bytes), "clipboard accepts PNG screenshot dimensions");
            BinaryPrimitives.WriteUInt32BigEndian(bytes.AsSpan(16), uint.MaxValue);
            Check(!ClipboardSync.ValidHeader(bytes), "oversized clipboard image rejected before decoding");
            Check(!ClipboardSync.ValidHeader(bytes.AsSpan(0, 12)), "truncated clipboard header rejected");
        }
        using (var monitor = new ServiceWatchdog())
        {
            monitor.Pulse(1000);
            Check(!monitor.ShouldRecover(90999, false), "normal wait is tolerated");
            Check(!monitor.ShouldRecover(91000, false), "first stale sample allows resume after sleep");
            monitor.Pulse(92000);
            Check(!monitor.ShouldRecover(96000, false), "progress cancels pending recovery");
            Check(!monitor.ShouldRecover(182000, false) && monitor.ShouldRecover(187000, false), "confirmed stalled loop triggers recovery");
            Check(!monitor.ShouldRecover(192000, true), "administrator stop suppresses recovery");
            monitor.Suspend();
            Check(!monitor.ShouldRecover(300000, false) && !monitor.ShouldRecover(400000, false), "credential and certificate waits are intentional");
        }
        if (!noUi)
        using (var form = new ServiceManagerForm())
        {
            form.StartPosition = FormStartPosition.Manual;
            form.Location = new Point(-30000, -30000);
            form.ShowInTaskbar = false;
            form.Show();
            Application.DoEvents();
            using var preview = new Bitmap(form.Width, form.Height);
            form.DrawToBitmap(preview, new Rectangle(Point.Empty, form.Size));
            Directory.CreateDirectory("ServiceTests/obj");
            preview.Save("ServiceTests/obj/manager-preview.png");
            Check(form.Text.Contains("0.4.5"), "single EXE manager form initializes");
            form.Close();
        }
        var recovery = new SessionReconnect();
        recovery.Begin(3, 1000);
        Check(!recovery.TryAttempt(5999), "retry waits five seconds before first attempt");
        Check(recovery.TryAttempt(6000) && recovery.Used == 1, "retry one is admitted");
        recovery.Begin(3, 10000);
        Check(recovery.Used == 1 && !recovery.TryAttempt(10000), "repeated failures do not reset retry budget");
        Check(recovery.TryAttempt(26000) && recovery.TryAttempt(46000), "exactly three retries admitted");
        Check(!recovery.Exhausted(65999) && recovery.Exhausted(66000) && !recovery.TryAttempt(66000), "final attempt gets response window then exhausts");
        recovery.Reset(); recovery.Begin(0, 1);
        Check(recovery.Exhausted(1) && !recovery.TryAttempt(100000), "zero retries means immediate finalization");
        recovery.Reset(); recovery.Begin(3, 0);
        Check(recovery.Exhausted(65000), "TARGET peer recovery wait is bounded even without local attempts");
        Check(CaptureShortcut.KeysFor("screen").SequenceEqual(new[] { 0x2C }), "PrtSc shortcut");
        Check(CaptureShortcut.KeysFor("window").SequenceEqual(new[] { 0x12, 0x2C }), "Alt+PrtSc shortcut");
        Check(CaptureShortcut.KeysFor("save").SequenceEqual(new[] { 0x5B, 0x2C }), "Win+PrtSc shortcut");
        Check(CaptureShortcut.KeysFor("region").SequenceEqual(new[] { 0x5B, 0x10, 0x53 }), "Win+Shift+S shortcut");
        var events = new List<(int, bool)>();
        try { CaptureShortcut.Send("window", (key, down) => { events.Add((key, down)); if (key == 0x2C && down) throw new IOException("injected failure"); }); }
        catch (IOException) { }
        Check(events.SequenceEqual(new[] { (0x12, true), (0x2C, true), (0x2C, false), (0x12, false) }), "failed shortcut releases modifiers in reverse order");
        bool invalidShortcut = false;
        try { CaptureShortcut.Send("arbitrary", (_, _) => throw new Exception("must not inject")); } catch (ArgumentException) { invalidShortcut = true; }
        Check(invalidShortcut, "unknown shortcut rejected before injecting input");
        var oldConfig = JsonSerializer.Deserialize<ServiceConfig>("""{"Server":"relay","Port":61000,"Id":"id","Name":"target","ProtectedKey":"test","HideTargetScreen":true}""")!;
        Check(oldConfig.ReconnectAttempts == 3, "existing service settings default to three retries");
        Check(oldConfig.ConnectAddress == "", "legacy service settings keep using the Relay address");
        var routedConfig = oldConfig with { Server = "61.105.141.21", ConnectAddress = "10.0.0.3" };
        var roundTrip = JsonSerializer.Deserialize<ServiceConfig>(JsonSerializer.Serialize(routedConfig))!;
        Check(roundTrip.Server == "61.105.141.21" && roundTrip.ConnectAddress == "10.0.0.3" &&
            roundTrip.Id == oldConfig.Id && roundTrip.ProtectedKey == oldConfig.ProtectedKey,
            "route settings preserve certificate identity and existing device credentials");
        Directory.CreateDirectory(DataDirectory);
        string configPath = Path.Combine(DataDirectory, "config.json");
        try
        {
            File.WriteAllText(configPath, JsonSerializer.Serialize(routedConfig with { ConnectAddress = " 10.0.0.3 " }));
            var loaded = ServiceConfig.Load();
            Check(loaded.Server == "61.105.141.21" && loaded.ConnectAddress == "10.0.0.3",
                "service loads and normalizes saved LAN routing on startup");
            File.WriteAllText(configPath, JsonSerializer.Serialize(routedConfig with { ConnectAddress = "" }));
            Check(ServiceConfig.Load().ConnectAddress == "", "saved cleared route restores direct Relay connection");
        }
        finally { File.Delete(configPath); Directory.Delete(DataDirectory); }
        Check(ServiceConfig.NormalizeConnectAddress(" 10.0.0.3 ") == "10.0.0.3" &&
            ServiceConfig.NormalizeConnectAddress(" ") == "" && ServiceConfig.NormalizeConnectAddress(null) == "",
            "connection address trims whitespace and allows clearing the override");
        Check(ServiceConfig.NormalizeConnectAddress("::1") == "::1", "IPv6 connection address is accepted");
        foreach (string invalid in new[] { "10.0.0.3:61000", "https://10.0.0.3", "relay.example.com", "10.0.0.999" })
        {
            bool rejected = false;
            try { ServiceManagement.Command("test.ps1", "Install", "relay", 61000, "target", connectAddress: invalid); }
            catch (ArgumentException) { rejected = true; }
            Check(rejected, "invalid connection address is rejected: " + invalid);
        }
        var routeCommand = ServiceManagement.Command("test.ps1", "Install", "61.105.141.21", 61000, "target", connectAddress: " 10.0.0.3 ");
        Check(routeCommand.ArgumentList[routeCommand.ArgumentList.IndexOf("-ConnectAddress") + 1] == "10.0.0.3" &&
            routeCommand.ArgumentList[routeCommand.ArgumentList.IndexOf("-Server") + 1] == "61.105.141.21",
            "installer receives separate TCP endpoint and TLS identity");
        var clearRouteCommand = ServiceManagement.Command("test.ps1", "Install", "relay", 61000, "target");
        Check(clearRouteCommand.ArgumentList[clearRouteCommand.ArgumentList.IndexOf("-ConnectAddress") + 1] == "",
            "installer receives explicit empty override when clearing LAN routing");
        Check(oldConfig.SharedDirectory == Path.Combine(Program.DataDirectory, "Files"),
            "existing service settings keep the default shared folder");
        using (var serializedConfig = JsonDocument.Parse(JsonSerializer.Serialize(oldConfig)))
            Check(!serializedConfig.RootElement.TryGetProperty("HideTargetScreen", out _),
                "legacy screen-hide setting is ignored and removed on save");
        var configuredFolder = JsonSerializer.Deserialize<ServiceConfig>("""{"Server":"relay","Port":61000,"Id":"id","Name":"target","ProtectedKey":"test","SharedDirectory":"D:\\Remote Files"}""")!;
        Check(configuredFolder.SharedDirectory == @"D:\Remote Files", "custom service shared folder loads from configuration");
        bool serviceDataBlocked = false;
        try { SharedFolderPath.EnsureDoesNotContain(Program.DataDirectory, Program.DataDirectory, ""); } catch (IOException) { serviceDataBlocked = true; }
        Check(serviceDataBlocked, "service configuration directory cannot be exposed as a share");
        var installCommand = ServiceManagement.Command("test.ps1", "Install", "server", 61000, "target");
        Check(!installCommand.ArgumentList.Contains("-HideTargetScreen"),
            "installer no longer exposes screen-hide option");
        string literalName = "Office 'quoted'; $(not-a-command)";
        string sharedDirectory = @"D:\Remote Files";
        var command = ServiceManagement.Command(@"C:\Program Files\Setup\install-service.ps1", "Install", "relay.example.com", 61000, literalName, 3, sharedDirectory);
        Check(command.ArgumentList.Contains(literalName) && command.ArgumentList.Contains("-File") && !command.ArgumentList.Contains("-Command"),
            "installer passes user input as literal arguments, not script text");
        Check(command.ArgumentList.Contains("-SharedDirectory") && command.ArgumentList.Contains(sharedDirectory),
            "installer passes the chosen shared folder as a literal argument");
        Check(command.CreateNoWindow && !command.UseShellExecute, "installer runs without a PowerShell window");
        bool badAction = false;
        try { ServiceManagement.Command("file.ps1", "arbitrary", "server", 61000, "name"); } catch (ArgumentException) { badAction = true; }
        Check(badAction, "unsupported installer action rejected");
        using var message = JsonDocument.Parse("""{"action":"mouse","monitor":"display2","desktop_epoch":"new"}""");
        Check(InputPolicy.Allows(message.RootElement, "display2", "new"), "current monitor and desktop accept input");
        Check(!InputPolicy.Allows(message.RootElement, "display1", "new"), "old monitor input rejected");
        Check(!InputPolicy.Allows(message.RootElement, "display2", "old"), "old desktop input rejected");
        using var legacy = JsonDocument.Parse("""{"action":"key","monitor":"display2"}""");
        Check(!InputPolicy.Allows(legacy.RootElement, "display2", "new"), "missing desktop identity rejected");
        using var memory = new MemoryStream();
        await Wire.Write(memory, new { action = "capture" }, CancellationToken.None);
        memory.Position = 0;
        Check((await Wire.Read(memory, CancellationToken.None)).GetProperty("action").GetString() == "capture", "IPC round trip");
        foreach (int invalid in new[] { 0, -1, Wire.Limit + 1 })
        {
            byte[] header = new byte[4]; BinaryPrimitives.WriteInt32BigEndian(header, invalid);
            using var stream = new MemoryStream(header);
            bool rejected = false;
            try { await Wire.Read(stream, CancellationToken.None); } catch (IOException) { rejected = true; }
            Check(rejected, "invalid IPC length rejected: " + invalid);
        }
        using var partial = new MemoryStream(new byte[] { 0, 0, 0, 2, 123 });
        bool truncated = false;
        try { await Wire.Read(partial, CancellationToken.None); } catch (EndOfStreamException) { truncated = true; }
        Check(truncated, "truncated IPC rejected");
    }
    static void Check(bool result, string name) { if (!result) throw new Exception(name); Console.WriteLine("PASS " + name); }
}
