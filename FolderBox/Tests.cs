using System.Security.Cryptography;
static class Tests{
 public static void Run(){
 var root=Directory.CreateTempSubdirectory("BoxTests").FullName;
 try{
 Box.TestExclusions();
 string sub=Directory.CreateDirectory(Path.Combine(root,"하위")).FullName;
 Directory.CreateDirectory(Path.Combine(sub,"nested"));Box.TestTree(root);Directory.Delete(Path.Combine(sub,"nested"));
 string childFile=Path.Combine(sub,"sample.txt");
 File.WriteAllText(childFile,"data");
 Vault.Lock(root,"main-key");
 if(!File.Exists(childFile)||File.Exists(Path.Combine(sub,Vault.Marker)))throw new Exception("Child affected");
 Vault.Lock(sub,"child-key");
 using(var parent=File.OpenRead(Path.Combine(root,Vault.Marker)))
 using(var child=File.OpenRead(Path.Combine(sub,Vault.Marker)))
 using(var data=Vault.Temp()){
 Vault.Crypt(parent,data,"main-key",false);Vault.Restore(data,root);
 if(File.Exists(childFile))throw new Exception("Child unlocked");
 try{Vault.Crypt(child,data,"main-key",false);throw new Exception("Wrong key accepted");}catch(CryptographicException){}
 data.SetLength(0);Vault.Crypt(child,data,"child-key",false);Vault.Restore(data,sub);
 if(File.ReadAllText(childFile)!="data")throw new Exception("Restore failed");}
 File.Delete(Path.Combine(root,Vault.Marker));File.Delete(Path.Combine(sub,Vault.Marker));File.Delete(childFile);
 if(!ExplorerWindows.Matches(sub+"\\",[sub],false)
 ||!ExplorerWindows.Matches(sub,[root],true)
 ||ExplorerWindows.Matches(sub,[root],false)
 ||ExplorerWindows.Matches(sub+"2",[sub],true)
 ||ExplorerWindows.Matches(root,[sub],true))throw new Exception("Explorer match error");
 var f=Path.Combine(root,"한글.txt");var bytes=RandomNumberGenerator.GetBytes(1200000);
 File.WriteAllBytes(f,bytes);File.WriteAllText(Path.Combine(sub,"test.log"),"skip");
 File.WriteAllText(Path.Combine(sub,"keep"),"yes");
 string pw=" 테스트🔑!";
 try{Vault.Lock(root,"abc");throw new Exception("Invalid password accepted");}catch(Exception e)when(e.Message.Contains("4~20")){}
 if(!File.Exists(f)||File.Exists(Path.Combine(root,Vault.Marker)))throw new Exception("Original lost");
 var progress=new List<int>();
 try{
 Vault.Lock(root,pw,(value,stage)=>{if(value>=50)throw new OperationCanceledException();});
 throw new Exception("Failure not propagated");
 }catch(OperationCanceledException){}
 if(!File.ReadAllBytes(f).SequenceEqual(bytes)||Directory.EnumerateFiles(root,"*.part").Any()||File.Exists(Path.Combine(root,Vault.Marker)))throw new Exception("Interrupted lock cleanup");
 Vault.Lock(root,pw,(value,stage)=>progress.Add(value));if(File.Exists(f))throw new Exception();
 if(progress.First()!=0||progress.Last()!=100||!progress.SequenceEqual(progress.Order())||!progress.Any(v=>v>=50&&v<100))throw new Exception("Lock progress");
 using var s=File.OpenRead(Path.Combine(root,Vault.Marker));using var t=Vault.Temp();
 try{using var bad=new SessionStream(s,"bad!",null);throw new Exception("Wrong key");}catch(CryptographicException){}
 using(var session=new SessionStream(s,pw,null))
 using(var archive=new System.IO.Compression.ZipArchive(session,System.IO.Compression.ZipArchiveMode.Read,true)){
 using var external=new ExternalFiles();
 var chosen=archive.GetEntry("한글.txt");
 string copy=external.Prepare(chosen);
 if(!File.ReadAllBytes(copy).SequenceEqual(bytes)||!File.GetAttributes(copy).HasFlag(FileAttributes.ReadOnly))throw new Exception("External copy failed");
 using(var hold=File.OpenRead(copy)){if(external.Cleanup()==null)throw new Exception("Busy file not detected");}
 if(external.Cleanup()!=null||File.Exists(copy)||Directory.Exists(Path.GetDirectoryName(copy)))throw new Exception("External cleanup failed");
 using var input=archive.GetEntry("한글.txt").Open();
 if(!SHA256.HashData(input).SequenceEqual(SHA256.HashData(bytes))||File.Exists(f))throw new Exception("Session read failed");}
 using(var recovery=new SessionStream(s,null,Environment.GetEnvironmentVariable("BOX_ANSWER"))){
 recovery.Seek(-4,SeekOrigin.End);if(recovery.ReadByte()<0)throw new Exception();}

 try{Vault.Crypt(s,t,"bad!",false);throw new Exception();}catch(CryptographicException){}
 Vault.Crypt(s,t,pw,false);Vault.Extract(t,root,false);
 if(!File.ReadAllBytes(f).SequenceEqual(bytes))throw new Exception();
 t.SetLength(0);Vault.Crypt(s,t,null,false,Environment.GetEnvironmentVariable("BOX_ANSWER"));
 using var corrupt=new MemoryStream();s.Position=0;s.CopyTo(corrupt);corrupt.GetBuffer()[600]^=1;
 try{Vault.Crypt(corrupt,t,pw,false);throw new Exception();}catch(CryptographicException){}
 var paths=Vault.Walk(root,true,[],["log","lockbox"]).ToArray();
 if(paths.Length!=3||Vault.Walk(root,true,[sub],["lockbox"]).Count()!=1)throw new Exception();
 for(int i=0;i<3;i++){
 using var pack=Vault.Temp();Vault.Pack(pack,root,paths,i);
 string dir=Directory.CreateDirectory(Path.Combine(root,"out"+i)).FullName;
 Vault.Extract(pack,dir,i==2);
 if(!File.ReadAllBytes(Path.Combine(dir,"한글.txt")).SequenceEqual(bytes)||!File.Exists(Path.Combine(dir,"하위","keep")))throw new Exception();}
 var demo=Path.Combine(root,"경동 테스트");var log=Path.Combine(demo,"log");var sample=Path.Combine(log,"sample.txt");
 Directory.CreateDirectory(Path.Combine(log,"empty"));File.WriteAllText(sample,"check");
 void UnlockTree(string d,string k){
 using(var encrypted=File.OpenRead(d+Vault.Suffix))
 using(var data=Vault.Temp()){Vault.Crypt(encrypted,data,k,false);Vault.Unseal(data,Vault.Destination(d+Vault.Suffix));}
 File.Delete(d+Vault.Suffix);}
 Vault.Seal(demo,pw);
 if(Directory.Exists(demo)||File.Exists(sample))throw new Exception("Explorer path still accessible");
 try{UnlockTree(demo,"wrong");throw new Exception("bad password");}catch(CryptographicException){}
 UnlockTree(demo,pw);
 if(File.ReadAllText(sample)!="check"||!Directory.Exists(Path.Combine(log,"empty")))throw new Exception("tree restore");
 Vault.Seal(log,"child");Vault.Seal(demo,pw);UnlockTree(demo,pw);
 if(Directory.Exists(log)||!File.Exists(log+Vault.Suffix))throw new Exception("nested lock");
 UnlockTree(log,"child");if(File.ReadAllText(sample)!="check")throw new Exception();
 using(var ms=new MemoryStream()){
 string[] names=["문서.docx","file.pdf","text.txt","archive.tar.gz","data.zip","슬라이드.ppt","show.pptx","ssh-client.exe","server.ppk","config","unknown.xyz123","script.cmd","link.lnk"];
 using(var zip=new System.IO.Compression.ZipArchive(ms,System.IO.Compression.ZipArchiveMode.Create,true)){
 foreach(string name in names){using var stream=zip.CreateEntry(name).Open();stream.WriteByte(17);}}
 ms.Position=0;
 using var zipRead=new System.IO.Compression.ZipArchive(ms);
 using var external=new ExternalFiles();
 foreach(var name in names){
 var path=external.Prepare(zipRead.GetEntry(name));
 if(Path.GetFileName(path)!=name||File.ReadAllBytes(path)[0]!=17)throw new Exception(name);}
 if(!ExternalFiles.Warn("SSH.EXE")||!ExternalFiles.Warn("test.cmd")||ExternalFiles.Warn("file.ppt"))throw new Exception("Execution warning");
 if(external.Cleanup()!=null)throw new Exception("Cleanup failed");
 }
 foreach(var suffix in new[]{"",".fbb.fbb",".zip.fbox.zip.fbox.zip.fbox",".TAR.GZ.FBOX",".zip.zip"}){
 if(BackupFiles.Normalize(Path.Combine(root,"Backup"+suffix),".fbb")!=Path.Combine(root,"Backup.fbb"))throw new Exception("Backup extension failed");}
 foreach(var mode in new[]{0,2}){
 using var package=Vault.Temp();Vault.Pack(package,root,[f],mode);
 foreach(var secret in new[]{false,true}){
 string path=Path.Combine(root,$"backup-{mode}-{secret}.fbb");
 Vault.Save(package,path,secret?pw:null);
 if(BackupFiles.Encrypted(path)!=secret||!ShellFiles.Valid(path))throw new Exception("Backup detection failed");
 if(secret){var legacy=path+".zip.fbox.zip.fbox";File.Copy(path,legacy);if(!BackupFiles.Encrypted(legacy))throw new Exception("Legacy detection failed");}
 using var packed=File.OpenRead(path);
 using var decoded=Vault.Temp();if(secret)Vault.Crypt(packed,decoded,pw,false);
 Stream payload=secret?decoded:packed;
 string target=Directory.CreateDirectory(path+".restored").FullName;
 Vault.Extract(payload,target,payload.ReadByte()==31);
 if(!File.ReadAllBytes(Path.Combine(target,Path.GetFileName(f))).SequenceEqual(bytes))throw new Exception("Backup restore failed");
 }}
 BackupTests.Run(root);Console.WriteLine("PASS");
 }catch(Exception e){Console.WriteLine(e);Environment.ExitCode=1;}
 finally{Directory.Delete(root,true);}
 }
}
