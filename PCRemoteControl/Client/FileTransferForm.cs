using System.Diagnostics;

namespace PCRemoteControl;

sealed class FileTransferForm : Form
{
    readonly FileTransferClient client;
    readonly ListView entries = new() { Dock = DockStyle.Fill, View = View.Details, FullRowSelect = true, MultiSelect = true, HideSelection = false };
    readonly Label path = new() { Dock = DockStyle.Top, Height = 36, Padding = new Padding(8), AutoEllipsis = true };
    readonly Label status = new() { Dock = DockStyle.Bottom, Height = 42, Padding = new Padding(8), AutoEllipsis = true, Text = "TARGET 공유 폴더를 불러오는 중…" };
    readonly ProgressBar progress = new() { Dock = DockStyle.Bottom, Height = 20, Maximum = 1000 };
    readonly TextBox log = new() { Dock = DockStyle.Bottom, Height = 100, Multiline = true, ReadOnly = true, ScrollBars = ScrollBars.Vertical };
    readonly AppButton upload = new() { Text = "업로드 · HOST → TARGET", AutoSize = true, Variant = AppButtonVariant.Primary };
    readonly AppButton download = new() { Text = "다운로드 · TARGET → HOST", AutoSize = true, Variant = AppButtonVariant.Primary };
    readonly AppButton cancel = new() { Text = "전송 취소", AutoSize = true, Enabled = false, Variant = AppButtonVariant.Danger };
    readonly AppButton refresh = new() { Text = "새로고침", AutoSize = true };
    readonly AppButton up = new() { Text = "상위 폴더", AutoSize = true };
    readonly AppButton next = new() { Text = "다음 목록", AutoSize = true, Enabled = false };
    string currentPath = "";
    int offset, nextOffset = -1;
    bool busy, connected = true;
    CancellationTokenSource? operation;
    readonly Stopwatch elapsed = new();
    string progressName = "";

