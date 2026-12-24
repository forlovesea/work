package kr.folderbox.mobile;
import android.content.*;
import android.database.*;
import android.net.Uri;
import android.os.*;
import android.provider.OpenableColumns;
import android.webkit.MimeTypeMap;
import java.io.*;
import java.util.*;
public final class ViewProvider extends ContentProvider {
 private static final Map<Uri,File> grants=new HashMap<>();
 public boolean onCreate(){return true;}
 static synchronized Uri grant(File file,String name){
  Uri uri=new Uri.Builder().scheme("content").authority("kr.folderbox.mobile.view").appendPath(UUID.randomUUID().toString()).appendPath(name).build();
  grants.put(uri,file);return uri;
 }
 static synchronized void clear(Context c){
  for(Uri u:grants.keySet())c.revokeUriPermission(u,Intent.FLAG_GRANT_READ_URI_PERMISSION);
  grants.clear();
  File[] tmp=new File(c.getCacheDir(),"one-view").listFiles();
  if(tmp!=null)for(File f:tmp)f.delete();
 }
 static synchronized File file(Uri uri){return grants.get(uri);}
 public String getType(Uri uri){
  String n=uri.getLastPathSegment();String ext=n.substring(n.lastIndexOf('.')+1).toLowerCase(Locale.ROOT);
  String type=MimeTypeMap.getSingleton().getMimeTypeFromExtension(ext);return type==null?"application/octet-stream":type;
 }
 public ParcelFileDescriptor openFile(Uri uri,String mode)throws FileNotFoundException{
  File f=file(uri);if(f==null||!mode.equals("r"))throw new FileNotFoundException();
  return ParcelFileDescriptor.open(f,ParcelFileDescriptor.MODE_READ_ONLY);
 }
 public Cursor query(Uri uri,String[] cols,String sel,String[] args,String order){
  File f=file(uri);if(f==null)return null;
  if(cols==null)cols=new String[]{OpenableColumns.DISPLAY_NAME,OpenableColumns.SIZE};
  MatrixCursor c=new MatrixCursor(cols);MatrixCursor.RowBuilder r=c.newRow();
  for(String col:cols){if(col.equals(OpenableColumns.DISPLAY_NAME))r.add(uri.getLastPathSegment());else if(col.equals(OpenableColumns.SIZE))r.add(f.length());else r.add(null);}return c;
 }
 public int delete(Uri u,String a,String[] b){throw new UnsupportedOperationException();}
 public int update(Uri u,ContentValues v,String s,String[] b){throw new UnsupportedOperationException();}
 public Uri insert(Uri u,ContentValues v){throw new UnsupportedOperationException();}
}