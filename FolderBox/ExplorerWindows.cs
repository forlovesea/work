using System.Runtime.InteropServices;

static class ExplorerWindows
{
    internal static bool Matches(string location, string[] targets, bool recursive)
    {
        if (!Path.IsPathFullyQualified(location)) return false;
        string current = Path.TrimEndingDirectorySeparator(Path.GetFullPath(location));
        foreach (var target in targets)
        {
            string root = Path.TrimEndingDirectorySeparator(Path.GetFullPath(target));
            if (Directory.GetParent(root) == null) throw new IOException("드라이브 전체는 잠글 수 없습니다.");
            if (current.Equals(root, StringComparison.OrdinalIgnoreCase) ||
                (recursive && current.StartsWith(root + Path.DirectorySeparatorChar, StringComparison.OrdinalIgnoreCase)))
                return true;
        }
        return false;
    }

    static void Release(object obj)
    {
        if (obj != null && Marshal.IsComObject(obj)) Marshal.ReleaseComObject(obj);
    }

    // Shell automation must run in the UI thread's STA.
    static bool Scan(string[] targets, bool recursive, bool close)
    {
        dynamic shell = null, windows = null;
        bool found = false;
        try
        {
            shell = Activator.CreateInstance(Type.GetTypeFromProgID("Shell.Application", true));
            windows = shell.Windows();
            for (int i = (int)windows.Count - 1; i >= 0; i--)
            {
                dynamic browser = null, doc = null, folder = null, item = null;
                try
                {
                    browser = windows.Item(i);
                    if (browser == null) continue;
                    if (!string.Equals(Path.GetFileName((string)browser.FullName), "explorer.exe", StringComparison.OrdinalIgnoreCase)) continue;
                    doc = browser.Document;
                    if (doc == null) continue;
                    folder = doc.Folder;
                    item = folder.Self;
                    string location = item.Path;
                    if (string.IsNullOrEmpty(location) || !Matches(location, targets, recursive)) continue;
                    found = true;
                    if (close) browser.Quit();
                }
                catch (COMException ex) when (ex.HResult == unchecked((int)0x80010108) || ex.HResult == unchecked((int)0x800706BA))
                {
                    // Window was disconnected while the collection was being enumerated.
                    found = true;
                }
                finally
                {
                    Release(item); Release(folder); Release(doc); Release(browser);
                }
            }
            return found;
        }
        finally { Release(windows); Release(shell); }
    }

    internal static async Task CloseTargets(string[] targets, bool recursive)
    {
        try
        {
            for (int i = 0; i < 10; i++)
            {
                if (!Scan(targets, recursive, i < 3)) return;
                await Task.Delay(200);
            }
        }
        catch (Exception ex)
        {
            throw new IOException("탐색기 창 확인에 실패해 잠금을 중단했습니다.\n" + ex.Message, ex);
        }
        throw new IOException("대상 탐색기 창이 닫히지 않아 잠금을 중단했습니다. 창을 닫고 다시 시도하세요.");
    }
}
