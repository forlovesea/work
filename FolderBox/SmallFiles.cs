using System.Security.Cryptography;
using System.Text;
using ZstdSharp;

sealed partial class BackupEngine
{
    readonly Dictionary<string,Location2> priorGroups=new(StringComparer.Ordinal);
    sealed class Bundle:IDisposable
    {
        readonly MemoryStream buffer=new();
        readonly BinaryWriter writer;
        public long Bytes;
        public int Count;
        public Bundle(){writer=new BinaryWriter(buffer,Encoding.UTF8,true);}
        public bool Fits(Item2 entry,int max)=>Count<512&&buffer.Length+entry.Length+Encoding.UTF8.GetByteCount(entry.Name)+32<=max;
        public void Add(Item2 entry,byte[] bytes){
            writer.Write(entry.Name);writer.Write(entry.Modified);writer.Write(bytes.Length);writer.Write(bytes);
            Count++;Bytes+=bytes.Length;
        }
        public byte[] Drain(){
            var result=buffer.ToArray();buffer.SetLength(0);Bytes=0;Count=0;return result;
        }
        public void Dispose(){writer.Dispose();buffer.Dispose();}
    }
    void SaveGroup(BackupStream stream,Bundle group,int level,ref Compressor codec){
        if(group.Count==0)return;
        long bytes=group.Bytes;
        job.Groups++;job.Bundled+=group.Count;
        byte[] raw=group.Drain();
        var hash=SHA256.HashData(raw);
        var old=stream.Read();
        if(old!=null){
            if(old.Type is not (5 or 6)||old.Data.Length<36||!hash.AsSpan().SequenceEqual(old.Data.AsSpan(0,32))||BitConverter.ToInt32(old.Data,32)!=raw.Length)
                throw new IOException("이어하기 대상의 작은 파일 묶음이 변경되었습니다. 새 백업을 시작하세요.");
            job.Reused+=bytes;
        }else if(priorGroups.ContainsKey(Convert.ToHexString(hash))){
            stream.Write(6,[..hash,..BitConverter.GetBytes(raw.Length)]);job.Reused+=bytes;
        }else{
            if(level!=0)codec??=new Compressor(level);
            stream.Write(5,Pack(raw,level,codec,hash));
        }
        job.Advance(bytes);job.Stored=stream.Bytes;
    }
    void ReadGroup(Record2 record,string target,bool index,HashSet<string> restored){
        if(record.Data.Length<36)throw Bad();
        string hash=Convert.ToHexString(record.Data,0,32);
        if(record.Type==5&&index){priorGroups[hash]=record.Location;return;}
        if(record.Type==6){
            if(!priorGroups.TryGetValue(hash,out var location))throw Bad();
            if(index)return;
            var parent=location.Archive.Fetch(location);
            if(parent.Type!=5||!record.Data.AsSpan().SequenceEqual(parent.Data.AsSpan(0,36)))throw Bad();
            record=parent;
        }
        var raw=Unpack(record.Data);
        if(record.Data[36]==1)job.PackedBlocks++;else job.RawBlocks++;
        using var buffer=new MemoryStream(raw,false);
        using var reader=new BinaryReader(buffer,Encoding.UTF8);
        int count=0;
        while(buffer.Position<buffer.Length){
            job.Poll();
            string name=reader.ReadString();
            long ticks=reader.ReadInt64();
            int size=reader.ReadInt32();
            if(++count>512||size<0||size>16384||size>buffer.Length-buffer.Position)throw Bad();
            job.Current=name;
            if(target!=null){
                string path=Safe(target,name);
                Directory.CreateDirectory(Path.GetDirectoryName(path));
                using(var output=new FileStream(path,FileMode.CreateNew,FileAccess.Write,FileShare.None))
                    output.Write(raw,(int)buffer.Position,size);
                File.SetLastWriteTimeUtc(path,new DateTime(ticks,DateTimeKind.Utc));
                restored.Add(name);
            }
            buffer.Position+=size;job.Advance(size);
        }
    }
    byte[] ReadBlock(ref FileStream stream,string path,int size,Item2 expected){
        long position=stream.Position;
        FileStream input=stream;
        var bytes=new byte[size];
        try{
            job.Retry(()=>{
                if(input==null)input=new FileStream(path,FileMode.Open,FileAccess.Read,FileShare.Read,4096,FileOptions.SequentialScan);
                try{
                    if(input.Position!=position)input.Position=position;
                    input.ReadExactly(bytes);return true;
                }catch(IOException){
                    input.Dispose();input=null;
                    if(File.GetLastWriteTimeUtc(path).Ticks!=expected.Modified)throw new InvalidDataException("읽는 도중 원본이 바뀌었습니다. "+path);
                    throw;
                }
            },expected.Name);
            return bytes;
        }finally{stream=input;}
    }
}