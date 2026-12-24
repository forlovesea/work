using System.Diagnostics;
using System.Security.Cryptography;
using System.Text.Json;
using ZstdSharp;

record Item2(string Name,long Length,long Modified,bool Directory);
sealed partial class Job2
{
    public readonly CancellationTokenSource Stop=new();
    public readonly ManualResetEventSlim Run=new(true);
    public volatile string Stage="목록 확인",Current="";
    public long Total,Done,Stored,Files,Count,Reused,PackedBlocks,RawBlocks;
    public volatile string Policy="";
    public int Workers=2,Buffer=128,Rate;
    public readonly Stopwatch Clock=new();
    public Action Tick;
    long bytesAtStart;
    readonly Stopwatch throttle=new();
    public void Poll(){
        Tick?.Invoke();
        Stop.Token.ThrowIfCancellationRequested();Run.Wait(Stop.Token);
    }
    public void ResetRate(){throttle.Reset();bytesAtStart=0;}
    public void Advance(long n){
        Done+=n;
        if(Rate<=0)return;
        if(!throttle.IsRunning){throttle.Start();bytesAtStart=Done-n;}
        long wait=(Done-bytesAtStart)*1000/(Rate*1048576L)-throttle.ElapsedMilliseconds;
        if(wait>0&&Stop.Token.WaitHandle.WaitOne((int)Math.Min(wait,60000)))Stop.Token.ThrowIfCancellationRequested();
    }
    public static string Size(long n)=>n>=1L<<30?$"{n/1073741824d:N2} GiB":n>=1048576?$"{n/1048576d:N1} MiB":$"{n/1024d:N1} KiB";
}

