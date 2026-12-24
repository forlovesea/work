package kr.folderbox.mobile;
import android.app.*;
import android.content.*;
import android.content.res.Configuration;
import android.graphics.*;
import android.graphics.drawable.*;
import android.net.Uri;
import android.os.*;
import android.provider.DocumentsContract;
import android.text.*;
import android.view.*;
import android.widget.*;
import java.io.*;
import java.time.LocalDate;
import java.util.*;
import java.util.concurrent.*;
import static kr.folderbox.mobile.TaskService.Work;

public final class MainActivity extends Activity {
 static final int BG=0xff101723,PANEL=0xff1c293c,INPUT=0xff111d2e,WHITE=0xffecf3fc,MINT=0xff47dbc4,MUTED=0xffafc1d7;
 static final int SRC=1,DST=2,FILE=3,PARTS=4;
 final Handler ui=new Handler(Looper.getMainLooper());
 final ExecutorService worker=Executors.newSingleThreadExecutor();
 LinearLayout root,layout,left,right,box;
 ScrollView scroll;TextView info,progress,sourceLabel,destLabel;
 Button[] tabs=new Button[3];Button run,cancel,showOutput;
 EditText pass,skip,extensions;CheckBox protect,direct,remove,once;
 Spinner type;
 ProgressBar meter;
 int mode;
 Uri source,dest,last;
 Map<String,Uri> parts;
 String sourceName="",destName="";
 final Map<String,String> separate=new LinkedHashMap<>();
 Work session;
 boolean alive;
 int dp(int n){return Math.round(n*getResources().getDisplayMetrics().density);}
 GradientDrawable shape(int color,int radius){GradientDrawable g=new GradientDrawable();g.setColor(color);g.setCornerRadius(dp(radius));return g;}
 LinearLayout line(int orient){LinearLayout l=new LinearLayout(this);l.setOrientation(orient);return l;}
 <T extends View>T add(LinearLayout parent,T v,int height,int top){
  LinearLayout.LayoutParams p=new LinearLayout.LayoutParams(-1,height<0?-2:dp(height));p.topMargin=dp(top);parent.addView(v,p);return v;
 }
 void weighted(LinearLayout l,View v,int margin){LinearLayout.LayoutParams p=new LinearLayout.LayoutParams(0,-2,1);p.leftMargin=dp(margin);l.addView(v,p);}
 TextView text(String label,int size,int color,boolean bold){
  TextView t=new TextView(this);t.setText(label);t.setTextSize(size);t.setTextColor(color);
  if(bold)t.setTypeface(Typeface.DEFAULT,Typeface.BOLD);t.setLineSpacing(dp(2),1);return t;
 }
 Button button(String title,boolean primary,Runnable execute){
  Button b=new Button(this);b.setText(title);b.setAllCaps(false);b.setTextSize(14);b.setTypeface(Typeface.DEFAULT,Typeface.BOLD);
  b.setMinWidth(0);b.setMinimumWidth(0);b.setMinHeight(dp(48));b.setPadding(dp(6),dp(9),dp(6),dp(9));
  style(b,primary);b.setOnClickListener(v->{try{execute.run();}catch(Exception e){problem(e);}});return b;
 }
 void style(Button b,boolean on){
  b.setBackground(new RippleDrawable(android.content.res.ColorStateList.valueOf(0x446bd8ce),shape(on?MINT:0xff2a3b52,12),null));b.setTextColor(on?BG:WHITE);
 }
 EditText field(LinearLayout l,String hint,boolean password){
  EditText t=new EditText(this);t.setTextSize(15);t.setHintTextColor(MUTED);t.setTextColor(WHITE);
  t.setBackground(shape(INPUT,10));t.setHint(hint);t.setGravity(Gravity.CENTER);t.setPadding(dp(10),dp(12),dp(10),dp(12));
  t.setSingleLine(true);t.setSaveEnabled(false);t.setMinimumHeight(dp(48));
  if(password)t.setInputType(InputType.TYPE_CLASS_TEXT|InputType.TYPE_TEXT_VARIATION_PASSWORD);
  add(l,t,-1,9);
  if(password){
   CheckBox c=check(l,"암호 보이기",false);
   c.setOnCheckedChangeListener((a,on)->{t.setTransformationMethod(on?null:android.text.method.PasswordTransformationMethod.getInstance());t.setSelection(t.length());});
   t.setTag(c);
  }
  return t;
 }
 CheckBox check(LinearLayout l,String label,boolean value){
  CheckBox c=new CheckBox(this);c.setText(label);c.setTextSize(14);c.setTextColor(WHITE);c.setChecked(value);c.setMinHeight(dp(46));return add(l,c,-1,2);
 }
 void heading(LinearLayout l,String t){add(l,text(t,17,WHITE,true),-1,5);}
 void hint(LinearLayout l,String t){add(l,text(t,13,MUTED,false),-1,8);}
 void note(String s){info.setText(s);}
 void problem(Throwable e){new AlertDialog.Builder(this).setTitle("FolderBox").setMessage(e.getMessage()==null?e.toString():e.getMessage()).setPositiveButton("확인",null).show();}
 void message(String s){Toast.makeText(this,s,Toast.LENGTH_LONG).show();}
 boolean busy(){return TaskService.active!=null;}
 protected void onCreate(Bundle state){
  super.onCreate(state);getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
  if(Build.VERSION.SDK_INT>=30)getWindow().setDecorFitsSystemWindows(false);
  root=line(LinearLayout.VERTICAL);root.setBackgroundColor(BG);
  if(Build.VERSION.SDK_INT>=30)root.setOnApplyWindowInsetsListener((v,w)->{
   android.graphics.Insets i=w.getInsets(WindowInsets.Type.systemBars()|WindowInsets.Type.displayCutout()|WindowInsets.Type.ime());
   v.setPadding(i.left,i.top,i.right,i.bottom);return w;
  });
  setContentView(root);
  LinearLayout header=line(0);header.setGravity(Gravity.CENTER_VERTICAL);header.setPadding(dp(16),dp(12),dp(16),dp(10));
  ImageView icon=new ImageView(this);icon.setImageResource(R.drawable.toolbox);header.addView(icon,dp(43),dp(43));
  weighted(header,text("FolderBox",24,MINT,true),9);
  String version="";try{version=getPackageManager().getPackageInfo(getPackageName(),0).versionName;}catch(Exception ignored){}
  header.addView(text("v"+version,13,MUTED,true));add(root,header,-1,0);
  LinearLayout nav=line(0);nav.setPadding(dp(14),0,dp(14),dp(8));add(root,nav,-1,0);
  String[] names={"폴더 잠금","백업","열기 · 복원"};
  for(int i=0;i<3;i++){final int j=i;tabs[i]=button(names[i],false,()->{if(!busy()&&mode!=j){source=null;sourceName="";parts=null;separate.clear();render(j);}});weighted(nav,tabs[i],i==0?0:6);}
  scroll=new ScrollView(this);scroll.setFillViewport(true);root.addView(scroll,new LinearLayout.LayoutParams(-1,0,1));
  box=line(1);box.setPadding(dp(14),dp(4),dp(14),dp(16));scroll.addView(box,new ScrollView.LayoutParams(-1,-2));
  render(state==null?0:state.getInt("tab",0));
  if(TaskService.active==null)ViewProvider.clear(this);
  if(Build.VERSION.SDK_INT>=33&&checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS)!=0)
   requestPermissions(new String[]{android.Manifest.permission.POST_NOTIFICATIONS},12);
 }
 protected void onSaveInstanceState(Bundle b){b.putInt("tab",mode);super.onSaveInstanceState(b);}
 public void onConfigurationChanged(Configuration config){super.onConfigurationChanged(config);arrange();}
 void arrange(){
  boolean wide=getResources().getConfiguration().screenWidthDp>=700;
  layout.setOrientation(wide?0:1);
  LinearLayout.LayoutParams a=new LinearLayout.LayoutParams(wide?0:-1,-2,wide?1:0);
  LinearLayout.LayoutParams b=new LinearLayout.LayoutParams(wide?0:-1,-2,wide?1:0);
  if(wide)b.leftMargin=dp(14);else b.topMargin=dp(12);
  left.setLayoutParams(a);right.setLayoutParams(b);
 }
 void render(int m){
  mode=m;box.removeAllViews();for(int i=0;i<3;i++)style(tabs[i],m==i);
  layout=line(1);add(box,layout,-1,4);left=line(1);right=line(1);
  for(LinearLayout card:new LinearLayout[]{left,right}){card.setPadding(dp(15),dp(12),dp(15),dp(16));card.setBackground(shape(PANEL,18));layout.addView(card);}
  arrange();heading(left,m==2?"01   파일 선택":"01   원본 폴더");
  sourceLabel=add(left,text("선택된 항목 없음",14,MUTED,false),-1,10);
  if(m==2){
   LinearLayout buttons=line(0);add(left,buttons,-1,10);
   weighted(buttons,button("파일 선택",false,()->pick(FILE)),0);weighted(buttons,button("분할 폴더",false,()->pick(PARTS)),8);
   hint(left,".folderbox · .lockbox · .fbb · .fbox · .zip\n분할 백업은 모든 조각이 있는 폴더를 선택하세요.");
  }else add(left,button("원본 폴더 선택",false,()->pick(SRC)),-1,10);
  add(left,text(m==2?"복원 위치":"저장 위치",16,WHITE,true),-1,20);
  destLabel=add(left,text(dest==null?"선택된 위치 없음":destName,14,MUTED,false),-1,8);
  add(left,button(m==2?"복원 폴더 선택":"저장 폴더 선택",false,()->pick(DST)),-1,10);
  if(m!=2)hint(left,"원본 폴더 밖에 저장하세요. 기기 저장소 사용을 권장합니다.");
  heading(right,m==0?"02   잠금 설정":m==1?"02   백업 설정":"02   열람 및 복원");
  if(m==0){
   direct=check(right,"바로 아래 파일만 잠금",false);
   hint(right,"기본은 하위 폴더까지 포함합니다. 별도 잠금한 폴더는 독립 파일로 저장합니다.");
   add(right,button("하위 폴더별 암호 설정",false,this::children),-1,8);
   pass=field(right,"기본 암호 4~20자",true);
   remove=check(right,"검증 후 원본 파일 삭제",false);
   hint(right,"끄면 원본이 남습니다. 켜면 파일을 휴지통 없이 삭제하며 폴더 구조는 남습니다.");
  }else if(m==1){
   type=new Spinner(this);ArrayAdapter<String> adapter=new ArrayAdapter<>(this,android.R.layout.simple_spinner_dropdown_item,new String[]{"용량별 자동 · ZSTD","빠르게 · ZSTD 3","고압축 · ZSTD 9","무압축 · FBB","호환 모드 · ZIP"});
   type.setAdapter(adapter);add(right,type,50,6);
   skip=field(right,"제외할 폴더명 또는 상대 경로",false);skip.setSingleLine(false);skip.setMaxLines(5);skip.setHorizontallyScrolling(false);skip.setVerticalScrollBarEnabled(true);
   hint(right,"폴더마다 줄을 바꿔 입력하세요.");
   extensions=field(right,"제외 확장자  tmp, log, bak",false);
   CheckBox git=check(right,"Git 경량 백업 · 캐시 폴더 제외",false);skip.setTag(git);
   protect=check(right,"백업 암호화",false);pass=field(right,"백업 암호 4~20자",true);
   protect.setOnCheckedChangeListener((b,v)->passwordVisible(v));passwordVisible(false);
  }else{
   pass=field(right,"암호가 없으면 비워 두세요",true);
   once=check(right,"잠금 파일 1회 열람",false);
   hint(right,"복원 시 새 폴더에 풀고 잠금 파일은 보존합니다. 1회 열람은 잠긴 ZIP 형식만 지원합니다.");
   add(right,button("관리자 문의",false,this::recover),-1,8);
  }
  run=add(box,button(m==0?"잠금 파일 만들기":m==1?"백업 시작":"열기 · 복원",true,()->start(null)),-1,15);
  progress=add(box,text("",14,MINT,true),-1,9);
  meter=add(box,new ProgressBar(this,null,android.R.attr.progressBarStyleHorizontal),9,6);meter.setMax(1000);
  cancel=add(box,button("작업 중단",false,()->{if(busy())TaskService.active.cancelled=true;}),-1,10);
  info=add(box,text("준비 완료",14,MUTED,false),-1,12);
  showOutput=add(box,button("저장 위치 열기",false,this::showDest),-1,10);showOutput.setVisibility(View.GONE);
  setWorking(busy());scroll.scrollTo(0,0);
 }
 void passwordVisible(boolean v){pass.setVisibility(v?0:8);((View)pass.getTag()).setVisibility(v?0:8);}
 void setWorking(boolean b){
  for(Button t:tabs)t.setEnabled(!b);
  run.setEnabled(!b);run.setAlpha(b?.5f:1f);
  progress.setVisibility(b?0:8);meter.setVisibility(b?0:8);cancel.setVisibility(b?0:8);
  enable(layout,!b);
 }
 void enable(View v,boolean on){v.setEnabled(on);if(v instanceof ViewGroup){ViewGroup g=(ViewGroup)v;for(int i=0;i<g.getChildCount();i++)enable(g.getChildAt(i),on);}}
 void pick(int req){
  if(busy())return;
  Intent i=new Intent(req==FILE?Intent.ACTION_OPEN_DOCUMENT:Intent.ACTION_OPEN_DOCUMENT_TREE);
  if(req==FILE)i.addCategory(Intent.CATEGORY_OPENABLE).setType("*/*");
  i.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION|Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION);
  if(req!=FILE)i.addFlags(Intent.FLAG_GRANT_WRITE_URI_PERMISSION);
  startActivityForResult(i,req);
 }
 protected void onActivityResult(int req,int result,Intent data){
  super.onActivityResult(req,result,data);
  if(result!=RESULT_OK||data==null||data.getData()==null||req<1||req>4)return;
  Uri u=data.getData();
  if(req==PARTS){
   load(u,false,list->{
    Map<String,Uri> all=new HashMap<>();List<String> files=new ArrayList<>();
    for(Storage.Node n:list)if(!n.dir){all.put(n.name,n.uri);if(n.name.toLowerCase(Locale.ROOT).endsWith(".fbb"))files.add(n.name);}
    if(files.isEmpty()){message("이 폴더에는 .fbb 파일이 없습니다.");return;}
    new AlertDialog.Builder(this).setTitle("첫 백업 파일 선택").setItems(files.toArray(new String[0]),(d,index)->{
     source=all.get(files.get(index));sourceLabel.setText(sourceName=files.get(index));parts=all;
    }).show();
   });return;
  }
  if(req==DST){dest=u;destLabel.setText(destName=Storage.label(getContentResolver(),Storage.tree(u)));return;}
  source=u;parts=null;separate.clear();
  sourceName=Storage.label(getContentResolver(),req==FILE?u:Storage.tree(u));sourceLabel.setText(sourceName);note("선택 완료");
 }
 interface Loaded{void ready(List<Storage.Node> nodes);}
 void load(Uri u,boolean onlyDirs,Loaded callback){
  note("목록을 확인하고 있습니다.");
  worker.execute(()->{try{List<Storage.Node> nodes=Storage.children(getContentResolver(),Storage.tree(u));
   if(onlyDirs)nodes.removeIf(n->!n.dir);
   ui.post(()->{if(!isDestroyed()&&(!onlyDirs||u.equals(source))){note("목록 확인 완료");callback.ready(nodes);}});
  }catch(Exception e){ui.post(()->{if(!isDestroyed())problem(e);});}});
 }
 void children(){
  if(source==null){message("먼저 원본 폴더를 선택하세요.");return;}
  load(source,true,nodes->{
   if(nodes.isEmpty()){message("하위 폴더가 없습니다.");return;}
   String[] labels=new String[nodes.size()];boolean[] on=new boolean[nodes.size()];
   for(int i=0;i<on.length;i++){labels[i]=nodes.get(i).name;on[i]=separate.containsKey(labels[i]);}
   new AlertDialog.Builder(this).setTitle("따로 잠글 하위 폴더").setMultiChoiceItems(labels,on,(d,i,b)->on[i]=b)
    .setPositiveButton("암호 지정",(d,j)->individual(labels,on,0,new LinkedHashMap<>())).setNegativeButton("취소",null).show();
  });
 }
 void individual(String[] names,boolean[] on,int index,Map<String,String> pending){
  while(index<on.length&&!on[index])index++;
  if(index==on.length){separate.clear();separate.putAll(pending);note("별도 잠금 "+separate.size()+"개");return;}
  final int j=index;
  LinearLayout panel=line(1);panel.setPadding(dp(20),0,dp(20),0);
  EditText p=field(panel,"비워 두면 기본 암호 사용",true);
  AlertDialog d=new AlertDialog.Builder(this).setTitle(names[j]).setView(panel).setPositiveButton("다음",null).setNegativeButton("취소",null).show();
  d.getButton(-1).setOnClickListener(v->{String key=p.getText().toString();if(!key.isEmpty()&&!valid(key))return;pending.put(names[j],key);d.dismiss();individual(names,on,j+1,pending);});
 }
 boolean valid(String s){
  android.icu.text.BreakIterator b=android.icu.text.BreakIterator.getCharacterInstance();b.setText(s);int n=0;
  for(int i=b.first();(i=b.next())!=android.icu.text.BreakIterator.DONE;)n++;
  if(n<4||n>20){message("암호를 4~20자로 입력하세요.");return false;}return true;
 }
 void recover(){
  if(source==null){message("복원할 파일을 선택하세요.");return;}
  SharedPreferences prefs=getSharedPreferences("recovery",0);
  if(LocalDate.now().toString().equals(prefs.getString("blocked",""))){message("내일 다시 시도하세요.");return;}
  LinearLayout p=line(1);p.setPadding(dp(18),0,dp(18),0);ScrollView s=new ScrollView(this);s.addView(p);
  String[] names={"이름","전화번호","이메일 주소","혈액형","발 사이즈"};EditText[] fields=new EditText[5];
  for(int i=0;i<5;i++)fields[i]=field(p,names[i],false);
  hint(p,"오답이면 다음 날부터 다시 시도할 수 있습니다.");
  AlertDialog dialog=new AlertDialog.Builder(this).setTitle("관리자 문의").setView(s).setPositiveButton("확인",null).setNegativeButton("취소",null).show();
  dialog.getButton(-1).setOnClickListener(v->{
   String[] a=new String[5];for(int j=0;j<5;j++){a[j]=fields[j].getText().toString().trim();if(a[j].isEmpty()){message("답변을 모두 입력하세요.");return;}}
   a[1]=a[1].replace("-","");a[3]=a[3].toUpperCase(Locale.ROOT);String answer=String.join("|",a);
   v.setEnabled(false);dialog.setCancelable(false);dialog.getButton(-2).setEnabled(false);
   worker.execute(()->{try{
    Storage st=new Storage(this,new Work());byte[] test=Codec.random(32);
    if(!Arrays.equals(test,Codec.rsa(st.recovery,answer,Codec.rsa(st.recovery,null,test))))throw new java.security.GeneralSecurityException();
    ui.post(()->{if(!isDestroyed()){dialog.dismiss();start(answer);}});
   }catch(Exception e){
    if(e instanceof javax.crypto.BadPaddingException)prefs.edit().putString("blocked",LocalDate.now().toString()).apply();
    ui.post(()->{if(!isDestroyed()){dialog.dismiss();message(e instanceof javax.crypto.BadPaddingException?"답변이 틀렸습니다. 내일 다시 시도하세요.":"복구 키 확인 실패");}});
   }});
  });
 }
 void start(String answer){
  if(busy())return;
  if(source==null){message("원본을 먼저 선택하세요.");return;}
  Work w=new Work();w.mode=mode==2&&once.isChecked()?3:mode;w.source=source;w.dest=dest;w.parts=parts;
  if(w.mode!=3&&dest==null){message("저장 또는 복원 위치를 선택하세요.");return;}
  String key=pass.getText().toString();w.answer=answer;
  if(mode==0||(mode==1&&protect.isChecked())){if(!valid(key))return;w.pass=key;}
  if(mode==2)w.pass=key.isEmpty()?null:key;
  if(mode==0){
   w.direct=direct.isChecked();w.remove=remove.isChecked();
   for(Map.Entry<String,String> item:separate.entrySet())w.separate.put(item.getKey(),item.getValue().isEmpty()?key:item.getValue());
  }else if(mode==1){
   int choice=type.getSelectedItemPosition();w.level=new int[]{-1,3,9,0,0}[choice];w.zip=choice==4;
   for(String part:skip.getText().toString().split("\n"))if(!part.trim().isEmpty())w.skip.add(part.trim().toLowerCase(Locale.ROOT));
   if(((CheckBox)skip.getTag()).isChecked())Collections.addAll(w.skip,"obj","testbin","__pycache__",".pytest_cache",".vs");
   for(String part:extensions.getText().toString().split("[,;\\s]+")){part=part.replaceFirst("^\\*?\\.","");if(!part.isEmpty())w.ext.add(part.toLowerCase(Locale.ROOT));}
  }
  if(w.remove)new AlertDialog.Builder(this).setTitle("원본 파일 삭제 확인").setMessage(sourceName+"\n\n"+(w.direct?"직속 파일과 별도 선택한 하위 폴더":"하위 폴더 포함")+"\n검증한 원본 파일은 휴지통을 거치지 않고 삭제됩니다. 별도 백업을 권장합니다.")
   .setNegativeButton("취소",null).setPositiveButton("검증 후 삭제",(d,i)->submit(w)).show();
  else submit(w);
 }
 void submit(Work w){
  if(busy())return;
  pass.setText("");separate.clear();last=null;showOutput.setVisibility(8);
  setWorking(true);note("작업을 준비합니다.");TaskService.active=w;
  try{startForegroundService(new Intent(this,TaskService.class));scroll.post(()->scroll.fullScroll(View.FOCUS_DOWN));}
  catch(Exception e){TaskService.active=null;setWorking(false);problem(e);}
  monitor();
 }
 void monitor(){
  ui.removeCallbacks(poll);if(!alive)return;
  Work w=TaskService.active;if(w==null)return;
  if(!w.finished){
   setWorking(true);long done=w.done,total=w.total;meter.setIndeterminate(total<=0);
   if(total>0)meter.setProgress((int)Math.min(1000,1000d*done/total));
   progress.setText(w.phase+"   ·   "+android.text.format.Formatter.formatFileSize(this,done)+(total>0?" / "+android.text.format.Formatter.formatFileSize(this,total):""));
   note(w.current);ui.postDelayed(poll,350);return;
  }
  TaskService.active=null;setWorking(false);last=w.last;
  String files=String.join("\n",w.outputs);
  if(!w.error.isEmpty()){note(w.error+"\n"+files+(w.mode==2?"\n복원 도중 중단된 경우 선택 위치의 .partial 폴더를 확인하세요.":""));return;}
  if(w.mode==3){
   if(w.selected==null){session=w;note("1회 열람 중");viewList();}
   else launchFile(w);
   return;
  }
  note("완료   ·   "+destName+"\n"+files+(w.mode==0&&!w.remove?"\n원본 파일도 그대로 남아 있습니다.":""));
  if(w.dest!=null){dest=w.dest;showOutput.setVisibility(0);}
 }
 final Runnable poll=this::monitor;
 void showDest(){
  try{startActivity(new Intent(Intent.ACTION_VIEW).setDataAndType(Storage.tree(dest),Storage.DIR).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION));}
  catch(Exception e){Intent i=new Intent(Intent.ACTION_OPEN_DOCUMENT_TREE);i.putExtra(DocumentsContract.EXTRA_INITIAL_URI,Storage.tree(dest));startActivityForResult(i,77);}
 }
 void viewList(){
  if(session.names.isEmpty()){message("빈 폴더입니다.");endView();return;}
  AlertDialog d=new AlertDialog.Builder(this).setTitle("1회 열람  ·  읽기 전용").setAdapter(new ArrayAdapter<>(this,android.R.layout.simple_list_item_1,session.names),null).setNegativeButton("열람 종료",null).show();
  d.setOnDismissListener(x->endView());
  d.getListView().setOnItemClickListener((p,v,i,id)->{
   if(busy())return;
   Work w=new Work();w.source=session.source;w.pass=session.pass;w.answer=session.answer;w.mode=3;
   w.selected=session.names.get(i);File tmp=new File(getCacheDir(),"one-view");tmp.mkdirs();w.preview=new File(tmp,UUID.randomUUID().toString());
   message("선택한 파일을 준비합니다.");submit(w);
  });
 }
 void launchFile(Work w){
  if(session==null){w.preview.delete();return;}
  Uri uri=ViewProvider.grant(w.preview,new File(w.selected).getName());
  try{Intent i=new Intent(Intent.ACTION_VIEW).setDataAndType(uri,getContentResolver().getType(uri)).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
   startActivity(Intent.createChooser(i,"읽기 전용으로 열기"));}
  catch(Exception e){message("연결된 앱을 찾지 못했습니다.");}
 }
 void endView(){if(session!=null){session.pass=null;session.answer=null;}session=null;if(busy())TaskService.active.cancelled=true;ViewProvider.clear(this);note("열람 종료");}
 protected void onResume(){super.onResume();alive=true;monitor();}
 protected void onPause(){alive=false;ui.removeCallbacks(poll);super.onPause();}
 protected void onDestroy(){worker.shutdownNow();if(session!=null)endView();super.onDestroy();}
}