using System.Diagnostics;
using System.Security.Cryptography;
using System.Drawing.Drawing2D;
using Microsoft.Win32;
class Box:Form{
 static Color bg=Color.FromArgb(16,23,35),panel=Color.FromArgb(30,42,60),mint=Color.FromArgb(65,218,191);
 static Font F(float n=10,bool bold=false)=>new("맑은 고딕",n,bold?FontStyle.Bold:FontStyle.Regular);
 static void Style(Form f,string title,int w,int h){
 f.Text=title;f.Font=F();f.BackColor=bg;f.ForeColor=Color.WhiteSmoke;f.ClientSize=new(w,h);
 f.Icon=Icon.ExtractAssociatedIcon(Application.ExecutablePath);f.StartPosition=FormStartPosition.CenterScreen;
 f.FormBorderStyle=FormBorderStyle.FixedSingle;f.MaximizeBox=false;f.AutoScroll=true;
 }
 static T Put<T>(Control f,T c,int x,int y,int w,int h=36)where T:Control{
 c.SetBounds(x,y,w,h);f.Controls.Add(c);return c;}
 static Label L(Control f,string t,int x,int y,int w,int h=32,float n=10,bool accent=false)=>Put(f,new Label{Text=t,Font=F(n,accent||n>11),ForeColor=accent?mint:Color.Gainsboro,TextAlign=ContentAlignment.MiddleLeft,AutoEllipsis=true},x,y,w,h);
 static Button B(Control f,string t,int x,int y,int w,Action act,bool primary=false){
 var b=Put(f,new Button{Text=t,BackColor=primary?mint:panel,ForeColor=primary?bg:Color.White,FlatStyle=FlatStyle.Flat,Cursor=Cursors.Hand,Font=F(10,true)},x,y,w,40);
 b.FlatAppearance.BorderSize=0;b.Click+=(o,e)=>{try{act();}catch(Exception ex){Error(ex);}};return b;}
 static void Error(Exception ex)=>MessageBox.Show(ex is CryptographicException?"암호가 틀리거나 파일이 손상되었습니다.":ex.Message,"FolderBox",MessageBoxButtons.OK,MessageBoxIcon.Warning);
 static TextBox T(Control f,int x,int y,int w,bool secret=false)=>Put(f,new TextBox{BackColor=panel,ForeColor=Color.White,BorderStyle=BorderStyle.FixedSingle,Font=F(12),UseSystemPasswordChar=secret},x,y,w);
 static CheckBox C(Control f,string t,int x,int y,int w,bool check=false)=>Put(f,new CheckBox{Text=t,Checked=check,FlatStyle=FlatStyle.Standard},x,y,w);
 static string Pick(string title){using var d=new FolderBrowserDialog{Description=title,UseDescriptionForTitle=true};return d.ShowDialog()==DialogResult.OK?d.SelectedPath:null;}
 static bool Yes(string msg)=>MessageBox.Show(msg,"FolderBox",MessageBoxButtons.YesNo,MessageBoxIcon.Warning,MessageBoxDefaultButton.Button2)==DialogResult.Yes;
 static string[] Split(string t)=>t.Split([';',',','\r','\n'],StringSplitOptions.RemoveEmptyEntries|StringSplitOptions.TrimEntries);
 TreeView tree;TextBox path,pass,skip,ext,bpass;CheckBox deep,same,remove,protect;Label status;Panel lockPage,backup;
 string root;bool busy;
 [STAThread]static void Main(string[] args){
 Application.SetHighDpiMode(HighDpiMode.DpiUnaware);Application.EnableVisualStyles();
 if(args.Length>0&&args[0]=="--test"){Tests.Run();return;}
 Application.Run(new Box());}
 Box(){
 Style(this,"FolderBox   /   폴더 보안 도구",900,665);
 Put(this,new PictureBox{Image=new Icon(Icon,48,48).ToBitmap(),SizeMode=PictureBoxSizeMode.Zoom},26,18,44,44);
 L(this,"FolderBox",82,14,210,52,20,true);
 Button a=null,b=null;
 void Switch(bool first){lockPage.Visible=first;backup.Visible=!first;a.ForeColor=first?mint:Color.White;b.ForeColor=first?Color.White:mint;}
 a=B(this,"01   폴더 암호화",480,22,185,()=>Switch(true));
 b=B(this,"02   폴더 백업",675,22,195,()=>Switch(false));
 path=T(this,30,90,685);path.ReadOnly=true;path.Text="작업할 폴더를 선택하세요";
 B(this,"폴더 선택",727,84,143,()=>{var p=Pick("작업 폴더");if(p!=null){root=p;path.Text=p;skip.Clear();RefreshTree();}},true);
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
 tree.NodeMouseDoubleClick+=(o,e)=>{if(e.Node.ImageIndex==1)Open(Path.Combine((string)e.Node.Tag,Vault.Marker),true);};
 L(lockPage,"자물쇠가 있는 폴더를 더블 클릭하면 열립니다.",0,397,415);
 L(lockPage,"잠금 설정",450,0,370,40,15);
 L(lockPage,"각 폴더의 직속 파일만 잠급니다.\n하위 폴더는 따로 체크하세요.",450,48,380,58);
 same=C(lockPage,"선택한 폴더에 같은 암호 사용",450,118,380,true);
 pass=T(lockPage,450,165,380,true);pass.PlaceholderText="암호 4~20자";
 same.CheckedChanged+=(o,e)=>pass.Enabled=same.Checked;
 C(lockPage,"암호 표시",450,201,170).CheckedChanged+=(o,e)=>pass.UseSystemPasswordChar=!((CheckBox)o).Checked;
 remove=C(lockPage,"검증 후 원본 파일 삭제",450,248,380);
 L(lockPage,"체크하지 않으면 평문 원본이 남습니다.",450,287,385,35,10,true);
 B(lockPage,"선택한 폴더 잠그기",450,345,380,Lock,true);
 B(lockPage,"잠금 파일 직접 열기",450,398,380,()=>Browse(true));
 L(backup,"백업에서 제외할 폴더",0,0,510,42,14);
 skip=T(backup,0,56,680);skip.PlaceholderText="폴더명 또는 전체 경로를 세미콜론으로 구분";
 B(backup,"폴더 추가",695,51,140,()=>{var p=Pick("제외 폴더");if(p!=null)skip.Text+=p+";";});
 L(backup,"제외할 확장자",0,104,550,42,14);
 ext=T(backup,0,157,835);ext.PlaceholderText="예시   tmp, .log, *.bak";
 protect=C(backup,"백업 암호화",0,213,160);bpass=T(backup,173,216,490,true);bpass.Enabled=false;bpass.PlaceholderText="암호 4~20자";
 protect.CheckedChanged+=(o,e)=>bpass.Enabled=protect.Checked;
 C(backup,"암호 표시",685,211,150).CheckedChanged+=(o,e)=>bpass.UseSystemPasswordChar=!((CheckBox)o).Checked;
 L(backup,"내장 ZIP · TAR.GZ 압축기로 실제 크기를 비교한 후 저장 방식을 선택합니다.\n암호화 백업은 FolderBox에서 복원할 수 있습니다.",0,268,830,70);
 B(backup,"압축 크기 비교 및 백업",0,365,410,Backup,true);B(backup,"백업 파일 복원",425,365,410,()=>Browse(false));
 Switch(true);FormClosing+=(o,e)=>e.Cancel=busy;
 }
 IEnumerable<TreeNode> Nodes(TreeNodeCollection list){foreach(TreeNode n in list){yield return n;foreach(var c in Nodes(n.Nodes))yield return c;}}
 void Check(bool value){foreach(var n in Nodes(tree.Nodes))n.Checked=value&&n.ImageIndex==0;}
 void RefreshTree(){
 tree.Nodes.Clear();if(root==null)return;
 int missed=0;
 void Add(string dir,TreeNodeCollection list){
 try{
 if(Vault.Link(dir))return;
 int i=File.Exists(Path.Combine(dir,Vault.Marker))?1:0;
 var node=list.Add(dir,new DirectoryInfo(dir).Name,i,i);node.Tag=dir;node.ToolTipText=dir;node.Checked=dir==root&&i==0;
 if(deep.Checked)foreach(var sub in Directory.GetDirectories(dir))Add(sub,node.Nodes);
 }catch{missed++;}}
 Add(root,tree.Nodes);if(tree.Nodes.Count>0)tree.Nodes[0].Expand();
 status.Text="폴더 "+tree.GetNodeCount(true)+"개   •   접근 오류 "+missed+"개   •   연결 폴더는 제외됩니다.";
 }
 async Task Work(string msg,Action job){
 busy=true;Enabled=false;status.Text=msg;UseWaitCursor=true;
 try{await Task.Run(job);status.Text="완료   •   "+msg;}
 catch{status.Text="작업 중단   •   "+msg;throw;}
 finally{Enabled=true;busy=false;UseWaitCursor=false;Activate();}}
 static string Ask(string title){
 using var f=new Form();Style(f,"폴더별 암호",490,175);
 L(f,title,20,10,450,42);var t=T(f,20,62,450,true);t.PlaceholderText="암호 4~20자";
 f.AcceptButton=B(f,"확인",320,112,150,()=>{Vault.Password(t.Text);f.DialogResult=DialogResult.OK;},true);
 return f.ShowDialog()==DialogResult.OK?t.Text:null;}
 async void Lock(){
 try{
 var jobs=new List<(string dir,string key)>();
 foreach(var n in Nodes(tree.Nodes).Where(n=>n.Checked&&n.ImageIndex==0)){
 string dir=(string)n.Tag;if(!Directory.EnumerateFiles(dir).Any(p=>!Vault.Link(p)))continue;
 var key=same.Checked?Vault.Password(pass.Text):Ask(dir);if(key==null)return;jobs.Add((dir,key));}
 if(jobs.Count==0)throw new Exception("직속 파일이 있는 잠기지 않은 폴더를 체크하세요.");
 bool del=remove.Checked;
 if(!Yes(jobs.Count+"개 폴더에 잠금 파일을 만듭니다.\n"+(del?"검증된 원본은 휴지통 없이 삭제됩니다. 별도 백업을 권장합니다.":"평문 원본도 그대로 남습니다.")+"\n계속하시겠습니까?"))return;
 pass.Clear();
 try{foreach(var j in jobs)await Work("잠금 및 검증 중   "+j.dir,()=>Vault.Lock(j.dir,j.key,del));}
 finally{RefreshTree();}
 status.Text=jobs.Count+"개 폴더 잠금 완료"+(del?"":"   •   평문 원본 유지");
 }catch(Exception ex){Error(ex);}}


