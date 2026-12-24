using Microsoft.Win32;
using System.Diagnostics;
using System.Security.Cryptography;
partial class Box
{
    static ComboBox Choice(Form f,int x,int y,int w,int index,params string[] choices){
        var c=Put(f,new ComboBox{DropDownStyle=ComboBoxStyle.DropDownList,BackColor=panel,ForeColor=Color.White,FlatStyle=FlatStyle.Flat},x,y,w);
        c.Items.AddRange(choices);c.SelectedIndex=index;return c;
    }
    static bool Settings(Job2 job,out long split,out bool incremental){
        using var f=new Form();Style(f,"FolderBox   /   대용량 백업 설정",570,617);
        L(f,"백업 설정",25,14,510,45,16,true);
        L(f,"백업 종류",25,75,145);
        var kind=Choice(f,180,77,360,0,"전체 백업","증분 백업  ·  이전 백업 필요");
        L(f,"분할 크기",25,121,145);
        var parts=Choice(f,180,123,360,0,"분할 안 함","1 GiB","2 GiB","FAT32용  3,900 MiB","5 GiB","10 GiB","20 GiB","50 GiB","직접 입력 (MiB)");
        var custom=Put(f,new NumericUpDown{Minimum=16,Maximum=1048576,Value=1024,Enabled=false,BackColor=panel,ForeColor=Color.White},180,162,360);
        parts.SelectedIndexChanged+=(o,e)=>custom.Enabled=parts.SelectedIndex==8;
        L(f,"압축 작업 수",25,203,145);
        var cpu=Choice(f,180,205,360,1,"1개  ·  저부하","2개  ·  균형","4개","8개");
        L(f,"입출력 버퍼 예산",25,249,150);
        var memory=Choice(f,180,251,360,1,"32 MiB","64 MiB","128 MiB","256 MiB");
        L(f,"처리 속도 제한",25,295,150);
        var rate=Choice(f,180,297,360,0,"제한 없음","10 MiB/s","25 MiB/s","50 MiB/s","100 MiB/s","200 MiB/s");
        var bundle=C(f,"16 KiB 이하 작은 파일 묶음 압축",25,332,520,true);
        var git=C(f,"Git 저장소 경량 백업  ·  .git 및 배포 파일 유지",25,370,520);
        L(f,"추가 제외   obj, testbin, __pycache__, .pytest_cache, .vs",43,405,508,27,9,true);
        var vss=C(f,"VSS 시점 복사본 사용  ·  로컬 NTFS 및 관리자 권한 필요",25,439,530);
        L(f,"검증 후 저장합니다. 분할 조각과 이전 백업은 같은 폴더에 보관하세요.\n증분 백업은 이전 백업과 동일한 암호 설정을 사용합니다.",25,480,525,58,9);
        B(f,"취소",25,555,145,f.Close);
        f.AcceptButton=B(f,"저장 위치 선택",190,555,350,()=>f.DialogResult=DialogResult.OK,true);
        split=0;incremental=false;
        if(f.ShowDialog()!=DialogResult.OK)return false;
        job.GitPreset=git.Checked;job.UseSnapshot=vss.Checked;job.BundleSmall=bundle.Checked;
        job.Buffer=32<<memory.SelectedIndex;
        job.Workers=Math.Min(Environment.ProcessorCount,1<<cpu.SelectedIndex);
        job.Rate=new[]{0,10,25,50,100,200}[rate.SelectedIndex];
        split=new long[]{0,1024,2048,3900,5120,10240,20480,51200,(long)custom.Value}[parts.SelectedIndex]*1048576L;
        incremental=kind.SelectedIndex==1;
        return true;
    }

