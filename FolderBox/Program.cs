using System.Diagnostics;
using System.Security.Cryptography;
using System.Drawing.Drawing2D;
using Microsoft.Win32;
partial class Box:Form{
 static Color bg=Color.FromArgb(16,23,35),panel=Color.FromArgb(30,42,60),mint=Color.FromArgb(65,218,191);
 static readonly Lazy<Icon> AppIcon=new(()=>new Icon(typeof(Box).Assembly.GetManifestResourceStream("FolderBox.box.ico")));
 static Font F(float n=10,bool bold=false)=>new("맑은 고딕",n,bold?FontStyle.Bold:FontStyle.Regular);
 static void Style(Form f,string title,int w,int h){
 f.Text=title;f.Font=F();f.BackColor=bg;f.ForeColor=Color.WhiteSmoke;f.ClientSize=new(w,h);
 f.Icon=AppIcon.Value;f.StartPosition=FormStartPosition.CenterScreen;
 f.FormBorderStyle=FormBorderStyle.FixedSingle;f.MaximizeBox=false;f.AutoScroll=true;
 }
 static T Put<T>(Control f,T c,int x,int y,int w,int h=36)where T:Control{
 c.SetBounds(x,y,w,h);f.Controls.Add(c);return c;}
 static Label L(Control f,string t,int x,int y,int w,int h=32,float n=10,bool accent=false)=>Put(f,new Label{Text=t,Font=F(n,accent||n>11),ForeColor=accent?mint:Color.Gainsboro,TextAlign=ContentAlignment.MiddleLeft,AutoEllipsis=true},x,y,w,h);
 static Button B(Control f,string t,int x,int y,int w,Action act,bool primary=false){
 var b=Put(f,new Button{Text=t,BackColor=primary?mint:panel,ForeColor=primary?bg:Color.White,FlatStyle=FlatStyle.Flat,Cursor=Cursors.Hand,Font=F(10,true)},x,y,w,40);
 b.FlatAppearance.BorderSize=0;b.Click+=(o,e)=>{try{act();}catch(Exception ex){Error(ex);}};return b;}
 static void Error(Exception ex)=>MessageBox.Show(ex is CryptographicException?"암호가 틀리거나 파일이 손상되었습니다.":ex.Message,"FolderBox",MessageBoxButtons.OK,MessageBoxIcon.Warning);
 sealed class HintBox:TextBox{
 public string Hint {get;set;}
 protected override void WndProc(ref Message m){
 base.WndProc(ref m);
 if(m.Msg!=0x000F||!IsHandleCreated||TextLength!=0||string.IsNullOrEmpty(Hint)||(Focused&&!ReadOnly))return;
 using var g=CreateGraphics();
 TextRenderer.DrawText(g,Hint,Font,ClientRectangle,Color.FromArgb(166,181,201),
 TextFormatFlags.HorizontalCenter|TextFormatFlags.VerticalCenter|TextFormatFlags.SingleLine|TextFormatFlags.NoPrefix|TextFormatFlags.EndEllipsis);
 }
 protected override void OnTextChanged(EventArgs e){base.OnTextChanged(e);Invalidate();}
 protected override void OnGotFocus(EventArgs e){base.OnGotFocus(e);Invalidate();}
 protected override void OnLostFocus(EventArgs e){base.OnLostFocus(e);Invalidate();}
 }
 static HintBox T(Control f,int x,int y,int w,bool secret=false)=>Put(f,new HintBox{BackColor=panel,ForeColor=Color.White,BorderStyle=BorderStyle.FixedSingle,Font=F(12),UseSystemPasswordChar=secret},x,y,w);
 static CheckBox C(Control f,string t,int x,int y,int w,bool check=false)=>Put(f,new CheckBox{Text=t,Checked=check,FlatStyle=FlatStyle.Standard},x,y,w);
 static string Pick(string title){using var d=new FolderBrowserDialog{Description=title,UseDescriptionForTitle=true};return d.ShowDialog()==DialogResult.OK?d.SelectedPath:null;}
 static bool Yes(string msg)=>MessageBox.Show(msg,"FolderBox",MessageBoxButtons.YesNo,MessageBoxIcon.Warning,MessageBoxDefaultButton.Button2)==DialogResult.Yes;
 static string[] Split(string t)=>t.Split([';',',','\r','\n'],StringSplitOptions.RemoveEmptyEntries|StringSplitOptions.TrimEntries);
 static string[] Exclusions(string text)=>text.Split(['\r','\n'],StringSplitOptions.RemoveEmptyEntries|StringSplitOptions.TrimEntries)
    .Distinct(StringComparer.OrdinalIgnoreCase).ToArray();
 static HintBox ExclusionBox(){
    var box=new HintBox{Multiline=true,AcceptsReturn=true,WordWrap=false,ScrollBars=ScrollBars.Vertical,
        BackColor=panel,ForeColor=Color.White,Font=F(10),BorderStyle=BorderStyle.FixedSingle,
        Hint="폴더명 또는 전체 경로를 한 줄에 하나씩 입력하세요",AccessibleName="백업에서 제외할 폴더"};
    box.Height=5*box.Font.Height+6;
    return box;
 }
 static void AddExclusion(TextBox box,string path){
    var paths=Exclusions(box.Text).ToList();
    int index=paths.FindIndex(x=>x.Equals(path,StringComparison.OrdinalIgnoreCase));
    if(index<0){index=paths.Count;paths.Add(path);}
    box.Lines=paths.ToArray();
    box.Focus();
    box.Select(box.GetFirstCharIndexFromLine(index),0);
    box.ScrollToCaret();
 }
 internal static void TestExclusions(){
    using var box=ExclusionBox();
    box.CreateControl();
    for(int i=1;i<=8;i++)AddExclusion(box,@"C:\Data,Test;A\Folder"+i);
    AddExclusion(box,@"c:\data,test;a\folder8");
    if(box.Lines.Length!=8||Exclusions(box.Text).Length!=8||box.WordWrap||
       box.ScrollBars!=ScrollBars.Vertical||box.GetLineFromCharIndex(box.SelectionStart)!=7||
       box.Height!=5*box.Font.Height+6)throw new Exception("Exclusion rows failed");
 }
 TreeView tree;HintBox path,pass,skip,ext,bpass;CheckBox deep,same,protect,whole;Label status;Panel lockPage,backup;
 ComboBox backupMode;
 string root;bool busy;
 [STAThread]static void Main(string[] args){
 Application.SetHighDpiMode(HighDpiMode.DpiUnaware);Application.EnableVisualStyles();
 if(args.Length>0&&args[0]=="--test"){Tests.Run();return;}
 if(args.Length==1&&args[0]=="--register-icons"){ShellFiles.Register();return;}
 string requested=args.Length==1&&ShellFiles.Valid(args[0])?args[0]:null;
 const string id=@"Local\FolderBox.0D33BC3D." ;
 using var gate=new Mutex(false,id+"Instance",out bool first);
 using var activate=new EventWaitHandle(false,EventResetMode.AutoReset,id+"Activate");
 if(!first){
 activate.Set();
 if(requested!=null)try{ShellFiles.Send(requested);}catch(Exception){MessageBox.Show("기존 창의 ‘잠금 파일 직접 열기’를 이용하세요.");}
 return;}
 using var box=new Box();
 if(requested!=null)ShellFiles.Queue.Enqueue(requested);

 void Post(Action action){
    try{if(!box.IsDisposed)box.BeginInvoke(action);}catch(InvalidOperationException){}
 }
 void Dispatch(){
    if(box.IsDisposed||box.busy||!box.Enabled||ShellFiles.Queue.IsEmpty)return;
    if(ShellFiles.Queue.TryDequeue(out var file)){box.RestoreWindow();box.Open(file,!BackupFiles.IsBackup(file));}
 }
 RegisteredWaitHandle registration=null;
 box.EnabledChanged+=(o,e)=>{if(box.Enabled&&!ShellFiles.Queue.IsEmpty)Post(Dispatch);};
 box.Activated+=(o,e)=>{if(!ShellFiles.Queue.IsEmpty)Post(Dispatch);};
 box.Shown+=(o,e)=>{
    registration=ThreadPool.RegisterWaitForSingleObject(activate,(_,timedOut)=>Post(box.RestoreWindow),null,Timeout.Infinite,false);
    ShellFiles.Listen(()=>Post(Dispatch));
    Post(()=>{try{ShellFiles.Register();}catch(Exception ex){Error(ex);}Dispatch();});
 };
 try{Application.Run(box);}finally{registration?.Unregister(null);}}
 NotifyIcon tray;
 bool asking;
 int? trayChoice;
 void RestoreWindow(){
 if(IsDisposed)return;
 if(!Visible)Show();
 if(WindowState==FormWindowState.Minimized)WindowState=FormWindowState.Normal;
 tray.Visible=false;
 if(Enabled)Activate();else Form.ActiveForm?.Activate();
 }
 void SetupTray(){
 var menu=new ContextMenuStrip();
 menu.Items.Add("FolderBox 열기",null,(o,e)=>RestoreWindow());
 menu.Items.Add("종료",null,(o,e)=>{if(!busy&&Enabled)Close();});
 tray=new NotifyIcon{Icon=Icon,Text="FolderBox",ContextMenuStrip=menu};
 tray.MouseClick+=(o,e)=>{if(e.Button==MouseButtons.Left)RestoreWindow();};
 FormClosed+=(o,e)=>{tray.Visible=false;tray.Dispose();menu.Dispose();};
 Resize+=(o,e)=>{
 if(asking||WindowState!=FormWindowState.Minimized)return;
 asking=true;
 try{
 if(trayChoice==null){
 try{trayChoice=Registry.GetValue(@"HKEY_CURRENT_USER\Software\FolderBox","MinimizeToTray",null) as int?;}
 catch(UnauthorizedAccessException){}
 if(trayChoice is not (0 or 1)){
 WindowState=FormWindowState.Normal;
 trayChoice=MessageBox.Show(this,"최소화할 때 시스템 트레이로 보낼까요?\n\n예  •  트레이 아이콘을 클릭하면 창이 열립니다.\n아니요  •  작업 표시줄에 최소화합니다.\n\n다음 실행부터도 이 선택을 사용합니다.","FolderBox 최소화 설정",MessageBoxButtons.YesNo,MessageBoxIcon.Question)==DialogResult.Yes?1:0;
 try{Registry.SetValue(@"HKEY_CURRENT_USER\Software\FolderBox","MinimizeToTray",trayChoice.Value,RegistryValueKind.DWord);}
 catch(Exception ex){Error(ex);}
 if(trayChoice==0)WindowState=FormWindowState.Minimized;
 }}
 if(trayChoice==1){tray.Visible=true;Hide();}
 }finally{asking=false;}
 };
 }
 Box(){
 Style(this,$"FolderBox v{typeof(Box).Assembly.GetName().Version.ToString(3)}   /   폴더 보안 도구",900,665);
 Put(this,new PictureBox{Image=new Icon(Icon,48,48).ToBitmap(),SizeMode=PictureBoxSizeMode.Zoom},26,18,44,44);
 L(this,"FolderBox",82,14,210,52,20,true);
 Button a=null,b=null;
 void Switch(bool first){if(!first&&skip==null)BuildBackup();lockPage.Visible=first;backup.Visible=!first;a.ForeColor=first?mint:Color.White;b.ForeColor=first?Color.White:mint;}
 a=B(this,"01   폴더 암호화",480,22,185,()=>Switch(true));
 b=B(this,"02   폴더 백업",675,22,195,()=>Switch(false));
 path=T(this,30,90,685);path.ReadOnly=true;path.Hint="작업할 폴더를 선택하세요";path.TabStop=false;
 B(this,"폴더 선택",727,84,143,()=>{var p=Pick("작업 폴더");if(p!=null){root=p;path.Text=p;skip?.Clear();RefreshTree();}},true);
 lockPage=Put(this,new Panel(),30,145,840,449);
 backup=Put(this,new Panel(),30,145,840,449);
 status=L(this,"준비 완료",30,602,840,48,10,true);
 deep=C(lockPage,"하위 폴더 표시",0,0,155,true);
 deep.CheckedChanged+=(o,e)=>RefreshTree();
 B(lockPage,"전체 선택",175,0,115,()=>Check(true));B(lockPage,"선택 해제",300,0,115,()=>Check(false));
 tree=Put(lockPage,new TreeView{BackColor=panel,ForeColor=Color.White,BorderStyle=BorderStyle.None,CheckBoxes=true,ItemHeight=32,ShowLines=false,HideSelection=false,ShowNodeToolTips=true},0,54,415,335);
 var icons=new ImageList{ImageSize=new(22,22),ColorDepth=ColorDepth.Depth32Bit};
 foreach(bool locked in new[]{false,true}){
 var bmp=new Bitmap(22,22);using var g=Graphics.FromImage(bmp);g.SmoothingMode=SmoothingMode.AntiAlias;
 if(locked){using var pen=new Pen(Color.Gold,2);g.DrawEllipse(pen,6,2,10,13);g.FillRectangle(Brushes.Gold,3,9,16,11);g.FillRectangle(Brushes.DarkSlateGray,10,12,2,5);}
 else{g.FillRectangle(Brushes.LightSeaGreen,1,4,9,5);g.FillRectangle(Brushes.Turquoise,1,7,20,12);}
 icons.Images.Add(bmp);}
 tree.ImageList=icons;
 tree.BeforeExpand+=(o,e)=>LoadBranch(e.Node);
 tree.BeforeCheck+=(o,e)=>{if(e.Node.ImageIndex==1&&!e.Node.Checked)e.Cancel=true;};
 tree.NodeMouseDoubleClick+=(o,e)=>{if(e.Node.ImageIndex==1)Open(e.Node.Tag is FileInfo fi?fi.FullName:Path.Combine((string)e.Node.Tag,Vault.Marker),true);};
 L(lockPage,"자물쇠가 있는 폴더를 더블 클릭하면 열립니다.",0,397,415);
 L(lockPage,"잠금 설정",450,0,370,40,15);
 L(lockPage,"전체 잠금 시 하위 폴더도 함께 보호합니다.\n체크한 하위 폴더는 한 번 더 잠급니다.",450,48,380,58);
 same=C(lockPage,"체크한 하위 폴더에 모두 같은 암호 사용",450,118,380,true);
 pass=T(lockPage,450,165,380,true);
 pass.Hint="기본 암호 4~20자";
 C(lockPage,"암호 보이기",450,201,170).CheckedChanged+=(o,e)=>pass.UseSystemPasswordChar=!((CheckBox)o).Checked;
 whole=C(lockPage,"폴더 전체 잠금 (하위 폴더 포함)",450,237,385,true);
 var tip=L(lockPage,"",450,277,385,62,10,true);
 void Explain()=>tip.Text=whole.Checked?"검증 후 원본 폴더를 .folderbox 파일로 바꿉니다.":"직속 파일만 보호합니다.\n탐색기에서 폴더와 하위 폴더에 접근할 수 있습니다.";
 whole.CheckedChanged+=(o,e)=>Explain();Explain();
 B(lockPage,"선택한 폴더 잠그기",450,345,380,Lock,true);
 B(lockPage,"잠금 파일 직접 열기",450,398,380,()=>Browse(true));
 SetupTray();Switch(true);FormClosing+=(o,e)=>e.Cancel=busy;
 }
 void BuildBackup(){
 L(backup,"백업에서 제외할 폴더",0,0,510,42,14);
 skip=ExclusionBox();Put(backup,skip,0,47,680,skip.Height);
 B(backup,"폴더 추가",695,47,140,()=>{var p=Pick("제외 폴더");if(p!=null)AddExclusion(skip,p);});
 var count=L(backup,"0개 폴더",695,96,140,32,10,true);
 skip.TextChanged+=(o,e)=>count.Text=Exclusions(skip.Text).Length+"개 폴더";
 L(backup,"제외할 확장자",0,168,550,36,14);
 ext=T(backup,0,211,835);ext.Hint="예시   tmp, .log, *.bak";
 protect=C(backup,"백업 암호화",0,257,160);bpass=T(backup,173,260,490,true);bpass.Enabled=false;bpass.Hint="암호 4~20자";
 protect.CheckedChanged+=(o,e)=>bpass.Enabled=protect.Checked;
 C(backup,"암호 보이기",685,255,150).CheckedChanged+=(o,e)=>bpass.UseSystemPasswordChar=!((CheckBox)o).Checked;
 L(backup,"압축 방식",0,315,120,36,11,true);
 backupMode=Put(backup,new ComboBox{DropDownStyle=ComboBoxStyle.DropDownList,BackColor=panel,ForeColor=Color.White,FlatStyle=FlatStyle.Flat},125,319,345);
 backupMode.Items.AddRange(["ZIP 고압축","ZIP 빠르게","TAR.GZ","기존 3종 크기 비교","자동 · 용량 및 압축 효과 분석 (기본)","균형 · ZSTD 3","고압축 · ZSTD 9","최대 압축 · ZSTD 15","초고속 · 무압축"]);
 backupMode.SelectedIndex=4;
 var help=L(backup,"",490,303,345,61,9);
 void Options()=>help.Text=backupMode.SelectedIndex==4?"자동 압축 · 작은 파일 묶음 · 사전 검사\n백업 시작에서 Git 및 VSS 옵션을 선택하세요.":backupMode.SelectedIndex>=4?"대용량  ·  분할 및 증분 백업 지원\n시작 후 세부 설정을 선택하세요.":"기존 호환 방식  ·  임시 저장 공간 필요";
 backupMode.SelectedIndexChanged+=(o,e)=>Options();Options();
 B(backup,"백업 시작",0,390,305,Backup,true);B(backup,"이어서 백업",320,390,232,()=>ModernBackup(true));B(backup,"백업 파일 복원",567,390,268,()=>Browse(false));
 }
 int missed,shown;
 IEnumerable<TreeNode> Nodes(TreeNodeCollection list){
    foreach(TreeNode n in list){
        if(n.Tag==null)continue;
        yield return n;
        foreach(var c in Nodes(n.Nodes))yield return c;
    }
 }
 void TreeStatus()=>status.Text=$"표시된 폴더 {shown}개   •   접근 오류 {missed}개   •   연결 폴더는 제외됩니다.";
 void Check(bool value){
    tree.BeginUpdate();
    try{
        foreach(var n in Nodes(tree.Nodes)){
            if(value)LoadBranch(n);
            n.Checked=value&&n.ImageIndex==0;
        }
    }finally{tree.EndUpdate();TreeStatus();}
 }
 void LockedFile(string file,TreeNodeCollection list){
    var n=list.Add(file,Path.GetFileNameWithoutExtension(file),1,1);
    n.Tag=new FileInfo(file);n.ToolTipText=file;shown++;
 }
 void AddDirectory(string dir,TreeNodeCollection list){
    try{
        if(!Directory.Exists(dir)&&File.Exists(dir+Vault.Suffix)){LockedFile(dir+Vault.Suffix,list);return;}
        if(Vault.Link(dir))return;
        int i=File.Exists(Path.Combine(dir,Vault.Marker))?1:0;
        var node=list.Add(dir,new DirectoryInfo(dir).Name,i,i);
        node.Tag=dir;node.ToolTipText=dir;node.Checked=dir==root&&i==0;shown++;
        if(deep.Checked)node.Nodes.Add("…");
    }catch(IOException){missed++;}catch(UnauthorizedAccessException){missed++;}
 }
 void LoadBranch(TreeNode node){
    if(node.Tag is not string dir||node.Nodes.Count!=1||node.Nodes[0].Tag!=null)return;
    node.Nodes.Clear();
    try{
        foreach(var file in Directory.EnumerateFiles(dir,"*"+Vault.Suffix))LockedFile(file,node.Nodes);
        foreach(var sub in Directory.EnumerateDirectories(dir))AddDirectory(sub,node.Nodes);
    }catch(IOException){missed++;}catch(UnauthorizedAccessException){missed++;}
    TreeStatus();
 }
 void RefreshTree(){
    tree.BeginUpdate();
    try{
        tree.Nodes.Clear();shown=missed=0;if(root==null)return;
        AddDirectory(root,tree.Nodes);
        if(tree.Nodes.Count>0){LoadBranch(tree.Nodes[0]);tree.Nodes[0].Expand();}
        TreeStatus();
    }finally{tree.EndUpdate();}
 }
 internal static void TestTree(string folder){
    using var app=new Box();
    app.BuildBackup();if(app.backupMode.SelectedIndex!=4)throw new Exception("Auto default");app.root=folder;app.RefreshTree();
    if(app.shown!=2)throw new Exception("Initial tree scan was not lazy");
    app.Check(true);
    if(app.Nodes(app.tree.Nodes).Count(n=>n.Checked)!=3)throw new Exception("Nested selection failed");
    app.Check(false);
    if(app.Nodes(app.tree.Nodes).Any(n=>n.Checked))throw new Exception("Tree clear failed");
 }
 async Task Work(string msg,Action job){
 busy=true;Enabled=false;status.Text=msg;UseWaitCursor=true;
 try{await Task.Run(()=>{
    var worker=Thread.CurrentThread;
    var original=worker.Priority;
    try{worker.Priority=ThreadPriority.BelowNormal;job();}
    finally{worker.Priority=original;}
 });status.Text="완료   •   "+msg;}
 catch{status.Text="작업 중단   •   "+msg;throw;}
 finally{Enabled=true;busy=false;UseWaitCursor=false;Activate();}}
 static string Ask(string title,string mainKey){
 using var f=new Form();Style(f,"하위 폴더 암호",490,225);
 L(f,title,20,10,450,42);var t=T(f,20,62,450,true);t.Hint="암호 4~20자";
 var inherit=C(f,"기본 암호 사용",20,103,220,true);
 C(f,"암호 보이기",270,103,190).CheckedChanged+=(o,e)=>t.UseSystemPasswordChar=!((CheckBox)o).Checked;
 t.Enabled=false;inherit.CheckedChanged+=(o,e)=>{t.Enabled=!inherit.Checked;if(t.Enabled)t.Focus();};
 f.AcceptButton=B(f,"확인",320,164,150,()=>{if(inherit.Checked)t.Text=mainKey;Vault.Password(t.Text);f.DialogResult=DialogResult.OK;},true);
 return f.ShowDialog()==DialogResult.OK?t.Text:null;}
 async void Lock(){
 try{
 var jobs=new List<(string dir,string key)>();
 var selected=Nodes(tree.Nodes).Where(n=>n.Checked&&n.ImageIndex==0).ToArray();
 if(selected.Length==0)throw new Exception("잠글 폴더를 선택하세요.");
 var mainKey=Vault.Password(pass.Text);
 foreach(var n in selected){
 string dir=(string)n.Tag;
 var key=dir==root||same.Checked?mainKey:Ask(Path.GetRelativePath(root,dir),mainKey);
 if(key==null)return;
 jobs.Add((dir,key));}
 bool full=whole.Checked;
 if(!Yes(jobs.Count+"개 폴더를 잠급니다.\n"+(full?"체크하지 않은 하위 폴더도 포함됩니다. 체크한 하위 폴더는 추가로 잠깁니다.\n검증 후 원본 폴더 전체를 휴지통 없이 삭제하고 같은 위치에 .folderbox 파일을 남깁니다.":"직속 파일만 암호화 후 휴지통 없이 삭제합니다. 폴더와 미선택 하위 폴더는 탐색기에서 열립니다.")+"\n잠금 대상 경로를 연 탐색기 창을 자동으로 닫습니다. 같은 창의 다른 탭도 닫힐 수 있습니다.\n별도 백업을 권장합니다. 계속하시겠습니까?"))return;
 busy=true;Enabled=false;status.Text="잠금 대상 탐색기 창을 닫는 중";
 try{await ExplorerWindows.CloseTargets(jobs.Select(j=>j.dir).ToArray(),full);}
 catch{status.Text="탐색기 확인 실패 • 잠금 중단";throw;}
 finally{Enabled=true;busy=false;}
 pass.Clear();
 using var popup=new Form();
 Style(popup,"FolderBox ? ?? ??",510,166);
 popup.ControlBox=false;popup.ShowInTaskbar=false;popup.StartPosition=FormStartPosition.CenterParent;
 var phase=L(popup,"?? ?? ?",22,12,380,36,12,true);
 var percent=L(popup,"0%",406,12,82,36,14,true);
 percent.TextAlign=ContentAlignment.MiddleRight;
 var bar=Put(popup,new ProgressBar{Maximum=100,Style=ProgressBarStyle.Continuous},22,58,466,22);
 var folder=L(popup,"",22,93,466,48);folder.UseMnemonic=false;
 popup.Show(this);
 bool ConfirmSpace(long need,long free)=>(bool)popup.Invoke(new Func<bool>(()=>
 MessageBox.Show(popup,$"?? ? ?? ?? ?? {need:N0}???\n?? ??? ?? ?? {free:N0}???\n\n???? ?? ??? ??? ? ????. ?????????",
 "?? ?? ??",MessageBoxButtons.YesNo,MessageBoxIcon.Warning,MessageBoxDefaultButton.Button2)==DialogResult.Yes));
 try{
 int completed=0;
 foreach(var j in jobs.OrderByDescending(x=>x.dir.Length)){
 folder.Text=j.dir;
 void Report(int value,string stage){
 popup.Invoke(new Action(()=>{
 int overall=(completed*100+value)/jobs.Count;
 phase.Text=$"{completed+1} / {jobs.Count}   {stage}";
 bar.Value=overall;percent.Text=overall+"%";
 }));
 }
 Report(0,"?? ?? ? ?? ??");
 await Work("?? ? ?? ?   "+j.dir,()=>{
 if(full)Vault.Seal(j.dir,j.key,Report,ConfirmSpace);else Vault.Lock(j.dir,j.key,Report,ConfirmSpace);
 });
 completed++;
 }}
 finally{RefreshTree();}
 status.Text=jobs.Count+"개 폴더 잠금 완료";
 }catch(Exception ex){Error(ex);}}


