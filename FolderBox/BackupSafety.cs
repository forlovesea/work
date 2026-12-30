using System.Diagnostics;
using System.Security.Principal;
using System.Text;
using System.Runtime.InteropServices;
using System.Text.Json.Serialization;

sealed partial class Job2
{
    public bool GitPreset, UseSnapshot, WriteLog, BundleSmall;
    public long SkippedFiles,SkippedFolders,Links,Failed,Retries,Changed,Bundled,Groups,Free=-1,Required;
    public string LogPath,Warning="";
    public long GitLocks,Succeeded;
    public Func<string,bool> Confirm;
    public Action AfterWrite;
    public static readonly string[] GitSkip=["obj","testbin","__pycache__",".pytest_cache",".vs"];
    readonly object logGate=new();
    public void Log(string line){lock(logGate)WriteLine(line);}
    void WriteLine(string line){
        if(LogPath==null)return;
        try{File.AppendAllText(LogPath,$"{DateTime.Now:yyyy-MM-dd HH:mm:ss}  {line}\r\n",Encoding.UTF8);}
        catch(Exception){Warning="로그 기록 실패";LogPath=null;}
    }
    public string Summary=>$"성공 {Succeeded:N0}파일  ·  실패 {Failed:N0}건  ·  제외 {SkippedFiles:N0}파일 / {SkippedFolders:N0}폴더  ·  링크 {Links:N0}개\n재시도 {Retries:N0}회  ·  변경 재처리 {Changed:N0}개  ·  작은 파일 {Bundled:N0}개 → {Groups:N0}묶음";
    public void StartLog(){
        if(!WriteLog)return;
        try{
            string baseDir=Directory.CreateDirectory(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"FolderBox","Logs")).FullName;
            LogPath=Path.Combine(baseDir,$"Backup_{DateTime.Now:yyyyMMdd_HHmmss}_{Guid.NewGuid():N}.log");
            Log("FolderBox 2.1  백업 시작");
        }catch(Exception){Warning="로그 폴더 생성 실패";LogPath=null;}
    }
    public T Retry<T>(Func<T> operation,string name){
        for(int attempt=0;;attempt++){
            Poll();
            try{return operation();}
            catch(Exception ex)when(ex is IOException or UnauthorizedAccessException){
                if(attempt>=3){Interlocked.Increment(ref Failed);Log("실패  "+name+"  "+ex.Message);throw;}
                Interlocked.Increment(ref Retries);Log($"재시도 {attempt+1}/3  {name}  {ex.Message}");
                if(Stop.Token.WaitHandle.WaitOne(250<<attempt))Stop.Token.ThrowIfCancellationRequested();
            }
        }
    }
}

