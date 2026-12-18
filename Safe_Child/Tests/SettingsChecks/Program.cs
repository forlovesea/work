using SafeChild;
using System.Text;
using System.Text.Json;

var root = Path.Combine(Path.GetTempPath(), "SafeChild-SettingsChecks-" + Guid.NewGuid().ToString("N"));
Directory.CreateDirectory(root);
int count = 0;
void Check(bool condition, string name)
{
    if (!condition) throw new Exception(name);
    Console.WriteLine("PASS: " + name); count++;
}
string Folder(string name) { var path = Path.Combine(root, name); Directory.CreateDirectory(path); return path; }
try
{
    var folder = Folder("backup");
    var store = new SettingsStore(folder);
    Check(store.Settings.Domains.Select(x => x.Domain).SequenceEqual(new[] { "youtube.com", "m.youtube.com", "youtu.be", "youtube-nocookie.com" }), "new installation has YouTube defaults");
    Check(store.Settings.Domains.All(x => x.Active && !x.Schedule.Enabled), "defaults block without a schedule");
    store.SetPassword("recovery-test-password");
    var firstBackup = JsonSerializer.Deserialize<AppSettings>(File.ReadAllText(Path.Combine(folder, "settings.json.bak")))!;
    Check(firstBackup.PasswordHash == store.Settings.PasswordHash && firstBackup.PasswordHash.Length > 0, "first password is backed up immediately");
    store.Settings.Domains.Add(new BlockEntry { Domain = "example.com" });
    store.Save();
    var path = Path.Combine(folder, "settings.json");
    var corrupt = new byte[100];
    File.WriteAllBytes(path, corrupt);
    var recovered = new SettingsStore(folder);
    Check(recovered.VerifyAdministratorPassword("recovery-test-password"), "NUL corruption restores password");
    Check(recovered.Settings.Domains.Any(x => x.Domain == "example.com"), "restores protection rule");
    Check(File.ReadAllBytes(Directory.GetFiles(folder, "*.damaged-*").Single()).SequenceEqual(corrupt), "preserves exact damaged bytes");
    Check(recovered.RecoveryNotice is not null, "recovery notification");
    Check(new SettingsStore(folder).RecoveryNotice is null, "repaired file starts normally next time");
    File.Delete(path);
    Check(new SettingsStore(folder).VerifyAdministratorPassword("recovery-test-password"), "missing primary uses backup");

    foreach (var content in new[] { "\0\0", "", "{", "null", "{\"Domains\":null}", "{\"PasswordHash\":\"invalid\",\"PasswordSalt\":\"invalid\"}" })
    {
        var isolated = Folder("bad-" + count);
        var badPath = Path.Combine(isolated, "settings.json");
        File.WriteAllText(badPath, content);
        var requested = false;
        try { _ = new SettingsStore(isolated, _ => { requested = true; return false; }); throw new Exception("Expected cancellation"); }
        catch (SettingsRecoveryCancelledException) { }
        Check(requested && File.ReadAllText(badPath) == content && Directory.GetFiles(isolated).Length == 1, "declining reset preserves files " + count);
        var fresh = new SettingsStore(isolated, _ => true);
        Check(!fresh.HasPassword && fresh.RecoveryNotice is not null, "confirmed reset can start " + count);
    }
    var both = Folder("both-bad");
    File.WriteAllText(Path.Combine(both, "settings.json"), "\0");
    File.WriteAllText(Path.Combine(both, "settings.json.bak"), "broken backup");
    _ = new SettingsStore(both, _ => true);
    Check(Directory.GetFiles(both, "*.damaged-*").Length == 2, "preserves damaged backup too");
    Check(new SettingsStore(both).RecoveryNotice is null, "reset replaces corrupt backup");

    var unicode = Folder("unicode");
    File.WriteAllText(Path.Combine(unicode, "settings.json"), JsonSerializer.Serialize(new AppSettings()), Encoding.Unicode);
    Check(new SettingsStore(unicode).RecoveryNotice is null, "UTF-16 BOM settings accepted");
    var locked = Folder("locked");
    var lockedStore = new SettingsStore(locked);
    var lockedPath = Path.Combine(locked, "settings.json");
    var before = File.ReadAllBytes(lockedPath);
    using (var handle = new FileStream(lockedPath, FileMode.Open, FileAccess.Read, FileShare.None))
    {
        try { _ = new SettingsStore(locked, _ => throw new Exception("Must not reset on IO failure")); throw new Exception("Expected IO failure"); }
        catch (IOException) { }
    }
    Check(File.ReadAllBytes(lockedPath).SequenceEqual(before), "locked file never reset");
    Check(Directory.GetFiles(folder, "*.tmp").Length == 0, "no temporary files after save");
    var legacy = Folder("legacy");
    var existing = new AppSettings();
    existing.Domains.Add(new BlockEntry { Domain = "YouTube.com", Active = false, ChildMessage = "keep", Schedule = new DomainSchedule { Enabled = true } });
    File.WriteAllText(Path.Combine(legacy, "settings.json"), JsonSerializer.Serialize(existing));
    var upgraded = new SettingsStore(legacy);
    Check(upgraded.Settings.Domains.Count == 4, "upgrade adds only missing defaults");
    Check(!upgraded.Settings.Domains[0].Active && upgraded.Settings.Domains[0].Schedule.Enabled && upgraded.Settings.Domains[0].ChildMessage == "keep", "upgrade preserves existing preferences");
    upgraded.Settings.Domains.RemoveAll(x => x.Domain == "youtu.be");
    upgraded.Save();
    Check(new SettingsStore(legacy).Settings.Domains.Count == 3, "deleted default remains deleted after restart");
    upgraded.ResetSettings();
    Check(new SettingsStore(legacy).Settings.Domains.Count == 0, "explicit reset remains empty after restart");
    Console.WriteLine($"{count} settings checks passed.");
}
finally
{
    // Only the uniquely created test directory is removed.
    if (Path.GetDirectoryName(root) == Path.GetTempPath().TrimEnd(Path.DirectorySeparatorChar) &&
        Path.GetFileName(root).StartsWith("SafeChild-SettingsChecks-")) Directory.Delete(root, true);
}
