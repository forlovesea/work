using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using ZstdSharp;

record Plan2(string Root,string[] Skip,string[] Ext,int Mode,long Split,string Parent,Guid ParentId,int Block){
    [System.Text.Json.Serialization.JsonIgnore(Condition=System.Text.Json.Serialization.JsonIgnoreCondition.WhenWritingDefault)]
    public bool GroupSmall {get;init;}
    [System.Text.Json.Serialization.JsonIgnore(Condition=System.Text.Json.Serialization.JsonIgnoreCondition.WhenWritingDefault)]
    public bool Snapshot {get;init;}
}
record Location2(BackupStream Archive,int Part,long Offset,long Seq,byte[] Prev);
record Record2(byte Type,byte[] Data,Location2 Location);
sealed class BackupStream:IDisposable
{
    internal const int Limit=4*1024*1024;
    const int MaxFrame=Limit+65536;
    static readonly byte[] Magic="FBB2DATA"u8.ToArray();
    public static bool IsNew(string path){
        using var f=File.OpenRead(path);
        Span<byte> b=stackalloc byte[8];
        return f.ReadAtLeast(b,8,false)==8&&b.SequenceEqual(Magic);
    }
    public static bool HasPassword(string path){
        using var f=File.OpenRead(path);f.Position=8;return f.ReadByte()==1;
    }
    public string PathName{get;}
    public Guid Id{get;private set;}
    public Plan2 Plan{get;private set;}
    public long Bytes{get;private set;}
    public int Part{get;private set;}=1;
    public bool Finished{get;private set;}
    public bool Writing{get;private set;}
    public bool Protected=>aes!=null;
    readonly bool writable;
    readonly string master;
    FileStream file;
    AesGcm aes;
    byte[] previous;
    long sequence;
    public static string Segment(string path,int number)=>path+"."+number.ToString("D3");
    string PartName(int n)=>n==1?master:Segment(PathName,n);
    static byte[] Take(Stream f,int n){var a=new byte[n];f.ReadExactly(a);return a;}
    static InvalidDataException Bad()=>new("백업 구조가 잘못됐거나 일부 데이터가 손상되었습니다.");
    public BackupStream(string path,string password,string answer=null,Plan2 plan=null,bool resume=false,bool checkPartial=false){
        PathName=path;
        writable=plan!=null;
        master=writable||checkPartial?path+".partial":path;
        try{
            bool fresh=writable&&!resume;
            if(writable&&File.Exists(path))throw new IOException("이미 존재하는 백업입니다.");
            file=Open(1,fresh);
            if(fresh){
                Id=Guid.NewGuid();
                file.Write(Magic);file.WriteByte(password==null? (byte)0:(byte)1);file.Write(Id.ToByteArray());
                if(password!=null){
                    var key=Vault.WriteKey(file,password);
                    try{aes=new AesGcm(key,16);}finally{CryptographicOperations.ZeroMemory(key);}
                }
            }else{
                if(!Take(file,8).SequenceEqual(Magic))throw Bad();
                int flag=file.ReadByte();if(flag is not (0 or 1))throw Bad();
                Id=new Guid(Take(file,16));
                if(flag==1){
                    using var envelope=new MemoryStream(Take(file,454));
                    var key=Vault.ReadKey(envelope,password,answer);
                    try{aes=new AesGcm(key,16);}finally{CryptographicOperations.ZeroMemory(key);}
                }
            }
            int count=(int)file.Position;file.Position=0;
            previous=SHA256.HashData(Take(file,count));Bytes=count;
            if(fresh){
                Plan=plan;Writing=true;
                Write(1,JsonSerializer.SerializeToUtf8Bytes(plan));file.Flush(true);
            }else{
                var config=Read();
                if(config?.Type!=1)throw Bad();
                Plan=JsonSerializer.Deserialize<Plan2>(config.Data)??throw Bad();
                if(Plan.Block<65536||Plan.Block>Limit||Plan.Split<0||Plan.Split>0&&Plan.Split<Plan.Block+65536L)throw Bad();
                if(resume&&(Protected!=(password!=null)||!config.Data.SequenceEqual(JsonSerializer.SerializeToUtf8Bytes(plan))))
                    throw new IOException("저장된 작업과 설정이 다릅니다. 원래 설정으로 이어서 진행하세요.");
            }
        }catch{Dispose();throw;}
    }
    FileStream Open(int n,bool create){
        var name=PartName(n);
        if(!create&&Vault.Link(name))throw new IOException("연결된 백업 조각은 사용할 수 없습니다.");
        return new FileStream(name,create?FileMode.CreateNew:FileMode.Open,writable?FileAccess.ReadWrite:FileAccess.Read,writable?FileShare.None:FileShare.Read,65536);
    }
    byte[] SegmentHeader(int n)=>[..Magic,..Id.ToByteArray(),..BitConverter.GetBytes(n),..previous];
    void Next(bool create){
        if(writable)file.Flush(true);
        file.Dispose();
        file=Open(++Part,create);
        var header=SegmentHeader(Part);
        if(create)file.Write(header);
        else if(!Take(file,header.Length).SequenceEqual(header))throw Bad();
        Bytes+=header.Length;
    }
    static byte[] Aad(long seq,byte[] prev,int size)=>[..prev,..BitConverter.GetBytes(seq),..BitConverter.GetBytes(size)];
    static byte[] Digest(byte[] aad,byte[] buf){
        using var hash=IncrementalHash.CreateHash(HashAlgorithmName.SHA256);
        hash.AppendData(aad);hash.AppendData(buf);
        return hash.GetHashAndReset();
    }
    public void Write(byte type,byte[] data){
        if(!Writing||Finished||data.Length>=MaxFrame)throw Bad();
        int size=data.Length+1;
        int overhead=aes==null?32:28;
        if(Plan.Split>0&&file.Position+size+4+overhead>Plan.Split)Next(true);
        var aad=Aad(sequence,previous,size);
        byte[] raw=new byte[size];raw[0]=type;data.CopyTo(raw,1);
        file.Write(BitConverter.GetBytes(size));
        if(aes!=null){
            var nonce=RandomNumberGenerator.GetBytes(12);var tag=new byte[16];var cipher=new byte[size];
            aes.Encrypt(nonce,raw,cipher,tag,aad);
            file.Write(nonce);file.Write(tag);file.Write(cipher);
            previous=tag;
        }else{
            previous=Digest(aad,raw);file.Write(previous);file.Write(raw);
        }
        sequence++;Bytes+=4+overhead+size;
        if(type==9){file.Flush(true);Finished=true;}
    }
    Record2 Decode(Stream src,Location2 loc,out byte[] proof){
        int n=BitConverter.ToInt32(Take(src,4));
        if(n<1||n>MaxFrame)throw Bad();
        var aad=Aad(loc.Seq,loc.Prev,n);
        byte[] raw;
        if(aes==null){
            proof=Take(src,32);raw=Take(src,n);
            if(!Digest(aad,raw).SequenceEqual(proof))throw Bad();
        }else{
            var nonce=Take(src,12);proof=Take(src,16);raw=new byte[n];
            aes.Decrypt(nonce,Take(src,n),proof,raw,aad);
        }
        return new Record2(raw[0],raw[1..],loc);
    }
    FileStream lookup;
    int lookupPart;
    public Record2 Fetch(Location2 loc){
        if(lookupPart!=loc.Part){lookup?.Dispose();lookup=Open(loc.Part,false);lookupPart=loc.Part;}
        lookup.Position=loc.Offset;
        return Decode(lookup,loc,out _);
    }
    public Record2 Read(){
        if(Writing||Finished)return null;
        if(file.Position==file.Length&&File.Exists(PartName(Part+1)))Next(false);
        long pos=file.Position;
        try{
            var record=Decode(file,new(this,Part,pos,sequence,previous),out var proof);
            previous=proof;sequence++;Bytes+=file.Position-pos;
            if(record.Type==9){
                if(record.Data.Length!=0||file.Position!=file.Length||File.Exists(PartName(Part+1)))throw Bad();
                Finished=true;
            }
            return record;
        }catch(AuthenticationTagMismatchException ex){
            throw new InvalidDataException($"백업 조각 {Part}번 인증 실패  {Path.GetFileName(PartName(Part))}",ex);
        }catch(InvalidDataException ex){
            throw new InvalidDataException($"백업 조각 {Part}번 검증 실패  {Path.GetFileName(PartName(Part))}",ex);
        }catch(EndOfStreamException)when(writable&&sequence>0&&!File.Exists(PartName(Part+1))){
            file.SetLength(pos);file.Position=pos;Writing=true;return null;
        }catch(EndOfStreamException){throw new InvalidDataException($"백업 조각 {Part}번이 불완전하거나 {Part+1}번이 없습니다.");}
    }
    public void Dispose(){lookup?.Dispose();file?.Dispose();aes?.Dispose();}
}