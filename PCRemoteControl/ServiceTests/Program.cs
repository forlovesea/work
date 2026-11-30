using System.Buffers.Binary;
using System.Text.Json;
using PCRemoteControl;

static class Program
{
    public const string ServiceName = "PCRemoteControlTest";
    public static string DataDirectory => Path.Combine(Path.GetTempPath(), "PCRemoteControlTests-unused");
    [STAThread]
    static void Main()
    {
        try { Run().GetAwaiter().GetResult(); }
        catch (Exception ex) { Console.Error.WriteLine(ex); Environment.ExitCode = 1; }
    }
    static async Task Run()
    {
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
            Check(form.Text.Contains("0.3.1"), "single EXE manager form initializes");
            form.Close();
        }
        string literalName = "Office 'quoted'; $(not-a-command)";
        var command = ServiceManagement.Command(@"C:\Program Files\Setup\install-service.ps1", "Install", "relay.example.com", 61000, literalName);
        Check(command.ArgumentList.Last() == literalName && command.ArgumentList.Contains("-File") && !command.ArgumentList.Contains("-Command"),
            "installer passes user input as literal arguments, not script text");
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

// TargetService is compiled for type checking, never run by this unprivileged test.
namespace PCRemoteControl
{
    sealed record ServiceConfig(string Server, int Port, string Id, string Name, string ProtectedKey)
    {
        public static ServiceConfig Load() => throw new NotSupportedException();
    }
}
