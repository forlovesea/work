using System.Security.Cryptography;
static class Tests{
 public static void Run(){
 var root=Directory.CreateTempSubdirectory("BoxTests").FullName;
 try{
 string sub=Directory.CreateDirectory(Path.Combine(root,"하위")).FullName;
 var f=Path.Combine(root,"한글.txt");var bytes=RandomNumberGenerator.GetBytes(1200000);
 File.WriteAllBytes(f,bytes);File.WriteAllText(Path.Combine(sub,"test.log"),"skip");
 File.WriteAllText(Path.Combine(sub,"keep"),"yes");
 string pw=" 테스트🔑!";
 Vault.Lock(root,pw,true);if(File.Exists(f))throw new Exception();
 using var s=File.OpenRead(Path.Combine(root,Vault.Marker));using var t=Vault.Temp();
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
 Console.WriteLine("PASS");
 }catch(Exception e){Console.WriteLine(e);Environment.ExitCode=1;}
 finally{Directory.Delete(root,true);}
 }
}
