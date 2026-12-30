using System.Security.Cryptography;

// Index authenticated FBOX01 chunks and keep only one plaintext chunk available for ZIP seeks.
sealed class SessionStream:Stream
{
    readonly Stream source;
    readonly AesGcm aes;
    const int Size=1048576;
    readonly byte[] plain=new byte[Size],cipher=new byte[Size],tag=new byte[16],nonce=new byte[12];
    readonly List<(long start,long offset,int length)> blocks=new();
    long length,position;
    int loaded=-1;
    public SessionStream(Stream file,string password,string answer,Action<double> progress=null){
        source=file;
        var key=Vault.ReadKey(file,password,answer);
        try{aes=new AesGcm(key,16);}finally{CryptographicOperations.ZeroMemory(key);}
        try{
            byte[] header=new byte[4];
            int percent=-1;
            while(true){
                file.ReadExactly(header);
                int n=BitConverter.ToInt32(header);
                if(n<0||n>Size)throw new InvalidDataException();
                blocks.Add((length,file.Position,n));
                Load(blocks.Count-1);
                int current=(int)(100.0*file.Position/file.Length);
                if(current!=percent){percent=current;progress?.Invoke(current/100.0);}
                if(n==0){if(file.Position!=file.Length)throw new InvalidDataException();break;}
                length+=n;
            }
        }catch{Dispose();throw;}
    }
    void Load(int index){
        if(loaded==index)return;
        loaded=-1;
        var block=blocks[index];
        source.Position=block.offset;
        source.ReadExactly(tag);
        source.ReadExactly(cipher,0,block.length);
        BitConverter.TryWriteBytes(nonce.AsSpan(),(long)index);
        aes.Decrypt(nonce,cipher.AsSpan(0,block.length),tag,plain.AsSpan(0,block.length));
        loaded=index;
    }
    public override int Read(byte[] b,int offset,int count)=>Read(b.AsSpan(offset,count));
    public override int Read(Span<byte> buffer){
        if(position>=length||buffer.IsEmpty)return 0;
        int lo=0,hi=blocks.Count-1;
        while(lo+1<hi){int mid=lo+(hi-lo)/2;if(blocks[mid].start<=position)lo=mid;else hi=mid;}
        Load(lo);
        int from=(int)(position-blocks[lo].start);
        int n=Math.Min(buffer.Length,blocks[lo].length-from);
        plain.AsSpan(from,n).CopyTo(buffer);position+=n;return n;
    }
    public override long Seek(long n,SeekOrigin origin){
        long start=origin switch{SeekOrigin.Begin=>0,SeekOrigin.Current=>position,SeekOrigin.End=>length,_=>throw new ArgumentException()};
        return Position=checked(start+n);
    }
    public override long Length=>length;
    public override long Position{get=>position;set=>position=value>=0?value:throw new IOException();}
    public override bool CanRead=>true;
    public override bool CanSeek=>true;
    public override bool CanWrite=>false;
    public override void Flush(){}
    public override void SetLength(long n)=>throw new NotSupportedException();
    public override void Write(byte[] b,int offset,int count)=>throw new NotSupportedException();
    protected override void Dispose(bool disposing){
        if(disposing){aes.Dispose();CryptographicOperations.ZeroMemory(plain);}
        base.Dispose(disposing);
    }
}