 async void Backup(){
 try{
 if(root==null||Vault.Link(root))throw new Exception("일반 폴더를 선택하세요.");
 var key=protect.Checked?Vault.Password(bpass.Text):null;
 var excluded=Split(skip.Text);var types=Split(ext.Text);
 using var a=Vault.Temp();using var b=Vault.Temp();using var c=Vault.Temp();
 FileStream[] streams=[a,b,c];string[] names=["ZIP   고압축","ZIP   빠르게","TAR.GZ"];
 string[] files=null;
 await Work("파일 목록 확인",()=>files=Vault.Walk(root,true,excluded,types).ToArray());
 if(files.Length==0)throw new Exception("백업할 항목이 없습니다.");
 using var f=new Form();Style(f,"압축 결과 비교",510,285);
 L(f,"저장할 형식을 선택하세요",20,10,470,52,14,true);
 int chosen=0;
 for(int i=0;i<3;i++){
 int index=i;await Work(names[i]+" 압축 중",()=>Vault.Pack(streams[index],root,files,index));
 long n=streams[i].Length;if(key!=null)n+=454+20*((n+1048575)/1048576+1);
 B(f,names[i]+"      "+n.ToString("N0")+" 바이트",20,72+i*65,470,()=>{chosen=index;f.DialogResult=DialogResult.OK;});}
 if(f.ShowDialog()!=DialogResult.OK)return;
 var suffix=(chosen==2?".tar.gz":".zip")+(key==null?"":".fbox");
 using var save=new SaveFileDialog{FileName="Backup_"+DateTime.Now.ToString("yyyyMMdd_HHmmss")+suffix,Filter="FolderBox |*"+suffix,OverwritePrompt=false};
 if(save.ShowDialog()!=DialogResult.OK)return;
 var dest=save.FileName;if(!dest.EndsWith(suffix,StringComparison.OrdinalIgnoreCase))dest+=suffix;
 await Work("백업 저장 및 검증",()=>Vault.Save(streams[chosen],dest,key));bpass.Clear();status.Text="백업 완료   "+dest;
 }catch(Exception ex){Error(ex);}}
 void Browse(bool folder){
 using var d=new OpenFileDialog{Filter=folder?"잠금 파일|*.lockbox":"백업 파일|*.fbox;*.zip;*.tar.gz"};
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
 static bool Unlock(string path,bool folder,Stream output,out bool once){
 using var f=new Form();Style(f,"잠금 해제",465,267);
 L(f,Path.GetFileName(path),20,10,420,44,13,true);
 var p=T(f,20,65,425,true);p.PlaceholderText="암호를 입력하세요";
 var temp=C(f,"1회 열람  •  닫으면 임시 변경 사항 삭제",20,110,425,folder);temp.Visible=folder;
 L(f,folder?"체크 해제 시 영구 해제합니다.":"선택한 위치에 백업을 복원합니다.",20,148,420);
 void Attempt(bool admin){
 string answer=null;
 using var reg=Registry.CurrentUser.CreateSubKey(@"Software\FolderBox");
 if(admin){
 if((string)reg.GetValue("failed")==DateTime.Today.ToString("yyyyMMdd"))throw new Exception("내일 다시 시도하세요.");
 answer=Answers();if(answer==null)return;}
 using var src=File.OpenRead(path);output.SetLength(0);
 try{Vault.Crypt(src,output,p.Text,false,answer);}
 catch(CryptographicException)when(admin){reg.SetValue("failed",DateTime.Today.ToString("yyyyMMdd"));throw new Exception("답변이 틀리거나 파일이 손상되었습니다. 내일 다시 시도하세요.");}
 f.DialogResult=DialogResult.OK;}
 B(f,"관리자 문의",20,198,195,()=>Attempt(true));f.AcceptButton=B(f,"잠금 해제",230,198,215,()=>Attempt(false),true);
 bool ok=f.ShowDialog()==DialogResult.OK;once=temp.Checked;return ok;}
 async void Open(string path,bool folder){
 try{
 bool once=false;bool encrypted=folder||path.EndsWith(".fbox",StringComparison.OrdinalIgnoreCase);
 using var guard=folder?new FileStream(path,FileMode.Open,FileAccess.Read,FileShare.Read):null;using var file=encrypted?Vault.Temp():File.OpenRead(path);
 if(encrypted&&!Unlock(path,folder,file,out once))return;
 string parent=folder?Path.GetDirectoryName(path):Pick("복원 위치 선택");if(parent==null)return;
 string dir=once?Path.Combine(Path.GetTempPath(),"FolderBox-"+Guid.NewGuid()):folder?parent:Path.Combine(parent,"Restore_"+Guid.NewGuid().ToString("N")[..10]);
 bool tar=file.ReadByte()==31;file.Position=0;
 if(folder&&!once){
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
 Directory.CreateDirectory(dir);
 try{
 await Work("파일 복원",()=>{if(folder&&!once)Vault.Restore(file,dir);else Vault.Extract(file,dir,tar);});
 if(folder&&!once){guard.Dispose();File.Delete(path);RefreshTree();}
 status.Text="복원 완료   "+dir;
 Process.Start(new ProcessStartInfo(dir){UseShellExecute=true});
 if(once)MessageBox.Show("열람을 마친 후 열어 둔 파일을 닫고 확인을 누르세요.\n임시 폴더와 변경 사항이 삭제됩니다.\n"+dir,"1회 열람");
 }finally{if(once)Directory.Delete(dir,true);}
 }catch(Exception ex){Error(ex);}}
}

