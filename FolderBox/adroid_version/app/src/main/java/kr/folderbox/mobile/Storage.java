package kr.folderbox.mobile;
import android.content.*;
import android.database.Cursor;
import android.net.Uri;
import android.provider.DocumentsContract;
import static android.provider.DocumentsContract.Document.*;
import java.io.*;
import java.util.*;
import java.security.*;
import java.util.zip.*;
import java.text.SimpleDateFormat;

final class Storage {
 static final String DIR=MIME_TYPE_DIR;
 static final String LOCAL="com.android.externalstorage.documents";
 final ContentResolver cr;
 final byte[] recovery;
 final byte[] buffer=new byte[65536];
 final TaskService.Work work;
 final Map<String,byte[]> expected=new LinkedHashMap<>();
 static final OutputStream DISCARD=new OutputStream(){public void write(int b){}public void write(byte[] b,int o,int n){}};
 static final class Node {
  final Uri uri;final String name;final boolean dir;final long size,time;
  String path;
  Node(Uri u,String name,boolean d,long size,long time){uri=u;this.name=name;dir=d;this.size=size;this.time=time;}
  public String toString(){return name;}
 }
 Storage(Context context,TaskService.Work work)throws Exception{
  this.work=work;cr=context.getContentResolver();
  try(InputStream in=context.getAssets().open("recovery.bin")){
   ByteArrayOutputStream out=new ByteArrayOutputStream();int n;
   while((n=in.read(buffer))!=-1)out.write(buffer,0,n);
   recovery=out.toByteArray();
  }
 }
 static Uri tree(Uri uri){return DocumentsContract.buildDocumentUriUsingTree(uri,DocumentsContract.getTreeDocumentId(uri));}
 static String label(ContentResolver cr,Uri uri){
  try(Cursor c=cr.query(uri,new String[]{COLUMN_DISPLAY_NAME},null,null,null)){
   if(c!=null&&c.moveToFirst()&&c.getString(0)!=null)return c.getString(0);
  }catch(Exception ignored){}
  return "선택한 항목";
 }
 static List<Node> children(ContentResolver cr,Uri folder)throws IOException{
  Uri list=DocumentsContract.buildChildDocumentsUriUsingTree(folder,DocumentsContract.getDocumentId(folder));
  List<Node> nodes=new ArrayList<>();
  try(Cursor c=cr.query(list,new String[]{COLUMN_DOCUMENT_ID,COLUMN_DISPLAY_NAME,COLUMN_MIME_TYPE,COLUMN_SIZE,COLUMN_LAST_MODIFIED},null,null,null)){
   if(c==null||c.getExtras().getBoolean(DocumentsContract.EXTRA_LOADING)||c.getExtras().containsKey(DocumentsContract.EXTRA_ERROR))throw new IOException("폴더 목록을 읽을 수 없습니다. 로컬 저장소를 선택하세요.");
   while(c.moveToNext()){
    String name=c.getString(1);if(name==null||name.contains("/")||name.contains("\\"))throw new IOException("잘못된 파일 이름");
    nodes.add(new Node(DocumentsContract.buildDocumentUriUsingTree(folder,c.getString(0)),name,DIR.equals(c.getString(2)),c.isNull(3)?-1:c.getLong(3),c.getLong(4)));
   }
  }return nodes;
 }
 void check()throws IOException{if(work.cancelled)throw new InterruptedIOException("작업 중단");}
 InputStream open(Uri uri)throws IOException{
  InputStream in=cr.openInputStream(uri);if(in==null)throw new IOException("파일을 열 수 없습니다.");
  return new BufferedInputStream(in,65536);
 }
 OutputStream write(Uri uri)throws IOException{
  OutputStream out=cr.openOutputStream(uri,"wt");if(out==null)throw new IOException("저장할 수 없습니다.");
  return new BufferedOutputStream(out,65536);
 }
 Uri create(Uri parent,String name,boolean dir)throws Exception{
  if(!Codec.path(name).equals(name)||name.contains("/"))throw new IOException("잘못된 이름입니다.");
  Uri u=DocumentsContract.createDocument(cr,parent,dir?DIR:"application/octet-stream",name);
  if(u==null)throw new IOException("생성 실패  "+name);
  if(!name.equals(label(cr,u)))throw new IOException("저장소가 이름을 변경했습니다. "+name);
  return u;
 }
 static String stamp(){return new SimpleDateFormat("yyyyMMdd_HHmmss_SSS",Locale.US).format(new Date());}
 void collect(Uri folder,String prefix,List<Node> result,Set<String> visited,boolean direct)throws Exception{
  check();if(!visited.add(DocumentsContract.getDocumentId(folder))||prefix.length()>4000)throw new IOException("폴더가 중복되거나 너무 깊습니다.");
  for(Node n:children(cr,folder)){
   check();n.path=Codec.path(prefix+n.name);
   if(n.dir){
    if(direct||work.skip.contains(n.name.toLowerCase(Locale.ROOT))||work.skip.contains(n.path.toLowerCase(Locale.ROOT)))continue;
    if(prefix.isEmpty()&&work.separate.containsKey(n.name))continue;
    result.add(n);collect(n.uri,n.path+"/",result,visited,false);
   }else{
    boolean skip=false;
    for(String ext:work.ext)if(n.name.toLowerCase(Locale.ROOT).endsWith("."+ext)){skip=true;break;}
    if(!skip){result.add(n);work.total+=Math.max(0,n.size);}
   }
  }
 }
 void status(String phase,String name){work.phase=phase;work.current=name;}
 long copy(InputStream src,OutputStream dst,boolean count)throws Exception{
  long sum=0;int n;
  while((n=src.read(buffer))!=-1){check();dst.write(buffer,0,n);sum+=n;if(count)work.done+=n;}return sum;
 }
 void checkDestination(Uri source,Uri dest)throws IOException{
  String s=DocumentsContract.getDocumentId(source),d=DocumentsContract.getDocumentId(dest);
  if(source.getAuthority().equals(dest.getAuthority())&&(d.equals(s)||d.startsWith(s+"/")||(s.endsWith(":")&&d.startsWith(s))))throw new IOException("원본 밖의 저장 폴더를 선택하세요.");
 }
 final Map<Node,byte[]> pending=new LinkedHashMap<>();
 void pack(Uri source,Uri dest,String pass,boolean lock,boolean direct)throws Exception{
  status("목록 확인",label(cr,source));work.total=work.done=0;expected.clear();
  List<Node> list=new ArrayList<>();
  collect(source,"",list,new HashSet<>(),direct);
  if(list.isEmpty()&&!lock)throw new IOException("백업할 파일이 없습니다.");
  String stem=(lock?label(cr,source):"Backup")+"_"+stamp();
  String finalName=stem+(lock?".folderbox":work.zip&&pass==null?".zip":".fbb");
  Uri partial=create(dest,finalName+".partial",false);
  boolean fbb=!lock&&!work.zip;
  try{
   try(OutputStream out=write(partial)){
    if(fbb){
     int level=work.level==-1?(work.total<(1L<<30)?9:work.total<(10L<<30)?6:work.total<(100L<<30)?3:1):work.level;
     try(Fbb.Writer f=new Fbb.Writer(out,recovery,pass,label(cr,source),level)){
      byte[] block=new byte[Codec.BLOCK];
      for(Node n:list){
       check();status("백업 중",n.path);f.entry(n.path,n.size,n.time,n.dir);if(n.dir)continue;
       MessageDigest digest=MessageDigest.getInstance("SHA-256");
       try(InputStream stream=open(n.uri)){
        long remaining=n.size;
        while(remaining>0){check();int len=(int)Math.min(remaining,block.length);new DataInputStream(stream).readFully(block,0,len);
         digest.update(block,0,len);f.block(block,len);work.done+=len;remaining-=len;}
        if(stream.read()!=-1)throw new IOException("파일이 변경되었습니다. "+n.path);
       }
       if(expected.put(n.path,digest.digest())!=null)throw new IOException("중복 파일명");
      }f.finish();
     }
    }else{
     try(ZipOutputStream z=new ZipOutputStream(pass==null?out:new Codec.Encrypt(out,recovery,pass))){
      z.setLevel(1);
      for(Node n:list){
       check();status(lock?"암호화 중":"ZIP 백업 중",n.path);
       ZipEntry e=new ZipEntry(n.path+(n.dir?"/":""));if(n.time>0)e.setTime(n.time);z.putNextEntry(e);
       if(!n.dir){
        MessageDigest digest=MessageDigest.getInstance("SHA-256");
        try(InputStream stream=new DigestInputStream(open(n.uri),digest)){
         long size=copy(stream,z,true);if(n.size>=0&&n.size!=size)throw new IOException("크기 변경  "+n.path);
        }
        if(expected.put(n.path,digest.digest())!=null)throw new IOException("중복 파일명");
       }z.closeEntry();
      }
     }
    }
   }
   status("무결성 검사",finalName);work.done=0;
   Sink verification=new Sink(null,true,null);
   process(partial,pass,null,verification,null);
   if(verification.seen.size()!=expected.size())throw new IOException("검증 파일 개수 불일치");
   check();
   Uri finished=DocumentsContract.renameDocument(cr,partial,finalName);
   if(finished==null)throw new IOException("완료 파일 이름 변경 실패");
   work.outputs.add(finalName);work.last=finished;
   if(lock&&work.remove){
    if(!LOCAL.equals(source.getAuthority()))throw new IOException("로컬 저장소만 원본 파일 삭제가 가능합니다.");
    for(Node n:list)if(!n.dir)pending.put(n,expected.get(n.path));
   }
  }catch(Exception e){if(!work.outputs.contains(finalName))try{DocumentsContract.deleteDocument(cr,partial);}catch(Exception ignored){}throw e;}
 }
 final class Sink implements Fbb.Sink {
  final Map<String,Uri> dirs=new HashMap<>(),files=new HashMap<>();
  final Set<String> seen=new HashSet<>();
  final boolean verify;final String selected;
  Sink(Uri target,boolean verify,String selected){if(target!=null)dirs.put("",target);this.verify=verify;this.selected=selected;}
  String restoreName;
  Uri ensureTarget()throws Exception{
   if(restoreName!=null&&dirs.isEmpty())dirs.put("",create(tree(work.dest),restoreName+".partial",true));
   return dirs.get("");
  }
  Uri directory(String path)throws Exception{
   if(dirs.containsKey(path))return dirs.get(path);
   Uri cursor=dirs.get("");String here="";
   for(String p:path.split("/")){
    here=here.isEmpty()?p:here+"/"+p;
    if(!dirs.containsKey(here))dirs.put(here,create(cursor,p,true));
    cursor=dirs.get(here);
   }return cursor;
  }
  public void progress(long n)throws Exception{check();work.done+=n;}
  public OutputStream begin(String name,boolean dir,boolean replace)throws Exception{
   check();ensureTarget();status(verify?"무결성 검사":dirs.isEmpty()?"열람 준비":"복원 중",name);
   if(dir){if(!dirs.isEmpty())directory(name);return DISCARD;}
   if(!seen.add(name)&&!replace)throw new IOException("중복 경로  "+name);
   if(verify){
    byte[] wanted=expected.get(name);if(wanted==null)throw new IOException("파일 목록 불일치");
    return new DigestOutputStream(DISCARD,MessageDigest.getInstance("SHA-256")){
     public void close()throws IOException{if(!MessageDigest.isEqual(wanted,getMessageDigest().digest()))throw new IOException("검증 실패  "+name);}
    };
   }
   if(dirs.isEmpty()){
    if(selected==null){work.names.add(name);return DISCARD;}
    return selected.equals(name)?new BufferedOutputStream(new FileOutputStream(work.preview)):DISCARD;
   }
   int slash=name.lastIndexOf('/');
   if(replace&&!files.containsKey(name))throw new IOException("이전 파일이 없는 변경 기록");
   Uri u=replace?files.get(name):create(directory(slash<0?"":name.substring(0,slash)),name.substring(slash+1),false);
   files.put(name,u);return write(u);
  }
 }
 void process(Uri src,String pass,String answer,Sink sink,Fbb.Parts parts)throws Exception{
  try(InputStream input=open(src)){
   input.mark(16);byte[] sig=Codec.read(input,8);input.reset();
   if(Arrays.equals(sig,Fbb.SIG)){if(work.mode==3)throw new IOException("FBB는 복원을 이용하세요.");Fbb.decode(input,parts,recovery,pass,answer,sink);return;}
   boolean crypt=Arrays.equals(Arrays.copyOf(sig,6),Codec.MAGIC);
   try(InputStream plain=crypt?new Codec.Decrypt(input,recovery,pass,answer):input;
       BufferedInputStream bin=new BufferedInputStream(plain,65536)){
    bin.mark(8);int a=bin.read(),b=bin.read();bin.reset();
    if(a!=80||b!=75)throw new IOException("지원 형식은 .folderbox, .lockbox, ZIP 및 전체 .fbb입니다.");
    try(ZipInputStream zip=new ZipInputStream(bin)){
     ZipEntry entry;
     while((entry=zip.getNextEntry())!=null){
      String name=Codec.path(entry.getName());
      try(OutputStream out=sink.begin(name,entry.isDirectory(),false)){copy(zip,out,true);}
      zip.closeEntry();
     }
     copy(bin,DISCARD,false);
    }
   }
  }
 }
 void execute()throws Exception{
  if(work.mode<2){
   Uri src=tree(work.source),dst=tree(work.dest);
   checkDestination(src,dst);
   if(work.remove&&!LOCAL.equals(src.getAuthority()))throw new IOException("원본 삭제는 기기 내부 저장소만 지원합니다.");
   if(work.mode==0){
    for(Node child:children(cr,src))if(child.dir&&work.separate.containsKey(child.name)){
     pack(child.uri,dst,work.separate.get(child.name),true,false);
    }
   }
   pack(src,dst,work.pass,work.mode==0,work.direct);
    work.done=0;
    for(Node n:pending.keySet()){
     status("원본 재확인",n.path);check();
     MessageDigest digest=MessageDigest.getInstance("SHA-256");
     try(InputStream verifyStream=new DigestInputStream(open(n.uri),digest)){copy(verifyStream,DISCARD,true);}
     if(!MessageDigest.isEqual(pending.get(n),digest.digest()))throw new IOException("변경된 원본을 유지했습니다. "+n.path);
     check();
     if(!DocumentsContract.deleteDocument(cr,n.uri))throw new IOException("원본 삭제 실패  "+n.path);
    }
  }else{
   Uri target=null;String name="Restore_"+stamp();

   final String base=label(cr,work.source);
   Fbb.Parts parts=work.parts==null?null:part->{
    Uri u=work.parts.get(base+String.format(Locale.US,".%03d",part));
    if(u==null)throw new IOException("백업 조각이 없습니다. "+part);return open(u);
   };
   Sink sink=new Sink(target,false,work.selected);
   if(work.mode==2)sink.restoreName=name;
   process(work.source,work.pass,work.answer,sink,parts);
   target=sink.ensureTarget();
   if(target!=null){
    Uri ready=DocumentsContract.renameDocument(cr,target,name);
    if(ready==null)throw new IOException("복원 위치 이름 변경 실패");
    work.last=ready;work.outputs.add(name);
   }else if(work.selected!=null&&!sink.seen.contains(work.selected))throw new IOException("열람할 파일을 찾지 못했습니다.");
  }
 }
}