 async void Backup(){
 try{
 if(backupMode.SelectedIndex>=4){ModernBackup(false);return;}
 if(root==null||Vault.Link(root))throw new Exception("일반 폴더를 선택하세요.");
 var key=protect.Checked?Vault.Password(bpass.Text):null;
 var excluded=Exclusions(skip.Text);var types=Split(ext.Text);
 int mode=backupMode.SelectedIndex;
 using var a=mode is 0 or 3?Vault.Temp():null;
 using var b=mode is 1 or 3?Vault.Temp():null;
 using var c=mode is 2 or 3?Vault.Temp():null;
 FileStream[] streams=[a,b,c];string[] names=["ZIP   고압축","ZIP   빠르게","TAR.GZ"];
 string[] files=null;
 await Work("파일 목록 확인",()=>files=Vault.Walk(root,true,excluded,types).ToArray());
 if(files.Length==0)throw new Exception("백업할 항목이 없습니다.");
 using var f=new Form();Style(f,"압축 결과 비교",510,285);
 L(f,"저장할 형식을 선택하세요",20,10,470,52,14,true);
 int chosen=mode;
 for(int i=0;i<3;i++){
 if(mode!=3&&mode!=i)continue;
 int index=i;await Work(names[i]+" 압축 중",()=>Vault.Pack(streams[index],root,files,index));
 long n=streams[i].Length;if(key!=null)n+=454+20*((n+1048575)/1048576+1);
 B(f,names[i]+"      "+n.ToString("N0")+" 바이트",20,72+i*65,470,()=>{chosen=index;f.DialogResult=DialogResult.OK;});}
 if(mode==3&&f.ShowDialog()!=DialogResult.OK)return;
 var raw=chosen==2?".tar.gz":".zip";
 var filter="FolderBox 백업 정리함 (*.fbb)|*.fbb"+(key==null?"|일반 압축 파일 (*"+raw+")|*"+raw:"");
 using var save=new SaveFileDialog{Title=$"백업 저장  ({streams[chosen].Length:N0} 바이트, 암호화 전)",FileName="Backup_"+DateTime.Now.ToString("yyyyMMdd_HHmmss"),Filter=filter,AddExtension=false,OverwritePrompt=false};
 if(save.ShowDialog()!=DialogResult.OK)return;
 var dest=BackupFiles.Normalize(save.FileName,key==null&&save.FilterIndex==2?raw:BackupFiles.Extension);
 if(File.Exists(dest)||Directory.Exists(dest))throw new IOException("같은 이름이 이미 있습니다. 다른 이름으로 저장하세요. "+dest);
 await Work("백업 저장 및 검증",()=>Vault.Save(streams[chosen],dest,key));bpass.Clear();status.Text="백업 완료   "+dest;
 ShellFiles.RevealBackup(dest);
 }catch(Exception ex){Error(ex);}}
 void Browse(bool folder){
 using var d=new OpenFileDialog{Filter=folder?"잠금 파일|*.folderbox;*.lockbox":"백업 파일|*.fbb;*.fbox;*.zip;*.tar.gz"};
 if(d.ShowDialog()==DialogResult.OK)Open(d.FileName,folder);}
 static string Answers(){
 using var f=new Form();Style(f,"관리자 문의",445,419);
 L(f,"오답 시 다음 날 0시부터 다시 시도할 수 있습니다.",18,12,410,48,10,true);
 string[] labels=["이름","전화번호","이메일 주소","혈액형","발 사이즈"];
 TextBox[] fields=new TextBox[5];
 for(int i=0;i<5;i++){L(f,labels[i],20,73+i*53,120);fields[i]=T(f,145,74+i*53,275);}
 f.AcceptButton=B(f,"확인 후 해제",20,350,400,()=>{if(fields.All(x=>x.Text.Trim().Length>0))f.DialogResult=DialogResult.OK;},true);
 if(f.ShowDialog()!=DialogResult.OK)return null;
 var v=fields.Select(x=>x.Text.Trim()).ToArray();v[1]=v[1].Replace("-","");v[3]=v[3].ToUpperInvariant();return string.Join("|",v);}
 static Stream Unlock(string path,bool folder,Stream guard){
 Stream result=null;
 using var f=new Form();Style(f,"잠금 해제",465,306);
 L(f,Path.GetFileName(path),20,10,420,44,13,true);
 var p=T(f,20,65,425,true);p.Hint="암호를 입력하세요";
 C(f,"암호 보이기",20,100,200).CheckedChanged+=(o,e)=>p.UseSystemPasswordChar=!((CheckBox)o).Checked;
 var temp=C(f,"1회 열람  •  전용 탐색창에서 읽기 전용으로 열기",20,138,425,folder);temp.Visible=folder;
 L(f,folder?"체크 해제 시 영구 해제합니다.":"선택한 위치에 백업을 복원합니다.",20,176,420);
 void Attempt(bool admin){
 string answer=null;
 using var reg=Registry.CurrentUser.CreateSubKey(@"Software\FolderBox");
 if(admin){
 if((string)reg.GetValue("failed")==DateTime.Today.ToString("yyyyMMdd"))throw new Exception("내일 다시 시도하세요.");
 answer=Answers();if(answer==null)return;}
 try{
 if(folder&&temp.Checked)result=new SessionStream(guard,p.Text,answer);
 else{
 using var backupSource=folder?null:File.OpenRead(path);
 Stream src=guard??backupSource;
 var output=Vault.Temp();
 try{Vault.Crypt(src,output,p.Text,false,answer);result=output;}
 catch{output.Dispose();throw;}
 }}
 catch(CryptographicException)when(admin){reg.SetValue("failed",DateTime.Today.ToString("yyyyMMdd"));throw new Exception("답변이 틀리거나 파일이 손상되었습니다. 내일 다시 시도하세요.");}
 f.DialogResult=DialogResult.OK;}
 B(f,"관리자 문의",20,234,195,()=>Attempt(true));f.AcceptButton=B(f,"잠금 해제",230,234,215,()=>Attempt(false),true);
 return f.ShowDialog()==DialogResult.OK?result:null;}
 async void Open(string path,bool folder){
 try{
 if(!folder&&BackupFiles.IsBackup(path)&&BackupStream.IsNew(path)){ModernRestore(path);return;}
 bool encrypted=folder||BackupFiles.Encrypted(path);
 using var guard=folder?new FileStream(path,FileMode.Open,FileAccess.Read,FileShare.None):null;
 using Stream file=encrypted?Unlock(path,folder,guard):File.OpenRead(path);
 if(file==null)return;
 bool full=folder&&path.EndsWith(Vault.Suffix,StringComparison.OrdinalIgnoreCase);
 string parent=folder?(full?Vault.Destination(path):Path.GetDirectoryName(path)):Pick("복원 위치 선택");if(parent==null)return;
 if(file is SessionStream){
 try{ViewSession(file,parent);}
 finally{ShellFiles.Queue.Clear();status.Text="열람 종료   •   원본 잠금 유지";}
 return;
 }
 string dir=folder?parent:Path.Combine(parent,"Restore_"+Guid.NewGuid().ToString("N")[..10]);
 bool tar=file.ReadByte()==31;file.Position=0;
 if(full&&!Yes("폴더 전체를 복원하고 검증 후 잠금 파일을 삭제할까요?"))return;
 if(folder&&!full){
 using var z=new System.IO.Compression.ZipArchive(file,System.IO.Compression.ZipArchiveMode.Read,true);
 foreach(var e in z.Entries){
 var dest=Path.Combine(parent,e.Name);
 if(e.Name!=e.FullName||Directory.Exists(dest))throw new InvalidDataException();
 if(!File.Exists(dest))continue;
 using var existing=File.OpenRead(dest);using var archived=e.Open();
 if(Vault.Link(dest)||!SHA256.HashData(existing).SequenceEqual(SHA256.HashData(archived)))
 throw new Exception("기존 파일과 이름이 겹칩니다. 기존 파일을 다른 위치로 옮긴 뒤 다시 시도하세요.");
 }
 if(!Yes("파일을 원래 위치에 복원하고 잠금 파일을 삭제할까요?"))return;
 }
 if(!full)Directory.CreateDirectory(dir);
 await Work("파일 복원",()=>{if(full)Vault.Unseal(file,dir);else if(folder)Vault.Restore(file,dir);else Vault.Extract(file,dir,tar);});
 if(folder){guard.Dispose();File.Delete(path);RefreshTree();}
 status.Text="복원 완료   "+dir;
 Process.Start(new ProcessStartInfo(dir){UseShellExecute=true});
 }catch(Exception ex){Error(ex);}}
}

