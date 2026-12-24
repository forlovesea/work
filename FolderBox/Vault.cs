using System.Security.Cryptography;
using System.Reflection;
using System.Text;
using System.IO.Compression;
using System.Formats.Tar;
using System.Globalization;

static class Vault {
 public const string Marker="FolderBox.lockbox";
 static byte[] Kdf(string p,byte[] s)=>Rfc2898DeriveBytes.Pbkdf2(p,s,600000,HashAlgorithmName.SHA256,32);
 static byte[] Read(Stream f,int n){byte[] b=new byte[n]; f.ReadExactly(b);return b;}
 static RSA Recovery(string answer){
 using var f=Assembly.GetExecutingAssembly().GetManifestResourceStream("FolderBox.recovery.bin");
 var r=RSA.Create();r.ImportSubjectPublicKeyInfo(Read(f,BitConverter.ToInt32(Read(f,4))),out _);
 if(answer!=null){
 using var a=new AesGcm(Kdf(answer,Read(f,16)),16);
 var n=Read(f,12);var c=Read(f,(int)(f.Length-f.Position-16));var b=new byte[c.Length];
 try{a.Decrypt(n,c,Read(f,16),b);r.ImportPkcs8PrivateKey(b,out _);}finally{CryptographicOperations.ZeroMemory(b);}
 }return r;
 }
 public static string Password(string p){
 if(new StringInfo(p).LengthInTextElements is <4 or >20)throw new Exception("암호는 4~20자로 입력하세요.");return p;}
 public static FileStream Temp()=>new(Path.Combine(Path.GetTempPath(),Guid.NewGuid()+".tmp"),FileMode.CreateNew,FileAccess.ReadWrite,FileShare.None,65536,FileOptions.DeleteOnClose);
 internal static byte[] ReadKey(Stream src,string password,string answer){
 src.Position=0;byte[] key;
 if(!Read(src,6).AsSpan().SequenceEqual("FBOX01"u8))throw new InvalidDataException();
 var salt=Read(src,16);var wrap=Read(src,384);var c=Read(src,32);var tag=Read(src,16);
 if(answer==null){
 using var g=new AesGcm(Kdf(Password(password),salt),16);
 key=new byte[32];g.Decrypt(new byte[12],c,tag,key,wrap);
 }else{using var rsa=Recovery(answer);key=rsa.Decrypt(wrap,RSAEncryptionPadding.OaepSHA256);}
 return key;
 }
 internal static byte[] WriteKey(Stream dst,string password){
 var salt=RandomNumberGenerator.GetBytes(16);var key=RandomNumberGenerator.GetBytes(32);
 using var rsa=Recovery(null);var wrap=rsa.Encrypt(key,RSAEncryptionPadding.OaepSHA256);
 using var g=new AesGcm(Kdf(Password(password),salt),16);
 var c=new byte[32];var tag=new byte[16];
 g.Encrypt(new byte[12],key,c,tag,wrap);
 dst.Write("FBOX01"u8);dst.Write(salt);dst.Write(wrap);dst.Write(c);dst.Write(tag);
 return key;
 }
 public static void Crypt(Stream src,Stream dst,string password,bool write,string answer=null){
 src.Position=0;
 byte[] key;
 if(write){
 key=WriteKey(dst,password);
 }else{
 key=ReadKey(src,password,answer);
 }
 using var aes=new AesGcm(key,16);CryptographicOperations.ZeroMemory(key);
 const int chunk=1048576;
 var pool=System.Buffers.ArrayPool<byte>.Shared;
 byte[] input=pool.Rent(chunk),output=pool.Rent(chunk),mac=new byte[16],nonce=new byte[12];
 try{
 for(long i=0;;i++){
 BitConverter.TryWriteBytes(nonce.AsSpan(),i);
 int len=write?src.ReadAtLeast(input.AsSpan(0,chunk),chunk,false):BitConverter.ToInt32(Read(src,4));
 if(len<0||len>chunk)throw new InvalidDataException();
 if(write){
 aes.Encrypt(nonce,input.AsSpan(0,len),output.AsSpan(0,len),mac);
 dst.Write(BitConverter.GetBytes(len));dst.Write(mac);
 }else{
 src.ReadExactly(mac);src.ReadExactly(input,0,len);
 aes.Decrypt(nonce,input.AsSpan(0,len),mac,output.AsSpan(0,len));
 }
 dst.Write(output,0,len);
 if(len==0){if(src.ReadByte()!=-1)throw new InvalidDataException();break;}
 }
 dst.Flush();if(dst.CanSeek)dst.Position=0;
 }finally{pool.Return(input,true);pool.Return(output,true);}
 }
 public static bool Link(string p)=>(File.GetAttributes(p)&FileAttributes.ReparsePoint)!=0;
 public static IEnumerable<string> Walk(string root,bool deep,string[] skip,string[] ext){
 foreach(var f in Directory.EnumerateFileSystemEntries(root)){
 if(Link(f))continue;
 if(Directory.Exists(f)){
 if(!deep||skip.Any(x=>x.Equals(f,StringComparison.OrdinalIgnoreCase)||x.Equals(Path.GetFileName(f),StringComparison.OrdinalIgnoreCase)))continue;
 yield return f;foreach(var item in Walk(f,true,skip,ext))yield return item;
 }else if(!ext.Any(x=>Path.GetFileName(f).EndsWith("."+x.TrimStart('*','.'),StringComparison.OrdinalIgnoreCase)))yield return f;
 }}
 public static void Pack(Stream s,string root,string[] paths,int mode){
 if(mode==2){
 using var gz=new GZipStream(s,CompressionLevel.Optimal,true);
 using var tw=new TarWriter(gz,leaveOpen:true);
 foreach(var p in paths)tw.WriteEntry(p,Path.GetRelativePath(root,p).Replace('\\','/'));
 }else{
 using var z=new ZipArchive(s,ZipArchiveMode.Create,true,Encoding.UTF8);
 foreach(var p in paths){
 var name=Path.GetRelativePath(root,p).Replace('\\','/');
 if(Directory.Exists(p))z.CreateEntry(name+"/");
 else z.CreateEntryFromFile(p,name,mode==0?CompressionLevel.SmallestSize:CompressionLevel.Fastest);
 }}
 }
 public static void Save(Stream s,string path,string pass){
 var tmp=path+"."+Guid.NewGuid()+".part";
 try{
 using(var f=new FileStream(tmp,FileMode.CreateNew,FileAccess.ReadWrite,FileShare.None)){
 s.Position=0;
 if(pass==null)s.CopyTo(f);
 else{
 Crypt(s,f,pass,true);f.Flush(true);
 using var digest=SHA256.Create();
 using var check=new CryptoStream(Stream.Null,digest,CryptoStreamMode.Write);
 Crypt(f,check,pass,false);check.FlushFinalBlock();
 s.Position=0;if(!SHA256.HashData(s).SequenceEqual(digest.Hash))throw new InvalidDataException();
 }
 f.Flush(true);}
 File.Move(tmp,path);
 }finally{File.Delete(tmp);}
 }
 public const string Suffix=".folderbox";
 static IEnumerable<string> Contents(string dir){
 foreach(var item in Directory.GetFileSystemEntries(dir)){
 if(Link(item))throw new IOException("연결 항목을 포함한 폴더는 잠글 수 없습니다. "+item);
 yield return item;
 if(Directory.Exists(item))foreach(var child in Contents(item))yield return child;
 }}
 static void Match(ZipArchiveEntry e,string path,bool deleting){
 if(Link(path))throw new IOException(path);
 using var f=new FileStream(path,FileMode.Open,FileAccess.Read,FileShare.Read|FileShare.Delete);
 using var input=e.Open();
 if(!SHA256.HashData(f).SequenceEqual(SHA256.HashData(input)))throw new IOException("파일 변경 감지  "+path);
 if(deleting)File.Delete(path);
 }
 public static void Seal(string dir,string key){
 dir=Path.TrimEndingDirectorySeparator(Path.GetFullPath(dir));
 var dest=dir+Suffix;
 if(Directory.GetParent(dir)==null||Link(dir)||File.Exists(dest)||Directory.Exists(dest)
 ||Environment.ProcessPath.StartsWith(dir+"\\",StringComparison.OrdinalIgnoreCase)
 ||Path.GetFullPath(Path.GetTempPath()).StartsWith(dir+"\\",StringComparison.OrdinalIgnoreCase))
 throw new IOException("루트, 실행 또는 임시 경로이거나 잠금 파일이 이미 있습니다. "+dir);
 var items=Contents(dir).ToArray();
 using var zip=Temp();Pack(zip,dir,items,1);Save(zip,dest,key);
 using var guard=File.OpenRead(dest);
 zip.Position=0;using var z=new ZipArchive(zip,ZipArchiveMode.Read);
 if(items.Length!=z.Entries.Count)throw new InvalidDataException();
 foreach(bool del in new[]{false,true})
 for(int i=items.Length-1;i>=0;i--){
 var entry=z.Entries[i];var path=items[i];
 if(entry.FullName.EndsWith('/')){if(del)Directory.Delete(path,false);}
 else Match(entry,path,del);
 }
 Directory.Delete(dir,false);
 }
 public static string Destination(string file){
 var name=Path.GetFileNameWithoutExtension(file);
 if(string.IsNullOrWhiteSpace(name)||name.TrimEnd(' ','.')!=name)throw new InvalidDataException();
 return Path.Combine(Path.GetDirectoryName(file),name);
 }
 public static void Unseal(Stream data,string dir){
 if(Directory.Exists(dir)||File.Exists(dir))throw new IOException("복원 경로가 이미 있습니다. 기존 항목을 옮기세요. "+dir);
 var stage=Path.Combine(Path.GetDirectoryName(dir),"FolderBox-"+Guid.NewGuid().ToString("N"));
 Directory.CreateDirectory(stage);
 try{
 Extract(data,stage,false);
 data.Position=0;using var zip=new ZipArchive(data,ZipArchiveMode.Read,true);
 foreach(var e in zip.Entries)if(!e.FullName.EndsWith('/'))Match(e,Path.Combine(stage,e.FullName),false);
 Directory.Move(stage,dir);
 }catch{throw new IOException("복원 실패. 잠금 파일을 유지했습니다. 임시 복원 위치를 확인하세요. "+stage);}
 }
 public static void Lock(string root,string pass){
 var target=Path.Combine(root,Marker);
 if(File.Exists(target)||Link(root))throw new Exception("이미 잠겼거나 연결된 폴더입니다. "+root);
 var files=Walk(root,false,[],[]).ToArray();

 using var zip=Temp();Pack(zip,root,files,1);Save(zip,target,pass);
 
 zip.Position=0;using var z=new ZipArchive(zip,ZipArchiveMode.Read);
 foreach(var entry in z.Entries){
 string path=Path.Combine(root,entry.Name);
 using var stream=entry.Open();
 using var orig=new FileStream(path,FileMode.Open,FileAccess.Read,FileShare.Read|FileShare.Delete);
 if(!SHA256.HashData(stream).SequenceEqual(SHA256.HashData(orig)))throw new Exception("변경된 파일은 유지했습니다. "+path);
 File.Delete(path);
 }}
 public static void Restore(Stream s,string dir){
 s.Position=0;using var z=new ZipArchive(s,ZipArchiveMode.Read,true);
 foreach(var e in z.Entries){
 string dest=Path.Combine(dir,e.Name);
 if(e.Name!=e.FullName)throw new InvalidDataException();
 if(!File.Exists(dest))e.ExtractToFile(dest);
 using var f=File.OpenRead(dest);using var entry=e.Open();
 if(Link(dest)||!SHA256.HashData(f).SequenceEqual(SHA256.HashData(entry)))throw new InvalidDataException();
 }}
 public static void Extract(Stream s,string dir,bool tar){
 s.Position=0;
 if(tar){using var gz=new GZipStream(s,CompressionMode.Decompress,true);TarFile.ExtractToDirectory(gz,dir,false);}
 else ZipFile.ExtractToDirectory(s,dir,false);
 }
}

