package kr.folderbox.mobile;
import android.app.*;
import android.content.*;
import android.content.pm.ServiceInfo;
import android.net.Uri;
import android.os.*;
import java.io.*;
import java.util.*;

public class TaskService extends Service {
 static final class Work {
  int mode,level;String pass,answer,selected;Uri source,dest,last;boolean direct,zip,remove;
  final Set<String> skip=new HashSet<>(),ext=new HashSet<>();
  Map<String,Uri> parts;Map<String,String> separate=new LinkedHashMap<>();
  final List<String> outputs=new ArrayList<>(),names=new ArrayList<>();
  volatile boolean cancelled,finished;volatile String phase="준비 중",current="",error="";
  volatile long total,done;File preview;
 }
 static volatile Work active;
 static final String CHANNEL="archive";
 public IBinder onBind(Intent i){return null;}
 public void onTimeout(int startId,int type){Work w=active;if(w!=null)w.cancelled=true;stopSelf();}
 public int onStartCommand(Intent i,int flags,int id){
  Work w=active;if(w==null||w.finished){stopSelf();return START_NOT_STICKY;}
  NotificationManager nm=getSystemService(NotificationManager.class);
  nm.createNotificationChannel(new NotificationChannel(CHANNEL,"백업 및 복원",NotificationManager.IMPORTANCE_LOW));
  PendingIntent open=PendingIntent.getActivity(this,0,new Intent(this,MainActivity.class),PendingIntent.FLAG_IMMUTABLE|PendingIntent.FLAG_UPDATE_CURRENT);
  Notification.Builder note=new Notification.Builder(this,CHANNEL).setSmallIcon(R.drawable.small).setContentTitle("FolderBox").setContentText("파일 작업 진행 중").setOngoing(true).setContentIntent(open);
  startForeground(72,note.build(),ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC);
  Handler handler=new Handler(Looper.getMainLooper());
  Runnable tick=new Runnable(){public void run(){if(!w.finished){nm.notify(72,note.setContentText(w.phase+"  ·  "+(w.done/1048576)+" MiB").build());handler.postDelayed(this,2000);}}};
  handler.postDelayed(tick,2000);
  new Thread(()->{
   PowerManager.WakeLock wake=getSystemService(PowerManager.class).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK,"FolderBox:backup");
   try{
    wake.acquire(6*3600000L);
    new Storage(this,w).execute();
   }catch(Exception|LinkageError e){
    if(w.preview!=null)w.preview.delete();
    w.error=w.cancelled?"작업이 중단되었습니다.":e instanceof java.security.GeneralSecurityException?"암호나 복구 답변이 맞지 않거나 파일이 손상되었습니다.":(e.getMessage()==null?e.toString():e.getMessage());
   }finally{
    if(wake.isHeld())wake.release();
    if(w.mode!=3||w.selected!=null||!w.error.isEmpty()){w.pass=null;w.answer=null;}w.separate.clear();
    handler.post(()->{handler.removeCallbacks(tick);stopForeground(STOP_FOREGROUND_REMOVE);stopSelf(id);w.finished=true;});
   }
  },"FolderBox-IO").start();
  return START_NOT_STICKY;
 }
}