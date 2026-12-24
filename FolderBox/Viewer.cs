using System.IO.Compression;

partial class Box
{
 static void ViewSession(Stream data,string original){
    using var archive=new ZipArchive(data,ZipArchiveMode.Read,true);
    using var f=new Form();Style(f,"FolderBox   /   1회 열람",900,600);
    using var external=new ExternalFiles();
    f.FormClosing+=(o,e)=>{
        string remaining=external.Cleanup();
        if(remaining==null)return;
        e.Cancel=true;
        MessageBox.Show(f,"임시 파일을 정리할 수 없습니다. 외부 앱에서 파일을 닫은 후 다시 종료하세요.\n"+remaining,"열람 종료",MessageBoxButtons.OK,MessageBoxIcon.Warning);
    };
    string prefix="";
    var address=T(f,122,26,750);address.ReadOnly=true;
    var list=Put(f,new ListView{View=View.Details,FullRowSelect=true,MultiSelect=false,HideSelection=false,BackColor=panel,ForeColor=Color.White,BorderStyle=BorderStyle.None},25,84,847,427);
    list.Columns.Add("이름",456);list.Columns.Add("유형",110);list.Columns.Add("크기",110);list.Columns.Add("수정 날짜",166);
    var note=L(f,"",25,523,630,60,10,true);
    void ShowFolder(string folder){
        prefix=folder;
        address.Text=Path.Combine(original,prefix.Replace('/','\\'));
        list.BeginUpdate();list.Items.Clear();
        var seen=new SortedSet<string>(StringComparer.OrdinalIgnoreCase);
        var files=new List<ZipArchiveEntry>();
        foreach(var e in archive.Entries){
            if(!e.FullName.StartsWith(prefix,StringComparison.Ordinal))continue;
            var name=e.FullName[prefix.Length..];if(name.Length==0)continue;
            int slash=name.IndexOf('/');
            if(slash>0)seen.Add(name[..slash]);else if(slash<0)files.Add(e);
        }
        foreach(var dir in seen)list.Items.Add(new ListViewItem(new[]{"▸  "+dir,"폴더","",""}){Tag=prefix+dir+"/",ForeColor=mint});
        foreach(var e in files.OrderBy(x=>x.Name))list.Items.Add(new ListViewItem(new[]{e.Name,Path.GetExtension(e.Name),e.Length.ToString("N0")+" B",e.LastWriteTime.ToString("yyyy-MM-dd HH:mm")}){Tag=e});
        list.EndUpdate();
        note.Text=$"폴더 {seen.Count}개   ·   파일 {files.Count}개   |   더블 클릭하면 기본 앱에서 열립니다.\n선택한 파일만 임시로 저장됩니다. 외부 앱에서 파일을 닫고 열람을 종료하세요.";
    }
    void Up(){if(prefix.Length>0)ShowFolder(prefix[..(prefix.TrimEnd('/').LastIndexOf('/')+1)]);}
    B(f,"↑  상위",25,20,86,Up);
    B(f,"열람 종료",690,532,182,f.Close,true);
    list.KeyDown+=(o,e)=>{if(e.KeyCode==Keys.Back)Up();};
    void OpenSelected(bool choose){
        if(list.SelectedItems.Count==0)return;
        try{
            var item=list.SelectedItems[0].Tag;
            if(item is string child){ShowFolder(child);return;}
            var entry=(ZipArchiveEntry)item;
            external.Launch(entry,f.Handle,choose);
        }catch(Exception ex){Error(ex);}
    }
    list.ItemActivate+=(o,e)=>OpenSelected(false);
    using var menu=new ContextMenuStrip();
    menu.Items.Add("열기",null,(o,e)=>OpenSelected(false));
    var chooseApp=menu.Items.Add("연결 프로그램 선택…",null,(o,e)=>OpenSelected(true));
    menu.Opening+=(o,e)=>{
        e.Cancel=list.SelectedItems.Count==0;
        chooseApp.Enabled=!e.Cancel&&list.SelectedItems[0].Tag is ZipArchiveEntry;
    };
    list.ContextMenuStrip=menu;
    ShowFolder("");f.ShowDialog();
 }
}