    public FileTransferForm(FileTransferClient client)
    {
        this.client = client;
        Text = "파일 전송 · HOST ↔ TARGET";
        Size = new Size(900, 650); MinimumSize = new Size(760, 520); StartPosition = FormStartPosition.CenterParent;
        entries.Columns.Add("TARGET 파일 / 폴더", 400); entries.Columns.Add("크기", 120); entries.Columns.Add("수정 시각", 210);
        var actions = new FlowLayoutPanel { Dock = DockStyle.Top, AutoSize = true, Padding = new Padding(8) };
        actions.Controls.AddRange(new Control[] { upload, download, cancel, up, refresh, next });
        var help = new Label { Dock = DockStyle.Bottom, Height = 60, Padding = new Padding(8),
            Text = "업로드: HOST 파일을 선택하면 현재 TARGET 폴더에 저장됩니다. 다운로드: TARGET 파일을 선택하고 HOST 저장 위치를 지정하세요.\nTARGET 전용 공유 폴더만 표시하며 폴더는 더블클릭으로 엽니다. 업로드 이름이 겹치면 번호를 붙입니다." };
        Controls.Add(entries); Controls.Add(path); Controls.Add(actions); Controls.Add(log); Controls.Add(help); Controls.Add(progress); Controls.Add(status);
        DarkTheme.Apply(this);
        entries.BackColor = DarkTheme.Editor; entries.ForeColor = DarkTheme.Ink;
        Shown += async (_, _) => await Run(async token => await LoadPage(token));
        upload.Click += async (_, _) =>
        {
            using var picker = new OpenFileDialog { Title = "TARGET에 업로드할 HOST 파일 선택", Multiselect = true, CheckFileExists = true };
            if (picker.ShowDialog(this) != DialogResult.OK) return;
            await Run(async token =>
            {
                foreach (string file in picker.FileNames)
                {
                    token.ThrowIfCancellationRequested(); elapsed.Restart(); progressName = Path.GetFileName(file);
                    string saved = await client.UploadAsync(file, currentPath, Reporter(), token);
                    Append("업로드 완료: " + Path.GetFileName(file) + " → " + RemotePath(saved));
                }
                await LoadPage(token); status.Text = "업로드 완료 · SHA-256 검증 성공"; progress.Value = 1000;
            });
        };
        download.Click += async (_, _) =>
        {
            var selected = entries.SelectedItems.Cast<ListViewItem>().Select(item => (RemoteFileEntry)item.Tag!).ToArray();
            if (selected.Length == 0 || selected.Any(item => item.Directory)) { status.Text = "다운로드할 파일만 선택하세요. 폴더는 더블클릭으로 여세요."; return; }
            var jobs = new List<(RemoteFileEntry Entry, string Destination, bool Overwrite)>();
            try
            {
                foreach (var entry in selected) TransferFolder.ValidateName(entry.Name);
                if (selected.Length == 1)
                {
                    using var picker = new SaveFileDialog { Title = "HOST에 다운로드할 위치 선택", FileName = selected[0].Name, OverwritePrompt = true, CheckPathExists = true };
                    if (picker.ShowDialog(this) != DialogResult.OK) return;
                    jobs.Add((selected[0], picker.FileName, File.Exists(picker.FileName)));
                }
                else
                {
                    using var picker = new FolderBrowserDialog { Description = "HOST에 다운로드할 폴더 선택", UseDescriptionForTitle = true };
                    if (picker.ShowDialog(this) != DialogResult.OK) return;
                    var reserved = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
                    foreach (var entry in selected)
                    {
                        string destination = AvailableName(picker.SelectedPath, entry.Name, reserved);
                        reserved.Add(destination); jobs.Add((entry, destination, false));
                    }
                }
            }
            catch (Exception ex) { status.Text = ex.Message; return; }
            await Run(async token =>
            {
                foreach (var job in jobs)
                {
                    token.ThrowIfCancellationRequested(); elapsed.Restart(); progressName = job.Entry.Name;
                    await client.DownloadAsync(RemotePath(job.Entry.Name), job.Destination, job.Overwrite, Reporter(), token);
                    Append("다운로드 완료: " + job.Destination);
                }
                status.Text = "다운로드 완료 · SHA-256 검증 성공"; progress.Value = 1000;
            });
        };
        cancel.Click += (_, _) => { operation?.Cancel(); cancel.Enabled = false; status.Text = "취소 및 임시 파일 정리 중…"; };
        refresh.Click += async (_, _) => { offset = 0; await Run(async token => await LoadPage(token)); };
        next.Click += async (_, _) => { offset = nextOffset; await Run(async token => await LoadPage(token)); };
        up.Click += async (_, _) =>
        {
            int slash = currentPath.LastIndexOf('/'); currentPath = slash < 0 ? "" : currentPath[..slash]; offset = 0;
            await Run(async token => await LoadPage(token));
        };
        entries.DoubleClick += async (_, _) =>
        {
            if (busy || !connected || entries.SelectedItems.Count != 1 || entries.SelectedItems[0].Tag is not RemoteFileEntry { Directory: true } directory) return;
            currentPath = RemotePath(directory.Name); offset = 0; await Run(async token => await LoadPage(token));
        };
        FormClosing += (_, _) => operation?.Cancel();
    }
    static string AvailableName(string directory, string name, ISet<string> reserved)
    {
        string path = Path.Combine(directory, name);
        for (int index = 1; File.Exists(path) || Directory.Exists(path) || reserved.Contains(path); index++)
        {
            if (index > 10000) throw new IOException("같은 이름의 파일이 너무 많습니다.");
            path = Path.Combine(directory, $"{Path.GetFileNameWithoutExtension(name)} ({index}){Path.GetExtension(name)}");
        }
        return path;
    }
    string RemotePath(string name) => currentPath.Length == 0 ? name : currentPath + "/" + name;
    IProgress<FileProgress> Reporter() => new Progress<FileProgress>(value =>
    {
        if (IsDisposed || !connected) return;
        if (progressName != value.Name) { elapsed.Restart(); progressName = value.Name; }
        progress.Value = value.Total == 0 ? 1000 : (int)Math.Clamp(value.Bytes * 1000.0 / value.Total, 0, 1000);
        double speed = value.Bytes / Math.Max(0.1, elapsed.Elapsed.TotalSeconds) / 1048576;
        status.Text = $"{value.State}: {value.Name} · {SizeText(value.Bytes)} / {SizeText(value.Total)} · {speed:F1} MB/s";
    });
    static string SizeText(long value) => value >= 1073741824 ? $"{value / 1073741824.0:F2} GB" : value >= 1048576 ? $"{value / 1048576.0:F1} MB" : value >= 1024 ? $"{value / 1024.0:F1} KB" : $"{value} B";
    async Task LoadPage(CancellationToken token)
    {
        var page = await client.ListAsync(currentPath, offset, token);
        if (IsDisposed || !connected) return;
        nextOffset = page.NextOffset; path.Text = "TARGET 공유 폴더 / " + currentPath;
        entries.BeginUpdate(); entries.Items.Clear();
        foreach (var entry in page.Entries)
        {
            var item = new ListViewItem(entry.Directory ? "[폴더] " + entry.Name : entry.Name) { Tag = entry };
            if (entry.Directory) item.ForeColor = Color.FromArgb(255, 210, 112);
            item.SubItems.Add(entry.Directory ? "—" : SizeText(entry.Size)); item.SubItems.Add(entry.ModifiedUtc.ToLocalTime().ToString("yyyy-MM-dd HH:mm"));
            entries.Items.Add(item);
        }
        entries.EndUpdate(); status.Text = $"목록 {offset + 1}~{offset + page.Entries.Length} · 업로드 또는 다운로드할 파일을 선택하세요.";
    }
    async Task Run(Func<CancellationToken, Task> action)
    {
        if (busy || !connected || client.IsBusy) return;
        busy = true; operation = new(); SetControls(); progress.Value = 0;
        try { await action(operation.Token); }
        catch (OperationCanceledException) { if (!IsDisposed) status.Text = connected ? "전송 취소됨 · 미완료 파일 정리" : "연결 종료 · 완료 목록을 확인한 뒤 다시 전송하세요."; }
        catch (Exception ex) { if (!IsDisposed) { status.Text = "파일 전송 실패: " + ex.Message; Append(status.Text); } }
        finally { operation.Dispose(); operation = null; busy = false; if (!IsDisposed) SetControls(); }
    }
    void SetControls()
    {
        upload.Enabled = download.Enabled = refresh.Enabled = entries.Enabled = connected && !busy;
        up.Enabled = connected && !busy && currentPath.Length > 0;
        next.Enabled = connected && !busy && nextOffset >= 0; cancel.Enabled = connected && busy;
    }
    void Append(string message)
    {
        if (IsDisposed) return;
        if (log.TextLength > 24000) log.Text = log.Text[^12000..];
        log.AppendText(message + Environment.NewLine);
    }
    public void SessionClosed()
    {
        connected = false; operation?.Cancel();
        if (!IsDisposed) { status.Text = "연결 종료 · 완료 목록을 확인한 뒤 다시 연결해 전송하세요."; SetControls(); }
    }
}