// One client-accessible snapshot of the selected local volume; never enumerate or remove other snapshots.
sealed class BackupSnapshot:IDisposable
{
    dynamic services;
    string objectPath;
    readonly Job2 job;
    public string Root{get;private set;}
    public BackupSnapshot(string root,Job2 job){
        this.job=job;
        if(!new WindowsPrincipal(WindowsIdentity.GetCurrent()).IsInRole(WindowsBuiltInRole.Administrator))
            throw new IOException("VSS는 관리자 권한이 필요합니다. 관리자 권한으로 실행하거나 VSS 선택을 해제하세요.");
        string volume=Path.GetPathRoot(root);
        if(volume.Length!=3||new DriveInfo(volume).DriveType!=DriveType.Fixed||new DriveInfo(volume).DriveFormat!="NTFS")
            throw new IOException("VSS는 로컬 NTFS 고정 드라이브에만 사용할 수 있습니다.");
        for(var d=new DirectoryInfo(root);d.Parent!=null;d=d.Parent)
            if(d.Attributes.HasFlag(FileAttributes.ReparsePoint))throw new IOException("VSS 원본 경로에 연결 지점이 있습니다.");
        try{
            dynamic locator=Activator.CreateInstance(Type.GetTypeFromProgID("WbemScripting.SWbemLocator",true));
            services=locator.ConnectServer(".",@"root\cimv2");
            dynamic cls=services.Get("Win32_ShadowCopy");
            dynamic args=cls.Methods_.Item("Create").InParameters.SpawnInstance_();
            args.Properties_.Item("Volume").Value=volume;
            args.Properties_.Item("Context").Value="ClientAccessible";
            dynamic result=services.ExecMethod("Win32_ShadowCopy","Create",args);
            int code=Convert.ToInt32(result.Properties_.Item("ReturnValue").Value);
            if(code!=0)throw new IOException("VSS 생성 실패  "+code);
            Guid id=Guid.Parse((string)result.Properties_.Item("ShadowID").Value);
            objectPath="Win32_ShadowCopy.ID=\""+id.ToString("B")+"\"";
            job.Log("VSS 생성  "+id);
            string device=services.Get(objectPath).Properties_.Item("DeviceObject").Value;
            if(!device.StartsWith(@"\\?\GLOBALROOT\Device\HarddiskVolumeShadowCopy",StringComparison.OrdinalIgnoreCase))throw new IOException("VSS 경로 확인 실패");
            Root=Path.Combine(device+@"\",root[volume.Length..]);
            if(!Directory.Exists(Root))throw new IOException("VSS 원본을 찾을 수 없습니다.");
        }catch(Exception ex){Dispose();throw new IOException("스냅샷을 만들 수 없어 중단했습니다. "+ex.Message,ex);}
    }
    public void Dispose(){
        if(objectPath==null)return;
        try{services.Delete(objectPath);job.Log("작업용 VSS 정리 완료");objectPath=null;}
        catch(Exception e){job.Warning="작업용 VSS 정리 실패  "+objectPath;job.Log(job.Warning+"  "+e.Message);}
    }
}

sealed partial class BackupEngine
{
    string readRoot;
    readonly List<Item2> inventory=new();
    static bool Io(Exception ex)=>ex is IOException or UnauthorizedAccessException;
    string Physical(Item2 item)=>Path.Combine(readRoot,item.Name);
    FileStream OpenInput(string path)=>job.Retry(()=>{
        if(Vault.Link(path))throw new IOException("연결 항목으로 변경되었습니다.");
        return new FileStream(path,FileMode.Open,FileAccess.Read,FileShare.Read,4096,FileOptions.SequentialScan);
    },path);
    void Inventory(Plan2 plan,bool first,Action<Item2> visit){
        var skip=new HashSet<string>(plan.Skip,StringComparer.OrdinalIgnoreCase);
        var types=plan.Ext.Select(x=>"."+x.TrimStart('*','.')).ToArray();
        void Walk(string relative){
            job.Poll();
            var dir=new DirectoryInfo(Path.Combine(readRoot,relative));
            FileSystemInfo[] entries;
            try{entries=job.Retry(()=>dir.GetFileSystemInfos(),dir.FullName);}
            catch(Exception e)when(Io(e)){if(first)return;throw;}
            foreach(var e in entries){
                job.Poll();
                var rel=relative.Length==0?e.Name:Path.Combine(relative,e.Name);
                if((e.Attributes&FileAttributes.ReparsePoint)!=0){if(first)job.Links++;continue;}
                bool folder=e is DirectoryInfo;
                if(folder&&(skip.Contains(e.Name)||skip.Contains(Path.Combine(plan.Root,rel)))){if(first)job.SkippedFolders++;continue;}
                if(!folder&&types.Any(x=>e.Name.EndsWith(x,StringComparison.OrdinalIgnoreCase))){if(first)job.SkippedFiles++;continue;}
                if(first&&!folder&&e.Name.EndsWith(".lock",StringComparison.OrdinalIgnoreCase)&&
                   (rel.StartsWith(@".git\",StringComparison.OrdinalIgnoreCase)||rel.Contains(@"\.git\",StringComparison.OrdinalIgnoreCase))&&
                   !e.Name.StartsWith("copilot-",StringComparison.OrdinalIgnoreCase)&&!e.Name.StartsWith("tgrep-",StringComparison.OrdinalIgnoreCase)){
                    job.GitLocks++;job.Log("Git 잠금 파일 확인  "+rel);
                }
                visit(new Item2(rel,folder?0:((FileInfo)e).Length,e.LastWriteTimeUtc.Ticks,folder));
                if(folder)Walk(rel);
            }
        }
        Walk("");
    }
    internal static long FreeAt(string dest){
        if(!GetDiskFreeSpaceEx(Path.GetDirectoryName(dest),out ulong free,out _,out _))throw new IOException("저장 공간을 확인할 수 없습니다.",new System.ComponentModel.Win32Exception());
        return (long)Math.Min(free,(ulong)long.MaxValue);
    }
    [DllImport("kernel32.dll",CharSet=CharSet.Unicode,SetLastError=true)]
    static extern bool GetDiskFreeSpaceEx(string path,out ulong available,out ulong total,out ulong free);
    void Preflight(string dest,Plan2 plan,bool resume){
        job.Stage="파일 접근 및 용량 검사";
        job.Current="";
        var elapsed=Stopwatch.StartNew();
        var batch=new List<Item2>(256);
        var opts=new ParallelOptions{MaxDegreeOfParallelism=Math.Clamp(job.Workers*2,1,6),CancellationToken=job.Stop.Token};
        void Inspect(){
            if(batch.Count==0)return;
            Parallel.ForEach(batch,opts,item=>{
                job.Current=item.Name;
                try{
                    var path=Physical(item);
                    using var handle=job.Retry(()=>File.OpenHandle(path,FileMode.Open,FileAccess.Read,FileShare.Read,FileOptions.SequentialScan),path);
                }catch(Exception e)when(Io(e)){}
                Interlocked.Increment(ref job.Count);
                Interlocked.Add(ref job.Total,item.Length);
            });
            batch.Clear();
        }
        Inventory(plan,true,item=>{
            inventory.Add(item);
            if(item.Directory)return;
            batch.Add(item);
            if(batch.Count==256)Inspect();
        });
        Inspect();
        if(job.Failed!=0)throw new IOException($"접근할 수 없는 항목 {job.Failed}개가 있습니다. 파일을 닫고 다시 시도하세요.");
        if(job.Count==0)throw new IOException("백업할 파일이 없습니다.");
        job.Free=FreeAt(dest);
        job.Required=checked(job.Total+inventory.Sum(x=>512L+x.Name.Length*6L)+(job.Total/plan.Block+job.Count)*128+67108864);
        if(job.Free<67108864)throw new IOException("저장 위치의 여유 공간이 64MiB 미만입니다.");
        if(Path.GetPathRoot(dest).Length==3&&new DriveInfo(Path.GetPathRoot(dest)).DriveFormat=="FAT32"&&
           (plan.Split>=4294967296L||plan.Split==0&&job.Required>=4294967296L))throw new IOException("FAT32에서는 3,900 MiB 이하로 분할하세요.");
        double rate=Math.Min(job.Rate>0?job.Rate:25,25)*1048576d;
        var minutes=Math.Max(1,Math.Ceiling((job.Total/rate+job.Count*0.001+elapsed.Elapsed.TotalSeconds)/60));
        string summary=$"대상 {job.Count:N0}개  ·  {Job2.Size(job.Total)}\n저장 위치 여유 {Job2.Size(job.Free)}  ·  압축 전 기준 필요량 약 {Job2.Size(job.Required)}\n예상 작업 시간 약 {minutes:N0}분 (기준 속도 추정, 이전 백업 검사 제외)\n제외 {job.SkippedFiles:N0}파일 / {job.SkippedFolders:N0}폴더  ·  링크 {job.Links:N0}개";
        if(job.GitLocks>0)summary+=$"\n\nGit 잠금 파일 {job.GitLocks}개가 있습니다. Git 작업 중이면 취소한 뒤 작업이 끝나면 다시 실행하세요.";
        if(job.Free<job.Required)summary+="\n\n여유 공간이 압축 전 예상량보다 적습니다. 압축률이 낮으면 중단될 수 있습니다.";
        job.Log(summary);
        if(job.Confirm!=null&&!job.Confirm(summary+"\n\n백업을 시작할까요?"))throw new OperationCanceledException();
        job.Poll();
    }
    List<Item2> Changes(Plan2 plan,Dictionary<string,Item2> snapshot){
        job.Stage="원본 변경 확인";
        var changed=new List<Item2>();
        int count=0;
        Inventory(plan,false,current=>{
            count++;
            if(!snapshot.TryGetValue(current.Name,out var before)||current.Directory!=before.Directory)
                throw new IOException("폴더 구성이 변경되었습니다. 새 백업을 시작하세요. "+current.Name);
            if(!current.Directory&&current!=before)changed.Add(current);
        });
        if(count!=snapshot.Count)throw new IOException("원본에서 삭제된 항목이 있습니다. 새 백업을 시작하세요.");
        return changed;
    }
}