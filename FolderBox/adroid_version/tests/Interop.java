package kr.folderbox.mobile;
import java.io.*;
import java.util.*;
import java.nio.file.*;
import java.util.zip.*;
import java.security.*;
import static java.nio.charset.StandardCharsets.UTF_8;
public class Interop {
 static byte[] recovery;static String pass="Gold한글83!";
 static InputStream open(String name)throws IOException{return new BufferedInputStream(new FileInputStream(name));}
 static void verify(String name,byte[] b)throws Exception{
  if(!Arrays.equals(Files.readAllBytes(Paths.get("source",name)),b))throw new Exception("Mismatch "+name);
 }
 public static void main(String[] args)throws Exception{
  recovery=Files.readAllBytes(Paths.get(args[0]));
  Map<String,ByteArrayOutputStream> items=new HashMap<>();
  Fbb.Sink sink=new Fbb.Sink(){
   public OutputStream begin(String path,boolean directory,boolean replace){ByteArrayOutputStream buf=new ByteArrayOutputStream();if(!directory)items.put(path,buf);return buf;}
   public void progress(long bytes){}
  };
  Fbb.decode(open("fromPC.fbb"),part->open(String.format(Locale.ROOT,"fromPC.fbb.%03d",part)),recovery,pass,null,sink);
  if(items.size()!=3)throw new Exception("Count");
  for(String name:items.keySet())verify(name,items.get(name).toByteArray());
  try(Codec.Decrypt d=new Codec.Decrypt(open("fromPC.folderbox"),recovery,pass,null);
   ZipInputStream zip=new ZipInputStream(d)){
   ZipEntry e;int count=0;
   while((e=zip.getNextEntry())!=null)if(!e.isDirectory()){verify(e.getName(),zip.readAllBytes());count++;}
   if(count!=3)throw new Exception("Count");d.readAllBytes();
  }
  try(InputStream in=open("fromPC.folderbox")){Codec.unlock(in,recovery,"bad99",null);throw new Exception("Password");}catch(GeneralSecurityException expected){}
  if(System.getenv("BOX_ANSWER")!=null)try(InputStream in=open("fromPC.folderbox")){new Codec.Decrypt(in,recovery,null,System.getenv("BOX_ANSWER")).readAllBytes();}
  System.out.println("Windows -> Android codec PASS");
  try(Fbb.Writer w=new Fbb.Writer(new FileOutputStream("phone.fbb"),recovery,pass,"phone",3);
    ZipOutputStream z=new ZipOutputStream(new Codec.Encrypt(new FileOutputStream("phone.folderbox"),recovery,pass))){
   for(String name:items.keySet()){
    byte[] b=items.get(name).toByteArray();w.entry(name,b.length,0,false);
    for(int i=0;i<b.length;i+=Codec.BLOCK){
     byte[] block=Arrays.copyOfRange(b,i,Math.min(i+Codec.BLOCK,b.length));w.block(block,block.length);
    }
    z.putNextEntry(new ZipEntry(name));z.write(b);z.closeEntry();
   }
   w.finish();
  }
  byte[] broken=Files.readAllBytes(Paths.get("phone.folderbox"));broken[550]^=1;
  try(Codec.Decrypt d=new Codec.Decrypt(new ByteArrayInputStream(broken),recovery,pass,null)){d.readAllBytes();throw new Exception("Tamper");}catch(IOException ok){}
  System.out.println("Tamper rejection PASS");
 }
}