sealed partial class BackupEngine:IDisposable
{
    readonly Job2 job;
    readonly Dictionary<string,Location2> inherited=new(StringComparer.Ordinal);
    readonly List<BackupStream> parents=new();
    readonly Decompressor decoder=new();
    static readonly HashSet<string> Compressed=new(".mp4 .mkv .jpg .jpeg .png .7z .gz .zip .rar .zst .webp .mp3 .aac .flac .mov .avi .fbb .folderbox .docx .pptx .xlsx".Split(' '),StringComparer.OrdinalIgnoreCase);
    public BackupEngine(Job2 job){this.job=job;}
    static InvalidDataException Bad()=>new("백업 파일 또는 이전 백업의 내용이 일치하지 않습니다.");
    static string Safe(string root,string name){
        if(string.IsNullOrWhiteSpace(name)||Path.IsPathRooted(name)||name.Split('\\','/').Any(x=>x.Length==0||x.TrimEnd(' ','.')!=x||x.IndexOfAny(Path.GetInvalidFileNameChars())>=0))throw Bad();
        var full=Path.GetFullPath(Path.Combine(root,name));
        if(!full.StartsWith(Path.EndsInDirectorySeparator(root)?root:root+Path.DirectorySeparatorChar,StringComparison.OrdinalIgnoreCase))throw Bad();
        return full;
    }
    internal static int AutoLevel(long bytes){
        const long GiB=1L<<30;
        return bytes<GiB?9:bytes<10*GiB?6:bytes<100*GiB?3:1;
    }
    // Probe the start, middle and end of each block already in RAM. No second file read.
    internal static bool WorthPacking(byte[] data,bool prepacked,Compressor probe){
        if(data.Length<64)return false;
        if(data.Length<131072)return !prepacked;
        const int sample=16384;
        int saved=0;
        for(int k=0;k<3;k++){
            int offset=(data.Length-sample)*k/2;
            saved+=sample-probe.Wrap(data.AsSpan(offset,sample)).Length;
            if(saved>=sample*3/100)return true;
        }
        return false;
    }
    static byte[] Pack(byte[] input,int level,Compressor codec,byte[] hash){
        if(level>0){
            var z=codec.Wrap(input);
            if(z.Length<input.Length)return [..hash,..BitConverter.GetBytes(input.Length),1,..z];
        }
        return [..hash,..BitConverter.GetBytes(input.Length),0,..input];
    }
    byte[] Unpack(byte[] data){
        if(data.Length<38)throw Bad();
        int n=BitConverter.ToInt32(data,32);
        if(n<=0||n>BackupStream.Limit)throw Bad();
        byte[] plain;
        if(data[36]==0)plain=data[37..];
        else if(data[36]==1){
            plain=new byte[n];
            if(decoder.Unwrap(data.AsSpan(37),plain)!=n)throw Bad();
        }else throw Bad();
        if(plain.Length!=n||!SHA256.HashData(plain).AsSpan().SequenceEqual(data.AsSpan(0,32)))throw Bad();
        return plain;
    }
    void LoadParents(BackupStream child,string password,string answer){
        if(child.Plan.Parent.Length==0)return;
        if(parents.Count>=128||Path.GetFileName(child.Plan.Parent)!=child.Plan.Parent)throw Bad();
        var path=Safe(Path.GetDirectoryName(child.PathName),child.Plan.Parent);
        if(!File.Exists(path))throw new IOException("필요한 이전 백업이 없습니다. "+path);
        var parent=new BackupStream(path,password,answer);
        parents.Add(parent);
        if(parent.Id!=child.Plan.ParentId||child.Protected!=parent.Protected||parent.Id==child.Id)throw Bad();
        LoadParents(parent,password,answer);
        job.Stage="이전 백업 확인";job.Current=Path.GetFileName(path);
        Scan(parent,null,true);
    }
    void Scan(BackupStream src,string target,bool index){
        long remaining=0;
        var restored=target!=null?new HashSet<string>(StringComparer.Ordinal):null;
        string path=null;
        Item2 meta=null;
        FileStream output=null;
        void Finish(){
            if(remaining!=0)throw Bad();
            if(output!=null){
                output.Dispose();output=null;
                File.SetLastWriteTimeUtc(path,new DateTime(meta.Modified,DateTimeKind.Utc));
            }
        }
        try{
            while(!src.Finished){
                job.Poll();
                var r=src.Read()??throw Bad();
                switch(r.Type){
                    case 5:
                    case 6:
                        Finish();ReadGroup(r,target,index,restored);break;
                    case 7:
                    case 2:
                        Finish();
                        meta=JsonSerializer.Deserialize<Item2>(r.Data)??throw Bad();
                        if(r.Type==7&&meta.Directory)throw Bad();
                        if(meta.Length<0||meta.Directory&&meta.Length!=0)throw Bad();
                        remaining=meta.Length;
                        if(!index)job.Current=meta.Name;
                        if(target!=null){
                            path=Safe(target,meta.Name);
                            if(meta.Directory)Directory.CreateDirectory(path);
                            else{
                                Directory.CreateDirectory(Path.GetDirectoryName(path));
                                if(r.Type==7){
                                    if(!restored.Contains(meta.Name)||Vault.Link(path))throw Bad();
                                    // Revisions are confined to files created by this restoration.
                                    File.Delete(path);
                                }
                                output=new FileStream(path,FileMode.CreateNew,FileAccess.Write,FileShare.None,65536);
                                restored.Add(meta.Name);
                            }
                        }
                        break;
                    case 3:
                    case 4:
                        if(remaining<=0||r.Data.Length<36)throw Bad();
                        var hash=Convert.ToHexString(r.Data,0,32);
                        var len=BitConverter.ToInt32(r.Data,32);
                        if(len<=0||len>BackupStream.Limit||remaining<len)throw Bad();
                        remaining-=len;
                        if(r.Type==3){
                            if(index)inherited[hash]=r.Location;
                            else{
                                var plain=Unpack(r.Data);output?.Write(plain);
                                if(r.Data[36]==1)job.PackedBlocks++;else job.RawBlocks++;
                            }
                        }else{
                            if(!inherited.TryGetValue(hash,out var loc))throw Bad();
                            if(!index){
                                var block=loc.Archive.Fetch(loc);
                                if(block.Type!=3||!r.Data.AsSpan().SequenceEqual(block.Data.AsSpan(0,36)))throw Bad();
                                var plain=Unpack(block.Data);output?.Write(plain);
                            }
                        }
                        if(!index)job.Advance(len);
                        break;
                    case 9:Finish();break;
                    default:throw Bad();
                }
            }
        }finally{output?.Dispose();}
    }
    public void Restore(string path,string password,string answer,string dir){
        using var input=new BackupStream(path,password,answer);
        LoadParents(input,password,answer);
        if(Directory.Exists(dir)||File.Exists(dir))throw new IOException("이미 존재하는 복원 경로입니다.");
        job.Stage="복원 및 검증";job.Clock.Start();
        var stage=Path.Combine(Path.GetDirectoryName(dir),"Restore-"+Guid.NewGuid().ToString("N")+".partial");
        Directory.CreateDirectory(stage);
        try{
            Scan(input,stage,false);
            Directory.Move(stage,dir);
        }catch(Exception ex){throw new IOException(ex.Message+"\n미완료 복원 위치  "+stage,ex);}
    }
    static void Match(BackupStream dest,byte type,byte[] data){
        var old=dest.Read();
        if(old==null&&dest.Writing){dest.Write(type,data);return;}
        if(old==null||old.Type!=type||!old.Data.SequenceEqual(data)){
            if(type==2&&old?.Type==2){
                var before=JsonSerializer.Deserialize<Item2>(old.Data);
                var now=JsonSerializer.Deserialize<Item2>(data);
                // Directory timestamps may lag in Windows enumeration. File records and hashes are matched separately.
                if(before is {Directory:true,Length:0}&&now is {Directory:true,Length:0}&&before.Name==now.Name)return;
            }
            throw new IOException("이전 작업 이후 원본이 바뀌었습니다. 새 이름으로 전체 백업을 시작하세요.");}
    }
    public void Create(string dest,Plan2 plan,string password,bool resume=false){
        job.StartLog();
        try{
            job.Stage="원본 준비";
            using var snapshot=plan.Snapshot?new BackupSnapshot(plan.Root,job):null;
            readRoot=snapshot?.Root??plan.Root;
            CreateCore(dest,plan,password,resume);
            job.Succeeded=job.Files;job.Log("저장 및 무결성 검증 완료  "+Job2.Size(job.Stored));
        }catch(OperationCanceledException){job.Log("사용자 중단");throw;}
        catch(Exception ex){
            if(job.Failed==0)job.Failed=1;
            job.Log("백업 중단  "+job.Current+"  "+ex.Message);throw;
        }finally{job.Log(job.Summary);}
    }
    void CreateCore(string dest,Plan2 plan,string password,bool resume){
        string relative=Path.GetRelativePath(plan.Root,dest);
        if(!Path.IsPathRooted(relative)&&!relative.StartsWith(".."+Path.DirectorySeparatorChar))throw new IOException("원본 폴더 밖에 백업을 저장하세요.");
        if(plan.Mode is not (-1 or 0 or 3 or 9 or 15))throw Bad();
        if(plan.Block<65536||plan.Block>BackupStream.Limit||plan.Split>0&&plan.Split<plan.Block+65536L)throw Bad();
        Preflight(dest,plan,resume);
        if(!resume&&File.Exists(BackupStream.Segment(dest,2)))throw new IOException("기존 조각 파일이 있습니다.");
        using(var destStream=new BackupStream(dest,password,null,plan,resume)){
            LoadParents(destStream,password,null);
            bool automatic=plan.Mode==-1;
            int baseLevel=automatic?AutoLevel(job.Total):plan.Mode;
            job.Policy=automatic?$"자동 · ZSTD {baseLevel} / 무압축":baseLevel==0?"무압축":$"ZSTD {baseLevel}";
            job.Stage=(resume?"이어서 백업":"백업 중")+"   "+job.Policy;
            job.Clock.Start();
            int workers=Math.Clamp(Math.Min(job.Workers,job.Buffer/(plan.Block/1048576+1)/4),1,8);
            var codecs=new Compressor[workers];
            var probes=new Compressor[workers];
            try{
                var states=new Dictionary<string,Item2>(StringComparer.Ordinal);
                using var group=new Bundle();
                void FlushGroup()=>SaveGroup(destStream,group,baseLevel,ref codecs[0]);
                void WriteOne(Item2 pending,bool revision){
                    job.Poll();
                    string path=Physical(pending);
                    job.Current=pending.Name;
                    if(pending.Directory){
                        Match(destStream,2,JsonSerializer.SerializeToUtf8Bytes(pending));states[pending.Name]=pending;return;
                    }
                    FileStream input=OpenInput(path);
                    try{
                    var item=pending with {Length=input.Length,Modified=File.GetLastWriteTimeUtc(path).Ticks};
                    if(item!=pending||revision){
                        job.Changed++;job.Log("변경 재처리  "+item.Name);
                        if(!revision)job.Total+=item.Length-pending.Length;
                    }
                    states[item.Name]=item;
                    if(!revision&&plan.GroupSmall&&item.Length<=16384){
                        if(!group.Fits(item,plan.Block))FlushGroup();
                        if(group.Fits(item,plan.Block)){
                            group.Add(item,ReadBlock(ref input,path,(int)item.Length,item));
                            job.Files++;return;
                        }
                    }
                    Match(destStream,revision?(byte)7:(byte)2,JsonSerializer.SerializeToUtf8Bytes(item));
                    bool prepacked=automatic&&Compressed.Contains(Path.GetExtension(path));
                    while(input.Position<input.Length){
                        job.Poll();
                        int batch=(int)Math.Min(workers,(input.Length-input.Position+plan.Block-1)/plan.Block);
                        var raw=new byte[batch][];var hashes=new byte[batch][];
                        for(int i=0;i<batch;i++){
                            raw[i]=ReadBlock(ref input,path,(int)Math.Min(plan.Block,input.Length-input.Position),item);
                            hashes[i]=SHA256.HashData(raw[i]);
                        }
                        var results=new byte[batch][];
                        void Compress(int i){
                            if(inherited.ContainsKey(Convert.ToHexString(hashes[i]))){
                                results[i]=[..hashes[i],..BitConverter.GetBytes(raw[i].Length)];return;
                            }
                            int level=baseLevel;
                            if(automatic&&!WorthPacking(raw[i],prepacked,probes[i]??=new Compressor(1)))level=0;
                            if(level!=0)codecs[i]??=new Compressor(level);
                            results[i]=Pack(raw[i],level,codecs[i],hashes[i]);
                        }
                        if(destStream.Writing&&batch>1)Parallel.For(0,batch,new ParallelOptions{MaxDegreeOfParallelism=workers},Compress);
                        for(int i=0;i<batch;i++){
                            job.Poll();
                            var old=destStream.Read();
                            if(old!=null){
                                if(old.Type is not (3 or 4)||old.Data.Length<36||!hashes[i].AsSpan().SequenceEqual(old.Data.AsSpan(0,32))||BitConverter.ToInt32(old.Data,32)!=raw[i].Length)throw new IOException("중단 이후 파일이 변경되었습니다. 새 백업을 시작하세요.");
                                job.Reused+=raw[i].Length;
                            }else{
                                if(results[i]==null)Compress(i);
                                bool reference=results[i].Length==36;
                                if(reference)job.Reused+=raw[i].Length;
                                destStream.Write(reference?(byte)4:(byte)3,results[i]);
                            }
                            job.Advance(raw[i].Length);job.Stored=destStream.Bytes;
                        }
                    }
                    if(!revision)job.Files++;
                    }finally{input?.Dispose();}
                }
                foreach(var entry in inventory)WriteOne(entry,false);
                FlushGroup();
                job.AfterWrite?.Invoke();
                if(!plan.Snapshot){
                    for(int pass=0;;pass++){
                        var differences=Changes(plan,states);
                        if(differences.Count==0)break;
                        if(pass>=2||resume)throw new IOException("계속 변경되는 파일이 있습니다. 작업을 멈추고 새 백업을 시작하세요. "+differences[0].Name);
                        job.Stage="변경 파일 재처리";
                        foreach(var updated in differences){
                            job.Total+=updated.Length-states[updated.Name].Length;
                            WriteOne(updated,true);
                        }
                    }
                }
                Match(destStream,9,[]);
                job.Stored=destStream.Bytes;
            }finally{foreach(var codec in codecs)codec?.Dispose();foreach(var probe in probes)probe?.Dispose();}
        }
        job.Stage="저장 결과 검증";job.Done=0;job.ResetRate();job.Clock.Restart();
        using(var check=new BackupStream(dest,password,null,null,false,true))Scan(check,null,false);
        File.Move(dest+".partial",dest);
    }
    public void Dispose(){foreach(var s in parents)s.Dispose();decoder.Dispose();}
}