    bool Progress2(Job2 job,Action run,bool restore){
        using var f=new Form();Style(f,"FolderBox   /   "+(restore?"복원":"백업"),650,352);
        f.MinimizeBox=false;
        var stage=L(f,"준비 중",25,16,440,42,16,true);
        var percent=L(f,"",475,16,150,42,15,true);
        var bar=Put(f,new ProgressBar{Maximum=1000},25,71,600,15);
        var sizes=L(f,"",25,99,610,65);
        var speed=L(f,"",25,165,610,35);
        var file=L(f,"",25,207,600,52);
        bool finished=false;Exception failure=null;
        Button pause=null;
        pause=B(f,"일시정지",25,281,276,()=>{
            if(job.Run.IsSet){job.Run.Reset();job.Clock.Stop();pause.Text="계속하기";}
            else{job.Clock.Start();job.Run.Set();pause.Text="일시정지";}
        });
        void Cancel(){
            if(job.Stop.IsCancellationRequested)return;
            if(!Yes(restore?"복원을 중단할까요? 미완료 파일은 별도 폴더에 남습니다.":"백업을 중단할까요? 기록된 .partial 파일로 이어서 진행할 수 있습니다."))return;
            job.Stop.Cancel();job.Run.Set();pause.Enabled=false;
        }
        B(f,"중단",322,281,303,Cancel);
        f.FormClosing+=(o,e)=>{if(!finished){e.Cancel=true;Cancel();}};
        using var timer=new System.Windows.Forms.Timer{Interval=300};
        timer.Tick+=(o,e)=>{
            long n=job.Done,total=job.Total;
            double per=total==0?0:Math.Clamp((double)n/total,0,1);
            double bps=n/Math.Max(0.01,job.Clock.Elapsed.TotalSeconds);
            stage.Text=job.Stop.IsCancellationRequested?"중단 중":job.Run.IsSet?job.Stage:"일시정지";
            bool known=total>0&&!restore&&job.Clock.ElapsedTicks>0;
            percent.Text=known?per.ToString("P1"):"";
            bar.Style=known?ProgressBarStyle.Continuous:ProgressBarStyle.Marquee;
            bar.Value=(int)(per*1000);
            sizes.Text=restore?"복원한 용량   "+Job2.Size(n):
                $"처리   {Job2.Size(n)} / {Job2.Size(total)}      파일   {job.Files:N0} / {job.Count:N0}\n저장   {Job2.Size(job.Stored)}      재사용   {Job2.Size(job.Reused)}";
            speed.Text=Job2.Size((long)bps)+"/s";
            if(!restore&&job.Stored>0&&n>0&&job.Stage!="저장 결과 검증")speed.Text+=$"    ·    절감률 {1-job.Stored/(double)n:P1}";
            if(known&&bps>0)speed.Text+="    ·    이 단계 예상 남은 시간  "+TimeSpan.FromSeconds(Math.Min(8640000,Math.Max(0,total-n)/bps)).ToString(@"d\.hh\:mm\:ss");
            if(job.Stage=="파일 접근 및 용량 검사"){
                sizes.Text=$"검사한 파일 {job.Count:N0}개    {Job2.Size(job.Total)}\n접근 실패 {job.Failed:N0}개    재시도 {job.Retries:N0}회";
                speed.Text="원본 파일을 변경하지 않고 읽기 권한을 확인합니다.";
            }
            file.Text=job.Current;
        };
        job.Confirm=message=>(bool)f.Invoke(new Func<bool>(()=>MessageBox.Show(f,message,"백업 전 검사 결과",MessageBoxButtons.YesNo,MessageBoxIcon.Information)==DialogResult.Yes));
        f.Shown+=async(o,e)=>{
            timer.Start();
            try{await Task.Run(()=>{
                var thread=Thread.CurrentThread;var priority=thread.Priority;
                try{thread.Priority=ThreadPriority.BelowNormal;run();}
                finally{thread.Priority=priority;}
            });}
            catch(Exception ex){failure=ex;}
            finally{timer.Stop();finished=true;f.Close();}
        };
        busy=true;
        try{f.ShowDialog(this);}finally{busy=false;job.Run.Dispose();job.Stop.Dispose();}
        if(!string.IsNullOrEmpty(job.Warning))MessageBox.Show(job.Warning,"FolderBox");
        if(failure is OperationCanceledException){status.Text="백업 취소   •   .partial 파일이 있으면 이어하기가 가능합니다.";return false;}
        if(failure!=null&&!restore&&job.LogPath!=null){
            MessageBox.Show(failure.Message+"\n\n"+job.Summary+"\n\n로그  "+job.LogPath,"백업 중단",MessageBoxButtons.OK,MessageBoxIcon.Warning);
            status.Text="백업 중단   •   "+job.LogPath;return false;
        }
        if(failure!=null)throw failure;
        return true;
    }
    void ModernBackup(bool resume){
        if(root==null||!Directory.Exists(root)||Vault.Link(root))throw new IOException("원본 폴더를 먼저 선택하세요.");
        string password=protect.Checked?Vault.Password(bpass.Text):null;
        var job=new Job2{WriteLog=true};
        string dest;
        Plan2 plan;
        if(resume){
            using var open=new OpenFileDialog{Filter="중단한 백업|*.fbb.partial"};
            if(open.ShowDialog()!=DialogResult.OK)return;
            dest=open.FileName[..^8];
            using(var partial=new BackupStream(open.FileName,password)){
                plan=partial.Plan;
                if(partial.Protected!=(password!=null))throw new IOException("기존 백업과 암호 설정을 맞추세요.");
            }
            if(!string.Equals(root,plan.Root,StringComparison.OrdinalIgnoreCase))throw new IOException("기존 원본 폴더를 선택하세요. "+plan.Root);
            if(!Yes((plan.Snapshot?"새 VSS 시점 복사본을 사용합니다.\n":"")+"중단 시점의 제외 목록과 압축 설정으로 원본을 다시 확인합니다.\n"+root+"\n저장 위치  "+dest+"\n이어갈까요?"))return;
        }else{
            if(!Settings(job,out long split,out bool incremental))return;
            string parent="";Guid id=Guid.Empty;
            if(incremental){
                using var open=new OpenFileDialog{Title="이전 전체 또는 증분 백업 선택",Filter="FolderBox 2 백업|*.fbb"};
                if(open.ShowDialog()!=DialogResult.OK)return;
                parent=open.FileName;
                using var prior=new BackupStream(parent,password);
                if(prior.Protected!=(password!=null)||!string.Equals(prior.Plan.Root,root,StringComparison.OrdinalIgnoreCase))
                    throw new IOException("이전 백업과 원본 위치 및 암호 설정이 같아야 합니다.");
                id=prior.Id;
            }
            using var save=new SaveFileDialog{FileName=(incremental?"Increment_":"Backup_")+DateTime.Now.ToString("yyyyMMdd_HHmmss"),AddExtension=false,Filter="FolderBox 2 백업|*.fbb",InitialDirectory=incremental?Path.GetDirectoryName(parent):""};
            if(save.ShowDialog()!=DialogResult.OK)return;
            dest=BackupFiles.Normalize(save.FileName,".fbb");
            if(incremental&&!string.Equals(Path.GetDirectoryName(parent),Path.GetDirectoryName(dest),StringComparison.OrdinalIgnoreCase))throw new IOException("이전 백업과 같은 폴더를 선택하세요.");
            if(File.Exists(dest)||File.Exists(dest+".partial")||File.Exists(BackupStream.Segment(dest,2)))throw new IOException("같은 이름의 백업이 있습니다. 다른 이름을 사용하세요.");
            int mode=new[]{-1,3,9,15,0}[backupMode.SelectedIndex-4];
            var exclude=Exclusions(skip.Text);
            if(job.GitPreset)exclude=exclude.Concat(Job2.GitSkip).Distinct(StringComparer.OrdinalIgnoreCase).ToArray();
            plan=new(root,exclude,Split(ext.Text),mode,split,Path.GetFileName(parent),id,job.Buffer<=32?1048576:2097152){
                GroupSmall=job.BundleSmall,Snapshot=job.UseSnapshot
            };
        }
        using var engine=new BackupEngine(job);
        bpass.Clear();
        if(Progress2(job,()=>engine.Create(dest,plan,password,resume),false)){
            status.Text="백업 검증 완료   •   "+Job2.Size(job.Stored)+"   "+dest;
            ShellFiles.RevealBackup(dest);
            MessageBox.Show($"저장 및 검증 완료\n{dest}\n\n{job.Policy}    압축 {job.PackedBlocks:N0}개 / 무압축 {job.RawBlocks:N0}개 블록\n원본  {Job2.Size(job.Total)}    저장  {Job2.Size(job.Stored)}    재사용  {Job2.Size(job.Reused)}"+
                "\n"+job.Summary+"\n로그  "+job.LogPath+
                (plan.Parent.Length>0?"\n이전 백업과 조각을 함께 보관하세요.":"")+(job.Stored>plan.Split&&plan.Split>0?"\n.fbb와 .002 이후 조각을 함께 보관하세요.":""),"FolderBox");
        }
    }
    void ModernRestore(string path){
        string key=null,answer=null;
        if(BackupStream.HasPassword(path)){
            using var f=new Form();Style(f,"백업 잠금 해제",465,222);
            L(f,Path.GetFileName(path),20,8,425,42,12,true);
            var field=T(f,20,60,425,true);field.Hint="백업 암호 4~20자";
            C(f,"암호 보이기",20,96,220).CheckedChanged+=(o,e)=>field.UseSystemPasswordChar=!((CheckBox)o).Checked;
            void Attempt(bool admin){
                using var reg=Registry.CurrentUser.CreateSubKey(@"Software\FolderBox");
                string a=null,p=null;
                if(admin){
                    if((string)reg.GetValue("failed")==DateTime.Today.ToString("yyyyMMdd"))throw new IOException("내일 다시 시도하세요.");
                    a=Answers();if(a==null)return;
                }else p=Vault.Password(field.Text);
                try{using var test=new BackupStream(path,p,a);}
                catch(CryptographicException)when(admin){reg.SetValue("failed",DateTime.Today.ToString("yyyyMMdd"));throw new IOException("복구 실패. 내일 다시 시도하세요.");}
                key=p;answer=a;f.DialogResult=DialogResult.OK;
            }
            B(f,"관리자 문의",20,151,195,()=>Attempt(true));f.AcceptButton=B(f,"잠금 해제",230,151,215,()=>Attempt(false),true);
            if(f.ShowDialog()!=DialogResult.OK)return;
        }
        var parent=Pick("복원 위치 선택");if(parent==null)return;
        var dest=Path.Combine(parent,"Restore_"+Guid.NewGuid().ToString("N")[..10]);
        var job=new Job2();using var engine=new BackupEngine(job);
        if(Progress2(job,()=>engine.Restore(path,key,answer,dest),true)){
            status.Text="검증 및 복원 완료   "+dest;
            Process.Start(new ProcessStartInfo(dest){UseShellExecute=true});
        }
    }
}