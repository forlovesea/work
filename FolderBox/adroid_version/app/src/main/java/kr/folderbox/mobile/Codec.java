package kr.folderbox.mobile;
import java.io.*;
import java.util.*;
import java.security.*;
import java.security.spec.*;
import javax.crypto.*;
import javax.crypto.spec.*;
import java.nio.*;
import static java.nio.charset.StandardCharsets.UTF_8;

final class Codec {
 static final int BLOCK=1<<20;
 static final SecureRandom RNG=new SecureRandom();
 static final byte[] MAGIC="FBOX01".getBytes(UTF_8);
 static byte[] read(InputStream in,int n)throws IOException{
  byte[] a=new byte[n];new DataInputStream(in).readFully(a);return a;
 }
 static int number(byte[] b){return ByteBuffer.wrap(b).order(ByteOrder.LITTLE_ENDIAN).getInt();}
 static byte[] le(int n){return ByteBuffer.allocate(4).order(ByteOrder.LITTLE_ENDIAN).putInt(n).array();}
 static byte[] longLE(long n){return ByteBuffer.allocate(8).order(ByteOrder.LITTLE_ENDIAN).putLong(n).array();}
 static byte[] join(byte[]... parts){
  int n=0;for(byte[] p:parts)n+=p.length;
  byte[] b=new byte[n];n=0;for(byte[] p:parts){System.arraycopy(p,0,b,n,p.length);n+=p.length;}return b;
 }
 static byte[] hash(byte[] b)throws GeneralSecurityException{return MessageDigest.getInstance("SHA-256").digest(b);}
 static byte[] random(int n){byte[] a=new byte[n];RNG.nextBytes(a);return a;}
 static byte[] kdf(String pass,byte[] salt)throws GeneralSecurityException{
  if(pass==null)throw new GeneralSecurityException("암호가 필요합니다.");
  PBEKeySpec s=new PBEKeySpec(pass.toCharArray(),salt,600000,256);
  try{return SecretKeyFactory.getInstance("PBKDF2WithHmacSHA256").generateSecret(s).getEncoded();}finally{s.clearPassword();}
 }
 static byte[] aes(boolean enc,byte[] key,byte[] iv,byte[] input,byte[] aad)throws GeneralSecurityException{
  Cipher c=Cipher.getInstance("AES/GCM/NoPadding");
  c.init(enc?Cipher.ENCRYPT_MODE:Cipher.DECRYPT_MODE,new SecretKeySpec(key,"AES"),new GCMParameterSpec(128,iv));
  if(aad!=null)c.updateAAD(aad);
  return c.doFinal(input);
 }
 static byte[] rsa(byte[] recovery,String answer,byte[] bytes)throws Exception{
  ByteArrayInputStream in=new ByteArrayInputStream(recovery);
  int n=number(read(in,4));byte[] pub=read(in,n);
  KeyFactory factory=KeyFactory.getInstance("RSA");Key key;
  if(answer==null)key=factory.generatePublic(new X509EncodedKeySpec(pub));
  else{
   byte[] secret=kdf(answer,read(in,16)),nonce=read(in,12);
   byte[] pk=aes(false,secret,nonce,read(in,in.available()),null);
   try{key=factory.generatePrivate(new PKCS8EncodedKeySpec(pk));}finally{Arrays.fill(pk,(byte)0);Arrays.fill(secret,(byte)0);}
  }
  Cipher c=Cipher.getInstance("RSA/ECB/OAEPPadding");
  c.init(answer==null?Cipher.ENCRYPT_MODE:Cipher.DECRYPT_MODE,key,new OAEPParameterSpec("SHA-256","MGF1",MGF1ParameterSpec.SHA256,PSource.PSpecified.DEFAULT));
  return c.doFinal(bytes);
 }
 static byte[] header(OutputStream out,byte[] recovery,String password)throws Exception{
  byte[] key=random(32),salt=random(16),wrap=rsa(recovery,null,key);
  out.write(join(MAGIC,salt,wrap,aes(true,kdf(password,salt),new byte[12],key,wrap)));return key;
 }
 static byte[] unlock(InputStream in,byte[] recovery,String password,String answer)throws Exception{
  if(!Arrays.equals(MAGIC,read(in,6)))throw new IOException("지원하지 않는 잠금 파일입니다.");
  byte[] salt=read(in,16),wrap=read(in,384),enc=read(in,48);
  return answer==null?aes(false,kdf(password,salt),new byte[12],enc,wrap):rsa(recovery,answer,wrap);
 }
 static final class Encrypt extends OutputStream {
  final OutputStream out;final byte[] key;final byte[] buf=new byte[BLOCK];int pos;long seq;boolean closed;
  Encrypt(OutputStream out,byte[] recovery,String pass)throws Exception{this.out=out;key=header(out,recovery,pass);}
  public void write(int b)throws IOException{buf[pos++]=(byte)b;if(pos==BLOCK)block();}
  public void write(byte[] b,int off,int len)throws IOException{
   while(len>0){int n=Math.min(BLOCK-pos,len);System.arraycopy(b,off,buf,pos,n);pos+=n;off+=n;len-=n;if(pos==BLOCK)block();}
  }
  void block()throws IOException{
   try{
    byte[] enc=aes(true,key,Arrays.copyOf(longLE(seq++),12),Arrays.copyOf(buf,pos),null);
    out.write(le(pos));out.write(enc,pos,16);out.write(enc,0,pos);pos=0;
   }catch(GeneralSecurityException e){throw new IOException(e);}
  }
  public void close()throws IOException{
   if(closed)return;closed=true;
   try{if(pos>0)block();block();}finally{Arrays.fill(key,(byte)0);Arrays.fill(buf,(byte)0);out.close();}
  }
 }
 static final class Decrypt extends InputStream{
  final InputStream in;final byte[] key;long seq;int pos;byte[] data=new byte[0];boolean end;
  Decrypt(InputStream in,byte[] recovery,String pass,String answer)throws Exception{this.in=in;key=unlock(in,recovery,pass,answer);}
  boolean fill()throws IOException{
   if(end)return false;if(pos<data.length)return true;
   int n=number(Codec.read(in,4));if(n<0||n>BLOCK)throw new IOException("잘못된 암호화 블록입니다.");
   byte[] tag=Codec.read(in,16);
   try{data=aes(false,key,Arrays.copyOf(longLE(seq++),12),join(Codec.read(in,n),tag),null);}
   catch(GeneralSecurityException e){throw new IOException("파일 인증 실패",e);}
   pos=0;if(n==0){end=true;if(in.read()!=-1)throw new IOException("파일 끝이 손상되었습니다.");}
   return !end;
  }
  public int read()throws IOException{return fill()?data[pos++]&255:-1;}
  public int read(byte[] b,int off,int len)throws IOException{
   if(len==0)return 0;if(!fill())return -1;int n=Math.min(len,data.length-pos);
   System.arraycopy(data,pos,b,off,n);pos+=n;return n;
  }
  public void close()throws IOException{Arrays.fill(key,(byte)0);Arrays.fill(data,(byte)0);in.close();}
 }
 static String path(String name)throws IOException{
  name=name.replace('\\','/');if(name.endsWith("/"))name=name.substring(0,name.length()-1);
  if(name.isEmpty()||name.length()>4096||name.indexOf(0)>=0)throw new IOException("잘못된 경로");
  for(String part:name.split("/",-1))if(part.isEmpty()||part.equals(".")||part.equals("..")||part.indexOf(':')>=0)throw new IOException("안전하지 않은 경로");
  return name;
 }
}