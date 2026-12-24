using System.Security.Cryptography;
static class BackupTests
{
    static void Assert(bool value,string what){if(!value)throw new Exception(what);}
    public static void Run(string root){
        const long g=1L<<30;
        foreach(var (size,expected) in new (long,int)[]{(0,9),(g-1,9),(g,6),(10*g-1,6),(10*g,3),(100*g-1,3),(100*g,1),(1024*g,1)})
            Assert(BackupEngine.AutoLevel(size)==expected,"Auto threshold");
        string folder=Directory.CreateDirectory(Path.Combine(root,"대용량")).FullName;
        var empty=Directory.CreateDirectory(Path.Combine(folder,"empty"));
        var sub=Directory.CreateDirectory(Path.Combine(folder,"sub"));
        string file=Path.Combine(sub.FullName,"random.bin");
        var bytes=RandomNumberGenerator.GetBytes(3400000);
        File.WriteAllBytes(file,bytes);
        var txt=Path.Combine(folder,"일지.txt");
        File.WriteAllText(txt,new string('a',900000));
        File.WriteAllText(Path.Combine(folder,"skip.tmp"),"test");
        var plan=new Plan2(folder,[],["tmp"],3,800000,"",Guid.Empty,262144);
        string target=Path.Combine(root,"base.fbb");
        const string pass="암호2345";
        var stop=new Job2();
        stop.Tick=()=>{if(stop.Done>=1250000)stop.Stop.Cancel();};
        try{using var b=new BackupEngine(stop);b.Create(target,plan,pass);throw new Exception("cancel");}catch(OperationCanceledException){}
        Assert(!File.Exists(target)&&File.Exists(target+".partial"),"unfinished");
        bool ready=false;
        using(var paused=new ManualResetEventSlim()){
            var pauseJob=new Job2();pauseJob.Run.Reset();
            var waitTask=Task.Run(()=>{paused.Set();pauseJob.Poll();ready=true;});
            paused.Wait();Assert(!ready,"pause");pauseJob.Run.Set();waitTask.Wait();Assert(ready,"continue");
        }
        using(var partiallyWritten=new FileStream(target+".partial",FileMode.Open,FileAccess.Read))Assert(partiallyWritten.Length<=plan.Split,"limit");
        var resume=new Job2();
        using(var b=new BackupEngine(resume))b.Create(target,plan,pass,true);
        Assert(resume.Reused>0&&File.Exists(target+".002"),"resume split");
        using(var b=new BackupEngine(new()))b.Restore(target,pass,null,target+"-out");
        Assert(File.ReadAllBytes(Path.Combine(target+"-out","sub","random.bin")).SequenceEqual(bytes),"full");
        Assert(!File.Exists(Path.Combine(target+"-out","skip.tmp"))&&Directory.Exists(Path.Combine(target+"-out","empty")),"exclusions");
        Guid id;
        using(var archive=new BackupStream(target,pass))id=archive.Id;
        try{using var bad=new BackupStream(target,"abcd");throw new Exception("wrong key accepted");}catch(CryptographicException){}
        File.Delete(txt);bytes[500000]^=5;File.WriteAllBytes(file,bytes);
        File.WriteAllText(Path.Combine(folder,"new.txt"),"new");
        string inc=Path.Combine(root,"inc.fbb");
        var diff=new Job2();
        using(var b=new BackupEngine(diff))b.Create(inc,plan with{ParentId=id,Parent=Path.GetFileName(target),Mode=-1},pass);
        Assert(diff.Reused>3000000&&diff.Stored<400000,"incremental");
        using(var b=new BackupEngine(new()))b.Restore(inc,null,Environment.GetEnvironmentVariable("BOX_ANSWER"),inc+"-out");
        Assert(!File.Exists(Path.Combine(inc+"-out","일지.txt"))&&File.ReadAllBytes(Path.Combine(inc+"-out","sub","random.bin")).SequenceEqual(bytes),"incremental restore");
        File.Move(target+".002",target+".missing");
        try{using var b=new BackupEngine(new());b.Restore(inc,pass,null,inc+"-bad");throw new Exception("missing part");}catch(InvalidDataException){}
        File.Move(target+".missing",target+".002");
        using(var x=File.OpenWrite(target+".002")){x.Position=100;x.Write(new byte[20]);}
        try{using var b=new BackupEngine(new());b.Restore(target,pass,null,target+"-bad");throw new Exception("tamper");}catch(IOException ex)when(ex.InnerException is InvalidDataException&&ex.Message.Contains("2번")){}
        File.WriteAllText(txt,new string('b',500000));
        foreach(int level in new[]{0,9,15,-1}){
            var plain=Path.Combine(root,"plain"+level+".fbb");
            var auto=new Job2();
            using(var b=new BackupEngine(auto))b.Create(plain,plan with{Mode=level,Split=0},null);
            Assert(auto.Total==3900003,"Excluded data counted");
            if(level==-1)Assert(auto.PackedBlocks>0&&auto.RawBlocks>0&&auto.Policy.Contains("ZSTD 9"),"Adaptive compression");
            using(var b=new BackupEngine(new()))b.Restore(plain,null,null,plain+"-out");
            Assert(File.ReadAllBytes(Path.Combine(plain+"-out","sub","random.bin")).SequenceEqual(bytes),"raw block restore");
            Assert(File.ReadAllText(Path.Combine(plain+"-out","일지.txt"))==File.ReadAllText(txt),"plain");
        }
        SafetyTests(root);
        Console.WriteLine($"v2 PASS  source {diff.Total} reused {diff.Reused} stored {diff.Stored}");
    }
    static void SafetyTests(string root){
        string repo=Directory.CreateDirectory(Path.Combine(root,"sampleRepo")).FullName;
        foreach(var d in new[]{".git","obj","dist","src"})Directory.CreateDirectory(Path.Combine(repo,d));
        File.WriteAllText(Path.Combine(repo,".git","HEAD"),"ref: refs/heads/main");
        File.WriteAllText(Path.Combine(repo,"obj","cache"),"ignore");
        File.WriteAllText(Path.Combine(repo,"dist","keep"),"release");
        for(int i=0;i<600;i++)File.WriteAllText(Path.Combine(repo,"src",$"테스트{i}.cs"),"class Foo { } // "+i);
        string first=Path.Combine(repo,"src","테스트0.cs");
        var plan=new Plan2(repo,Job2.GitSkip,[],-1,0,"",Guid.Empty,1048576){GroupSmall=true};
        var archive=Path.Combine(root,"repo.fbb");
        var failed=new Job2();
        using(var locked=new FileStream(first,FileMode.Open,FileAccess.Read,FileShare.None)){
            try{using var b=new BackupEngine(failed);b.Create(archive,plan,null);throw new Exception("Access should fail");}catch(IOException){}
        }
        Assert(failed.Retries==3&&failed.Failed==1&&!File.Exists(archive+".partial"),"preflight retry");
        var job=new Job2{AfterWrite=()=>File.WriteAllText(first,"새 내용")};
        job.Confirm=message=>job.Count==602&&job.SkippedFolders==1&&job.Free>0;
        using(var b=new BackupEngine(job))b.Create(archive,plan,null);
        Assert(job.Bundled==602&&job.Groups==2&&job.Changed==1,"small group");
        using(var b=new BackupEngine(new()))b.Restore(archive,null,null,archive+".out");
        Assert(File.ReadAllText(Path.Combine(archive+".out","src","테스트0.cs"))=="새 내용","changed file");
        Assert(!Directory.Exists(Path.Combine(archive+".out","obj"))&&File.Exists(Path.Combine(archive+".out",".git","HEAD"))&&File.Exists(Path.Combine(archive+".out","dist","keep")),"preset");
        var fresh=Path.Combine(root,"small.fbb");
        using(var b=new BackupEngine(new()))b.Create(fresh,plan,null);
        using var previous=new BackupStream(fresh,null);
        var inc=Path.Combine(root,"small-diff.fbb");var delta=new Job2();
        using(var b=new BackupEngine(delta))b.Create(inc,plan with{Parent="small.fbb",ParentId=previous.Id},null);
        Assert(delta.Reused==delta.Total,"reuse groups");
        using(var b=new BackupEngine(new()))b.Restore(inc,null,null,inc+".out");
        Assert(File.ReadAllText(Path.Combine(inc+".out","src","테스트599.cs"))=="class Foo { } // 599","nested group");
        var interrupted=Path.Combine(root,"cancel.fbb");
        var stop=new Job2();stop.Tick=()=>{if(stop.Groups>0)stop.Stop.Cancel();};
        try{using var b=new BackupEngine(stop);b.Create(interrupted,plan,"pass");throw new Exception("missing cancel");}catch(OperationCanceledException){}
        using(var b=new BackupEngine(new()))b.Create(interrupted,plan,"pass",true);
        using(var b=new BackupEngine(new()))b.Restore(interrupted,"pass",null,interrupted+".out");
        Assert(Directory.GetFiles(Path.Combine(interrupted+".out","src")).Length==600,"resume small");
        var invalid=Path.Combine(root,"invalid.fbb");
        try{
            using var b=new BackupEngine(new(){AfterWrite=()=>File.WriteAllText(Path.Combine(repo,"newfile"),"extra")});
            b.Create(invalid,plan,null);throw new Exception("missing structure detection");
        }catch(IOException){}
        Assert(!File.Exists(invalid),"invalid published");
        Console.WriteLine($"v2.1 PASS  groups {job.Groups} files {job.Bundled}, changed {job.Changed}, retries {failed.Retries}");
    }
}