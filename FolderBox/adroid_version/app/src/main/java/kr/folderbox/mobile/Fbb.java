package kr.folderbox.mobile;
import java.io.*;
import java.util.*;
import java.security.*;
import org.json.JSONObject;
import com.github.luben.zstd.Zstd;
import static kr.folderbox.mobile.Codec.*;
import static java.nio.charset.StandardCharsets.UTF_8;

/** Windows FolderBox FBB2DATA sequential full-backup format. */
final class Fbb {
 static final byte[] SIG="FBB2DATA".getBytes(UTF_8);
 static final int MAX=4194304;
 static IOException corrupt(){return new IOException("백업이 손상되었거나 필요한 조각이 없습니다.");}
 interface Sink {
  OutputStream begin(String path,boolean directory,boolean replace)throws Exception;
  void progress(long bytes)throws Exception;
 }
 interface Parts {InputStream next(int part)throws Exception;}
 static final class Writer implements Closeable {
  final OutputStream out;
  byte[] proof,key;
  long seq;
  final int mode;
  Writer(OutputStream out,byte[] recovery,String pass,String root,int mode)throws Exception{
   this.out=out;this.mode=mode;
   ByteArrayOutputStream h=new ByteArrayOutputStream();h.write(SIG);h.write(pass==null?0:1);h.write(random(16));
   if(pass!=null)key=header(h,recovery,pass);
   out.write(h.toByteArray());proof=hash(h.toByteArray());
   JSONObject config=new JSONObject().put("Root",root).put("Skip",new org.json.JSONArray()).put("Ext",new org.json.JSONArray()).put("Mode",mode).put("Split",0)
    .put("Parent","").put("ParentId","00000000-0000-0000-0000-000000000000").put("Block",BLOCK);
   frame(1,config.toString().getBytes(UTF_8));
  }
  void frame(int type,byte[] data)throws Exception{
   byte[] raw=join(new byte[]{(byte)type},data),length=le(raw.length);
   byte[] aad=join(proof,longLE(seq++),length);out.write(length);
   if(key==null){proof=hash(join(aad,raw));out.write(proof);out.write(raw);}
   else{
    byte[] iv=random(12),enc=aes(true,key,iv,raw,aad);
    proof=Arrays.copyOfRange(enc,raw.length,enc.length);
    out.write(iv);out.write(proof);out.write(enc,0,raw.length);
   }
  }
  void entry(String path,long size,long time,boolean dir)throws Exception{
   if(size<0)throw new IOException("크기를 확인할 수 없는 파일입니다. "+path);
   frame(2,new JSONObject().put("Name",Codec.path(path).replace('/','\\')).put("Length",dir?0:size)
    .put("Modified",Math.max(0L,time)*10000L+621355968000000000L).put("Directory",dir).toString().getBytes(UTF_8));
  }
  void block(byte[] b,int n)throws Exception{
   byte[] plain=n==b.length?b:Arrays.copyOf(b,n);
   byte[] packed=mode==0||n<64?plain:Zstd.compress(plain,mode);
   boolean use=packed.length<n;
   frame(3,join(hash(plain),le(n),new byte[]{(byte)(use?1:0)},use?packed:plain));
  }
  void finish()throws Exception{frame(9,new byte[0]);out.flush();}
  public void close()throws IOException{if(key!=null)Arrays.fill(key,(byte)0);out.close();}
 }
 static byte[] unpack(byte[] frame)throws Exception{
  if(frame.length<39)throw corrupt();
  int len=number(Arrays.copyOfRange(frame,33,37));
  if(len<1||len>MAX||frame[37]<0||frame[37]>1)throw corrupt();
  byte[] data=Arrays.copyOfRange(frame,38,frame.length);
  byte[] plain=frame[37]==0?data:Zstd.decompress(data,len);
  if(plain.length!=len||!MessageDigest.isEqual(hash(plain),Arrays.copyOfRange(frame,1,33)))throw corrupt();
  return plain;
 }
 static void group(byte[] frame,Sink sink)throws Exception{
  ByteArrayInputStream b=new ByteArrayInputStream(unpack(frame));int count=0;
  while(b.available()>0){
   int n=0,shift=0,x;
   do{if(shift>21||(x=b.read())<0)throw corrupt();n|=(x&127)<<shift;shift+=7;}while(x>=128);
   if(n<1||n>16384||++count>512)throw corrupt();
   String name=Codec.path(new String(read(b,n),UTF_8));read(b,8);int size=number(read(b,4));
   if(size<0||size>16384)throw corrupt();
   try(OutputStream file=sink.begin(name,false,false)){file.write(read(b,size));}
   sink.progress(size);
  }
 }
 static void decode(InputStream input,Parts parts,byte[] recovery,String pass,String answer,Sink sink)throws Exception{
  InputStream in=input;OutputStream file=null;byte[] key=null;
  try{
   byte[] h=read(in,25);
   if(!Arrays.equals(SIG,Arrays.copyOf(h,8))||(h[8]!=0&&h[8]!=1))throw corrupt();
   if(h[8]==1){byte[] wrap=read(in,454);key=unlock(new ByteArrayInputStream(wrap),recovery,pass,answer);h=join(h,wrap);}
   byte[] proof=hash(h);long remaining=0,seq=0;int part=1;
   while(true){
    sink.progress(0);int first=in.read();
    if(first==-1){
     if(parts==null)throw new IOException("분할 백업은 ‘분할 폴더’에서 첫 .fbb 파일을 선택하세요.");
     in.close();in=parts.next(++part);
     byte[] expected=join(SIG,Arrays.copyOfRange(h,9,25),le(part),proof);
     if(!Arrays.equals(expected,read(in,expected.length)))throw corrupt();
     first=in.read();if(first==-1)throw corrupt();
    }
    byte[] length=join(new byte[]{(byte)first},read(in,3));
    int n=number(length);if(n<1||n>MAX+65536)throw corrupt();
    byte[] aad=join(proof,longLE(seq++),length),raw;
    if(key==null){proof=read(in,32);raw=read(in,n);if(!MessageDigest.isEqual(proof,hash(join(aad,raw))))throw corrupt();}
    else{byte[] iv=read(in,12);proof=read(in,16);raw=aes(false,key,iv,join(read(in,n),proof),aad);}
    int type=raw[0];
    if(seq==1){
     if(type!=1)throw corrupt();
     JSONObject plan=new JSONObject(new String(raw,1,n-1,UTF_8));
     if(!plan.optString("Parent","").isEmpty())throw new IOException("증분 백업 체인은 Windows FolderBox에서 복원하세요.");
     continue;
    }
    if(type==3){
     if(file==null)throw corrupt();
     byte[] plain=unpack(raw);if(plain.length>remaining)throw corrupt();
     file.write(plain);remaining-=plain.length;sink.progress(plain.length);continue;
    }
    if(remaining!=0)throw corrupt();if(file!=null){file.close();file=null;}
    if(type==9){if(n!=1||in.read()!=-1)throw corrupt();return;}
    if(type==5){group(raw,sink);continue;}
    if(type!=2&&type!=7)throw corrupt();
    JSONObject info=new JSONObject(new String(raw,1,n-1,UTF_8));
    boolean dir=info.getBoolean("Directory");remaining=info.getLong("Length");
    if(remaining<0||(dir&&(remaining!=0||type==7)))throw corrupt();
    file=sink.begin(Codec.path(info.getString("Name")),dir,type==7);
   }
  }finally{if(key!=null)Arrays.fill(key,(byte)0);try{if(file!=null)file.close();}finally{if(in!=null)in.close();}}
 }
}