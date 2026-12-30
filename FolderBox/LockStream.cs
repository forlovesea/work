using System.IO.Compression;
using System.Security.Cryptography;
using System.Text;

static partial class Vault
{
    // Same FBOX01 framing as Crypt, with a non-seekable ZIP writer.
    sealed class LockWriter : Stream
    {
        readonly Stream output;
        readonly AesGcm aes;
        readonly byte[] plain=new byte[1048576], cipher=new byte[1048576], tag=new byte[16], nonce=new byte[12];
        long index;
        int used;
        public LockWriter(Stream file,string password){
            output=file;
            var key=WriteKey(file,password);
            try{aes=new AesGcm(key,16);}finally{CryptographicOperations.ZeroMemory(key);}
        }
        void Block(){
            BitConverter.TryWriteBytes(nonce.AsSpan(),index++);
            aes.Encrypt(nonce,plain.AsSpan(0,used),cipher.AsSpan(0,used),tag);
            output.Write(BitConverter.GetBytes(used));
            output.Write(tag);
            output.Write(cipher,0,used);
            used=0;
        }
        public override void Write(byte[] b,int offset,int count)=>Write(b.AsSpan(offset,count));
        public override void Write(ReadOnlySpan<byte> data){
            while(!data.IsEmpty){
                int n=Math.Min(data.Length,plain.Length-used);
                data[..n].CopyTo(plain.AsSpan(used));
                used+=n;
                data=data[n..];
                if(used==plain.Length)Block();
            }
        }
        public void Finish(){
            if(used>0)Block();
            Block(); // authenticated end marker
        }
        protected override void Dispose(bool disposing){
            if(disposing){aes.Dispose();CryptographicOperations.ZeroMemory(plain);}
            base.Dispose(disposing);
        }
        public override void Flush()=>output.Flush();
        public override bool CanRead=>false;
        public override bool CanSeek=>false;
        public override bool CanWrite=>true;
        public override long Length=>throw new NotSupportedException();
        public override long Position{get=>throw new NotSupportedException();set=>throw new NotSupportedException();}
        public override int Read(byte[] b,int offset,int count)=>throw new NotSupportedException();
        public override long Seek(long offset,SeekOrigin origin)=>throw new NotSupportedException();
        public override void SetLength(long length)=>throw new NotSupportedException();
    }

    static void LockItems(string root,string dest,string password,string[] paths,bool whole,
                          Action<int,string> report,Func<long,long,bool> confirmSpace){
        var entries=paths.Select(p=>(path:p,name:Path.GetRelativePath(root,p).Replace('\\','/'),
            size:Directory.Exists(p)?-1L:new FileInfo(p).Length)).ToArray();
        long bytes=entries.Sum(e=>Math.Max(0,e.size));
        long estimate=checked(bytes+bytes/1000+1024+entries.Sum(e=>256L+2*Encoding.UTF8.GetByteCount(e.name)));
        long free=BackupEngine.FreeAt(dest);
        if(free<estimate && !(confirmSpace?.Invoke(estimate,free)??false))
            throw new IOException($"잠금 중단 • 예상 필요 공간 {estimate:N0}바이트, 사용 가능 {free:N0}바이트");
        long total=Math.Max(1,bytes+entries.Length),done=0;
        var timer=System.Diagnostics.Stopwatch.StartNew();
        int last=-1;
        void Update(int start,int weight,string phase,long n){
            done+=n;
            int value=start+(int)(weight*Math.Min(1,(double)done/total));
            if(value==last || (timer.ElapsedMilliseconds<80 && value!=start))return;
            report?.Invoke(value,phase);
            last=value;
            timer.Restart();
        }
        var part=dest+"."+Guid.NewGuid()+".part";
        byte[] buffer=new byte[131072];
        try{
            Update(0,50,"압축 및 암호화",0);
            using(var file=new FileStream(part,FileMode.CreateNew,FileAccess.Write,FileShare.None)){
                using var writer=new LockWriter(file,password);
                using(var zip=new ZipArchive(writer,ZipArchiveMode.Create,true,Encoding.UTF8)){
                    foreach(var item in entries){
                        if(Link(item.path))throw new IOException(item.path);
                        if(item.size<0)zip.CreateEntry(item.name+"/");
                        else{
                            using var source=File.OpenRead(item.path);
                            var entry=zip.CreateEntry(item.name,CompressionLevel.Fastest);
                            var time=File.GetLastWriteTime(item.path);
                            if(time.Year is >=1980 and <=2107)entry.LastWriteTime=time;
                            using var target=entry.Open();
                            int n;
                            while((n=source.Read(buffer))>0){
                                target.Write(buffer,0,n);
                                Update(0,50,"압축 및 암호화",n);
                            }
                        }
                        Update(0,50,"압축 및 암호화",1);
                    }
                }
                writer.Finish();
                file.Flush(true);
            }
            using(var check=File.OpenRead(part))
            using(var verified=new SessionStream(check,password,null,p=>report?.Invoke(50+(int)(10*p),"암호화 파일 검증")))
            using(var archive=new ZipArchive(verified,ZipArchiveMode.Read)){
                if(archive.Entries.Count!=entries.Length)throw new InvalidDataException();
                done=0;
                Update(60,20,"원본 대조",0);
                for(int i=entries.Length-1;i>=0;i--){
                    var item=entries[i];
                    var entry=archive.Entries[i];
                    if(entry.FullName!=item.name+(item.size<0?"/":""))throw new InvalidDataException();
                    if(item.size>=0)Match(entry,item.path,false,n=>Update(60,20,"원본 대조",n));
                    Update(60,20,"원본 대조",1);
                }
            }
            File.Move(part,dest);
        }finally{File.Delete(part);}
        using var guard=File.OpenRead(dest);
        using var data=new SessionStream(guard,password,null,p=>report?.Invoke(80+(int)(5*p),"저장 결과 확인"));
        using var saved=new ZipArchive(data,ZipArchiveMode.Read);
        if(saved.Entries.Count!=entries.Length)throw new InvalidDataException();
        for(int i=0;i<entries.Length;i++)
            if(saved.Entries[i].FullName!=entries[i].name+(entries[i].size<0?"/":""))throw new InvalidDataException();
        done=0;
        Update(85,14,"최종 대조 및 원본 정리",0);
        for(int i=entries.Length-1;i>=0;i--){
            var item=entries[i];
            if(item.size<0)Directory.Delete(item.path,false);
            else Match(saved.Entries[i],item.path,true,n=>Update(85,14,"최종 대조 및 원본 정리",n));
            Update(85,14,"최종 대조 및 원본 정리",1);
        }
        if(whole)Directory.Delete(root,false);
        report?.Invoke(100,"잠금 완료");
    }
}
