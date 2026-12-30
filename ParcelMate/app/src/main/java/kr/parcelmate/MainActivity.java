package kr.parcelmate;
import android.app.*;
import android.content.*;
import android.content.pm.PackageManager;
import android.location.*;
import android.os.*;
import android.view.*;
import android.view.inputmethod.*;
import android.widget.*;
import android.graphics.*;
import android.graphics.drawable.*;
import android.net.Uri;
import android.provider.Settings;
import android.util.*;
import android.media.ExifInterface;
import org.json.*;
import java.io.*;
import java.util.*;
import java.util.concurrent.*;
import java.text.SimpleDateFormat;
import java.util.zip.*;
import static kr.parcelmate.Routes.*;

@SuppressWarnings("deprecation")
public class MainActivity extends Activity implements LocationListener {
    static final int NAVY=0xff102f3c,GREEN=0xff006d5b,MUTED=0xff465e68,PALE=0xffe2f4ee,BG=0xfff3f6f6,WHITE=Color.WHITE,RED=0xffae382d,AMBER=0xffffd378;
    static final int SCAN=71,PHOTO=72,IMPORT=73,FILE=74,EXPORT=75;
    Store s;boolean demo,loop,working,onlyOpen;int tab=0;
    String filter="";float density;
    ExecutorService io=Executors.newSingleThreadExecutor();
    LocationManager locations;Handler handler=new Handler(Looper.getMainLooper());
    Runnable permitted;
    long gpsRequest;
    FrameLayout frame;
    LinearLayout shell,body;
    String focus="";String primary;Runnable primaryAction;
    static void full(Activity a){
        if(a.isFinishing()||a.isDestroyed())return;
        View root=a.getWindow().peekDecorView();
        if(root==null||!root.isAttachedToWindow())return;
        try {
            if(Build.VERSION.SDK_INT>=30){
                WindowInsetsController ctrl=root.getWindowInsetsController();
                if(ctrl==null)return;
                ctrl.setSystemBarsBehavior(WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE);
                ctrl.hide(WindowInsets.Type.systemBars());
            }else root.setSystemUiVisibility(5894);
        }catch(RuntimeException unsupported){
            Log.w("ParcelMate","Immersive mode unavailable");
        }
    }
    public void onWindowFocusChanged(boolean yes){super.onWindowFocusChanged(yes);if(yes)full(this);}
    public void onCreate(Bundle b){
        super.onCreate(b);getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);density=getResources().getDisplayMetrics().density;
        locations=(LocationManager)getSystemService(LOCATION_SERVICE);
        demo=getSharedPreferences("prefs",0).getBoolean("demo",false);
        if(b!=null){tab=b.getInt("tab");loop=b.getBoolean("loop");}
        try{load();}catch(RuntimeException|LinkageError err){startupError(err);}
    }
    void startupError(Throwable err){
        StringBuilder info=new StringBuilder("배송별 "+BuildConfig.VERSION_NAME+" · Android "+Build.VERSION.SDK_INT+"\n"+getPackageName()+"\n"+err.getClass().getSimpleName());
        int n=0;
        for(StackTraceElement el:err.getStackTrace()){
            if(!el.getClassName().startsWith("kr.parcelmate."))continue;
            info.append("\n").append(el.getClassName().substring(14)).append(".").append(el.getMethodName()).append(" : ").append(el.getLineNumber());
            if(++n==4)break;
        }
        LinearLayout root=column();pad(root,24,48);root.setBackgroundColor(WHITE);
        txt(root,"시작 화면을 열 수 없습니다",20,NAVY,true);
        note(root,"주소와 사진은 삭제하지 않았습니다. 아래 오류 정보만 복사해 전달해 주세요.");
        txt(root,info.toString(),15,NAVY,false);
        Button copy=new Button(this);copy.setText("오류 정보 복사");
        copy.setOnClickListener(v->{((android.content.ClipboardManager)getSystemService(CLIPBOARD_SERVICE)).setPrimaryClip(ClipData.newPlainText("배송별 오류",info.toString()));toast("복사했습니다");});
        root.addView(copy);setContentView(root);
    }
    void load(){
        history.clear();
        s=new Store(this,demo?"practice":"today");
        try{s.load();}catch(Exception ex){fatal();return;}
        if(active())tab=2;else if(s.phase.equals("finished"))tab=3;
        render();
    }
    protected void onSaveInstanceState(Bundle b){super.onSaveInstanceState(b);b.putInt("tab",tab);b.putBoolean("loop",loop);}
    public void onConfigurationChanged(android.content.res.Configuration c){super.onConfigurationChanged(c);if(tab!=1)render();}
    protected void onDestroy(){stopGps();handler.removeCallbacksAndMessages(null);io.shutdown();super.onDestroy();}
    protected void onStop(){stopGps();super.onStop();}
    void fatal(){new AlertDialog.Builder(this).setTitle("저장소 오류").setMessage("기록 보호를 위해 작업을 멈췄습니다. 기기 저장 공간을 확인하세요.").setCancelable(false).setPositiveButton("닫기",(d,i)->finish()).show();}
    boolean save(){try{s.save();return true;}catch(Exception e){fatal();return false;}}
    long now(){return System.currentTimeMillis();}
    String fmt(long n,String pat){if(n==0)return "—";SimpleDateFormat f=new SimpleDateFormat(pat,Locale.KOREA);f.setTimeZone(TimeZone.getTimeZone("Asia/Seoul"));return f.format(new Date(n));}
    String date(){return fmt(now(),"yyyy-MM-dd");}
    String time(long n){return fmt(n,"HH:mm:ss");}
    String elapsed(long ms){return String.format(Locale.KOREA,"%02d:%02d:%02d",ms/3600000,ms/60000%60,ms/1000%60);}
    int dp(int i){return Math.round(i*density);}
    void toast(String v){Toast.makeText(this,v,Toast.LENGTH_SHORT).show();}
    void confirm(String title,String content,String action,Runnable yes){new AlertDialog.Builder(this).setTitle(title).setMessage(content).setNegativeButton("취소",null).setPositiveButton(action,(d,i)->yes.run()).show();}
    GradientDrawable bg(int color,int radius){GradientDrawable b=new GradientDrawable();b.setColor(color);b.setCornerRadius(dp(radius));return b;}
    LinearLayout column(){LinearLayout l=new LinearLayout(this);l.setOrientation(LinearLayout.VERTICAL);return l;}
    LinearLayout row(LinearLayout parent){LinearLayout l=new LinearLayout(this);l.setGravity(Gravity.CENTER_VERTICAL);parent.addView(l,-1,-2);return l;}
    void pad(View v,int x,int y){v.setPadding(dp(x),dp(y),dp(x),dp(y));}
    TextView txt(LinearLayout l,String v,int size,int color,boolean bold){
        TextView t=new TextView(this);t.setText(v);t.setTextColor(color);t.setTextSize(size);t.setIncludeFontPadding(true);
        if(bold)t.setTypeface(Typeface.DEFAULT_BOLD);pad(t,2,4);t.setLineSpacing(0,1.12f);
        l.addView(t,l.getOrientation()==LinearLayout.HORIZONTAL?new LinearLayout.LayoutParams(0,-2,1):new LinearLayout.LayoutParams(-1,-2));return t;
    }
    TextView note(LinearLayout p,String v){return txt(p,v,14,MUTED,false);}
    TextView heading(LinearLayout p,String v){TextView t=txt(p,v,19,NAVY,true);if(Build.VERSION.SDK_INT>=28)t.setAccessibilityHeading(true);t.setPadding(dp(3),dp(17),dp(3),dp(7));return t;}
    TextView btn(LinearLayout p,String title,int color,Runnable action){
        TextView v=new FieldUI.Action(this);v.setText(title);v.setTextColor((color==WHITE||color==PALE||color==AMBER)?NAVY:WHITE);
        v.setTextSize(color==GREEN?17:15);v.setTypeface(Typeface.DEFAULT_BOLD);
        p.addView(v,p.getOrientation()==LinearLayout.HORIZONTAL?new LinearLayout.LayoutParams(0,-2,1):new LinearLayout.LayoutParams(-1,-2));
        v.setGravity(Gravity.CENTER);pad(v,6,11);v.setMinHeight(dp(color==GREEN?56:50));FieldUI.press(v,bg(color,14));v.setFocusable(true);v.setClickable(true);
        ((LinearLayout.LayoutParams)v.getLayoutParams()).setMargins(dp(3),dp(5),dp(3),dp(4));
        v.setOnClickListener(q->{if(working){toast("저장 작업 중입니다");return;}v.performHapticFeedback(HapticFeedbackConstants.VIRTUAL_KEY);action.run();});return v;
    }
    LinearLayout card(LinearLayout p,int color){
        LinearLayout c=column();c.setBackground(bg(color,19));pad(c,15,13);
        LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-1,-2);lp.setMargins(dp(2),dp(6),dp(2),dp(6));p.addView(c,lp);return c;
    }
    EditText field(LinearLayout p,String hint,String value){EditText t=new EditText(this);t.setHint(hint);t.setContentDescription(hint);t.setMinHeight(dp(50));t.setText(value);t.setTextSize(16);t.setSingleLine();t.setTextColor(NAVY);t.setHintTextColor(MUTED);p.addView(t,-1,-2);return t;}
    boolean sorting(){return s.phase.equals("sorting")||s.phase.equals("adding");}
    boolean active(){return s.phase.equals("delivery");}
    int count(){return s.boxes.size();}
    int done(){return completeCount(s.boxes.values());}
    String status(){
        switch(s.phase){case "sorting":return "분류 중";case "adding":return "추가 분류 중";case "loaded":return "상차 준비";case "delivery":return "배송 중";case "finished":return "배송 완료";default:return "분류 대기";}
    }
    private final ArrayDeque<PageState> history=new ArrayDeque<>();
    private class PageState {
        final int page=tab;
        final String group=filter,focused=focus;
        final boolean open=onlyOpen;
    }
    void remember(){
        if(history.size()>=64)history.removeLast();
        history.push(new PageState());
    }
    void previous(){
        if(history.isEmpty()){firstPage();return;}
        PageState page=history.pop();
        tab=page.page;filter=page.group;onlyOpen=page.open;focus=page.focused;
        if(!filter.isEmpty()&&!groups(s.boxes.values()).containsKey(filter))filter="";
        render();
    }
    void firstPage(){history.clear();tab=0;filter="";onlyOpen=false;focus="";render();}
    void go(int n){
        if(tab!=n||!filter.isEmpty())remember();
        tab=n;filter="";onlyOpen=false;render();
    }
    TextView headerButton(LinearLayout top,String title,int color,Runnable action){
        TextView v=btn(top,title,WHITE,action);
        v.setTextColor(color);v.setTextSize(14);v.setMinHeight(dp(48));v.setMinWidth(dp(48));
        v.setGravity(Gravity.CENTER);pad(v,7,3);
        v.setLayoutParams(new LinearLayout.LayoutParams(-2,-2));
        return v;
    }
    void exitProgram(){
        if(working)return;
        stopGps();loop=false;permitted=null;handler.removeCallbacksAndMessages(null);
        if(save())finishAndRemoveTask();
    }
    void confirmReset(){
        if(working)return;
        AlertDialog d=new AlertDialog.Builder(this).setTitle("배송별을 초기화할까요?")
            .setMessage((demo?"연습 중에도 실제 배송 기록이 함께 삭제됩니다.\n\n":"")
                +"실제·연습 배송 기록, 불러온 주소 목록, 앱에 저장한 배송 사진과 설정을 모두 삭제합니다. 되돌릴 수 없습니다.\n\n내보낸 ZIP과 휴대폰의 원본 사진은 유지됩니다.")
            .setNegativeButton("취소",null).setPositiveButton("모두 삭제하고 초기화",(dialog,which)->resetProgram()).show();
        d.getButton(-1).setTextColor(RED);
    }
    boolean clearRecords(){
        boolean ok=getSharedPreferences("prefs",0).edit().clear().commit();
        for(String key:new String[]{"today","practice"}){
            Store blank=new Store(this,key);
            blank.file.delete();
            for(String suffix:new String[]{"",".bak",".new"}){
                File f=new File(getFilesDir(),key+".json"+suffix);
                if(f.exists()&&!f.delete())ok=false;
            }
        }
        String[] files=getFilesDir().list();
        if(files==null)return false;
        for(String name:files)if(name.equals("capture.jpg")||
            ((name.startsWith("proof-")||name.startsWith("practice-"))&&name.endsWith(".jpg"))){
            if(!deleteFile(name))ok=false;
        }
        return ok;
    }
    void resetProgram(){
        if(working)return;
        working=true;stopGps();permitted=null;handler.removeCallbacksAndMessages(null);
        AlertDialog progress=new AlertDialog.Builder(this).setMessage("배송 기록과 설정을 초기화하고 있습니다…")
            .setCancelable(false).show();
        io.execute(()->{
            boolean cleared;
            try{cleared=clearRecords();}catch(RuntimeException err){cleared=false;}
            final boolean success=cleared;
            runOnUiThread(()->{
                if(isDestroyed()||isFinishing())return;
                progress.dismiss();working=false;history.clear();tab=0;loop=false;onlyOpen=false;focus="";filter="";
                demo=getSharedPreferences("prefs",0).getBoolean("demo",false);
                load();
                if(success)toast("초기화했습니다");
                else new AlertDialog.Builder(this).setTitle("일부 항목을 삭제하지 못했습니다")
                    .setMessage("저장 공간을 확인하고 초기화를 다시 시도해 주세요.").setPositiveButton("확인",null).show();
            });
        });
    }
    void render(){
        primary=null;primaryAction=null;
        frame=new FrameLayout(this);frame.setBackgroundColor(BG);shell=column();frame.addView(shell,-1,-1);setContentView(frame);
        frame.setOnApplyWindowInsetsListener((v,in)->{
            if(Build.VERSION.SDK_INT>=30){Insets a=in.getInsets(WindowInsets.Type.displayCutout()|WindowInsets.Type.ime());v.setPadding(a.left,a.top,a.right,a.bottom);}return in;});
        LinearLayout top=row(shell);pad(top,8,1);top.setBackgroundColor(WHITE);
        TextView back=headerButton(top,"이전",NAVY,this::previous);
        back.setEnabled(!history.isEmpty()||tab!=0);
        if(!back.isEnabled())back.setAlpha(.45f);
        headerButton(top,"처음",GREEN,this::firstPage);
        TextView logo=txt(top,(demo?"연습 중":"배송별")+" v"+BuildConfig.VERSION_NAME,17,NAVY,true);
        logo.setGravity(Gravity.END|Gravity.CENTER_VERTICAL);
        if(getResources().getConfiguration().screenWidthDp>=560)txt(top,status(),14,GREEN,true);
        LinearLayout actions=row(shell);actions.setBackgroundColor(WHITE);
        TextView helpButton=btn(actions,"사용법",PALE,this::help);
        TextView reset=btn(actions,"초기화",WHITE,this::confirmReset);
        reset.setTextColor(RED);
        TextView quit=btn(actions,"프로그램 종료",WHITE,this::exitProgram);
        ((LinearLayout.LayoutParams)quit.getLayoutParams()).weight=1.55f;
        for(TextView action:new TextView[]{helpButton,reset,quit}){
            action.setMinHeight(dp(48));pad(action,2,1);
            action.setSingleLine(true);
            action.setAutoSizeTextTypeUniformWithConfiguration(10,15,1,TypedValue.COMPLEX_UNIT_SP);
            ((LinearLayout.LayoutParams)action.getLayoutParams()).setMargins(dp(2),0,dp(2),dp(2));
        }
        if(tab==1){body=column();shell.addView(body,new LinearLayout.LayoutParams(-1,0,1));mapPanel();}
        else{
            ScrollView scroll=new ScrollView(this);scroll.setFillViewport(true);
            shell.addView(scroll,new LinearLayout.LayoutParams(-1,0,1));body=column();
            int margin=Math.max(12,(getResources().getConfiguration().screenWidthDp-800)/2);
            pad(body,margin,12);scroll.addView(body,-1,-2);
            if(tab==0)home();else if(tab==2)delivery();else report();
        }
        if(primary!=null){
            LinearLayout dock=column();pad(dock,12,4);dock.setBackgroundColor(WHITE);shell.addView(dock,-1,-2);
            TextView action=btn(dock,primary,GREEN,primaryAction);
            if(primary.contains("스캔")){action.setCompoundDrawablePadding(dp(8));action.setCompoundDrawablesWithIntrinsicBounds(new FieldUI.Glyph(4,WHITE,dp(23)),null,null,null);action.setPadding(dp(22),dp(10),dp(22),dp(10));}
        }
        LinearLayout nav=row(shell);nav.setBackgroundColor(WHITE);pad(nav,5,2);
        String[] names={"분류","지도","배송","기록"};
        for(int j=0;j<4;j++){
            int n=j;TextView v=btn(nav,names[n],tab==n?PALE:WHITE,()->go(n));v.setTextSize(13);
            v.setSelected(tab==n);v.setTextColor(tab==n?GREEN:MUTED);
            v.setCompoundDrawablesWithIntrinsicBounds(null,new FieldUI.Glyph(n,tab==n?GREEN:MUTED,dp(22)),null,null);
            v.setCompoundDrawablePadding(dp(3));pad(v,1,6);
        }
    }
    void mainAction(String title,Runnable action){primary=title;primaryAction=action;}
    void summary(){
        String day=s.day.isEmpty()?date():s.day;
        LinearLayout panel=card(body,NAVY);int n=count(),d=done();
        if(s.phase.equals("ready")){
            txt(panel,"오늘도 안전하게",24,WHITE,true);
            txt(panel,"출발지를 정하고 송장을 스캔하면\n차에 싣는 순서까지 알려드려요.",15,0xffc4e2e3,false);
            return;
        }
        LinearLayout band=row(panel);
        LinearLayout left=column();band.addView(left,new LinearLayout.LayoutParams(0,-2,1));
        txt(left,day+"  ·  "+(demo?"연습":status()),14,0xffc5e5e4,true);
        if(sorting()){
            txt(left,n+"개 등록",27,WHITE,true);
            txt(left,"같은 송장은 한 번만 등록돼요.",14,0xffd1ede9,false);
        }else{
            txt(left,d==n?"모두 배송했어요":(n-d)+"개 남았어요",25,WHITE,true);
            txt(left,"전체 "+n+"개   ·   완료 "+d+"개",15,WHITE,false);
            FieldUI.Ring ring=new FieldUI.Ring(this,d,n);band.addView(ring,dp(74),dp(74));
            panel.setContentDescription("전체 "+n+"개, 완료 "+d+"개, 미완료 "+(n-d)+"개, 진행률 "+100*d/Math.max(1,n)+"퍼센트");
        }
        if(!day.equals(date()))txt(panel,"이전 작업일입니다. 기록에서 새 작업일을 시작하세요.",14,AMBER,true);
    }
    void home(){
        summary();
        if(s.phase.equals("ready")){
            LinearLayout a=card(body,WHITE);
            boolean set=valid(s.x,s.y);
            txt(a,set?"✓  출발지 설정 완료":"1    어디서 출발하세요?",18,NAVY,true);
            note(a,set?String.format(Locale.US,"%.5f, %.5f",s.x,s.y):"차에 물건을 싣는 곳을 선택하세요.");
            LinearLayout controls=row(a);
            btn(controls,set?"위치 다시 찾기":"현재 위치",PALE,this::gps);
            btn(controls,"직접 지정",PALE,()->position(null));
            LinearLayout b=card(body,WHITE);
            txt(b,"2    송장 준비",18,NAVY,true);
            note(b,"번호만 있는 송장은 받는 분 주소를 카메라로 읽어요. 주소 목록이 있으면 먼저 연결해 주세요.");
            btn(b,s.list.isEmpty()?"주소 목록 불러오기  ·  CSV":"✓  "+s.list.size()+"건 연결됨  ·  변경",PALE,this::importList);
            LinearLayout r=row(body);
            btn(r,"그룹 반경 "+s.radius+"m",WHITE,this::radius);
            btn(r,new String[]{"코드 자동 인식","바코드만","QR만"}[s.mode],WHITE,this::mode);
            ocrSetting();
            if(!demo)btn(body,"샘플 300개로 먼저 연습하기",WHITE,this::practice);
            else btn(body,"연습 끝내기",WHITE,this::exitPractice);
            if(set)mainAction("분류 시작",()->{s.phase="sorting";s.day=date();s.first=now();save();render();});
            else mainAction("현재 위치로 출발지 설정",this::gps);
            return;
        }
        if(sorting()){
            LinearLayout tools=row(body);
            btn(tools,new String[]{"자동 인식","바코드만","QR만"}[s.mode],WHITE,this::mode);
            btn(tools,"목록 "+s.list.size()+"건",WHITE,this::importList);
            btn(tools,"직접 입력",WHITE,this::manual);
            if(!s.phase.equals("adding")){
                LinearLayout r=row(body);btn(r,"출발지 변경",WHITE,()->position(null));btn(r,"반경 "+s.radius+"m",WHITE,this::radius);
            }
            {
                ocrSetting();
                long extra=s.boxes.values().stream().filter(b->b.group.isEmpty()).count();
                heading(body,"이번 분류  "+extra+"개");
                mainAction("송장 연속 스캔",()->{loop=true;lens(false);});
                btn(body,"분류 완료",AMBER,this::finishSort);
                note(body,"최근 등록 순서입니다. 잘못 찍은 택배를 누르면 제외할 수 있어요.");
                ArrayList<Box> arr=new ArrayList<>(s.boxes.values());Collections.reverse(arr);
                int visible=0;
                for(Box b:arr)if(b.group.isEmpty()){
                    if(++visible>25){btn(body,"등록 목록 전체 보기",WHITE,this::allBoxes);break;}
                    LinearLayout line=card(body,WHITE);txt(line,b.address,16,NAVY,true);note(line,b.code+"  ·  "+time(b.scanned));
                    line.setOnClickListener(v->confirm("분류에서 제외",b.code+"  "+b.address,"제외",()->{s.boxes.remove(b.code);save();render();}));
                }
            }
        }else{
            if(s.phase.equals("loaded"))mainAction("A그룹부터 배송 시작",this::start);
            else if(active())mainAction("배송 이어가기",()->go(2));
            else btn(body,"오늘 결과 보기",GREEN,()->go(3));
            if(!s.phase.equals("finished")){
                btn(body,"상차 확인  ·  송장으로 그룹 찾기",PALE,this::lookup);
                btn(body,"주소 또는 송장번호로 검색",WHITE,this::search);
            }
            btn(body,"＋  분류 추가",WHITE,this::addMore);
            LinearLayout loading=row(body);
            heading(loading,"차 안쪽부터 싣는 순서");
            btn(loading,"차량 택배 위치",PALE,this::showCargo);
            note(body,"가장 멀리 갈 그룹부터 싣고 A는 문 가까이에 두세요.");
            ArrayList<String> order=new ArrayList<>(groups(s.boxes.values()).keySet());Collections.reverse(order);
            LinearLayout panel=card(body,PALE);txt(panel,"안쪽   "+String.join("  ›  ",order)+"   문",17,GREEN,true);
            groupCards(true);
        }
        if(demo)btn(body,"연습 끝내고 내 기록으로",WHITE,this::exitPractice);
    }
    void showCargo(){
        LinearLayout content=column();
        pad(content,16,4);
        LinearLayout controls=row(content);
        Spinner make=new Spinner(this);
        make.setPrompt("제조사 선택");
        make.setAdapter(new ArrayAdapter<>(this,android.R.layout.simple_spinner_dropdown_item,
                new String[]{"기아","현대"}));
        controls.addView(make,new LinearLayout.LayoutParams(0,dp(50),1));
        RadioGroup modes=new RadioGroup(this);
        modes.setOrientation(LinearLayout.HORIZONTAL);
        for(String label:new String[]{"2D","3D"}){
            RadioButton mode=new RadioButton(this);
            mode.setId(View.generateViewId());
            mode.setText(label);
            modes.addView(mode,-2,dp(48));
        }
        modes.check(modes.getChildAt(0).getId());
        controls.addView(modes);
        Spinner vehicle=new Spinner(this,Spinner.MODE_DIALOG);
        vehicle.setPrompt("차종 선택");
        content.addView(vehicle,-1,dp(48));
        ScrollView scroll=new ScrollView(this);
        LinearLayout page=column();
        scroll.addView(page);
        content.addView(scroll,-1,-2);
        SharedPreferences sizes=getSharedPreferences("cargo_floor",MODE_PRIVATE);
        TextView hint=note(page,"");
        CargoView map=new CargoView(this,groups(s.boxes.values()));
        Runnable refresh=()->{
            Vehicle model=(Vehicle)vehicle.getSelectedItem();
            if(model==null)return;
            int width=sizes.getInt(model.name+".w",0),depth=sizes.getInt(model.name+".d",0);
            Vehicle.Floor floor=width>0 && depth>0?new Vehicle.Floor(width,depth,"내 실측값"):model.floor();
            map.setVehicle(model.layout,floor);
            hint.setText(floor==null?"차체 유형별 예시 · 내 차 치수를 입력하면 실제 바닥 비율로 표시합니다.":
                    floor.source+"\n폭 "+floor.width+" × 깊이 "+floor.depth+" mm");
        };
        btn(page,"내 차 적재 공간 설정",PALE,()->{
            Vehicle model=(Vehicle)vehicle.getSelectedItem();
            if(model==null)return;
            LinearLayout box=column();pad(box,20,6);
            note(box,"좌석을 고정한 뒤 바퀴 덮개 사이의 좁은 폭과 닫힌 뒷문에서 좌석까지의 깊이를 mm로 입력하세요.");
            Vehicle.Floor preset=model.floor();
            int w=sizes.getInt(model.name+".w",preset==null?0:preset.width);
            int d=sizes.getInt(model.name+".d",preset==null?0:preset.depth);
            note(box,"바닥 폭 (mm)");
            EditText width=field(box,"폭",w==0?"":String.valueOf(w));
            note(box,"바닥 깊이 (mm)");
            EditText depth=field(box,"깊이",d==0?"":String.valueOf(d));
            for(EditText input:new EditText[]{width,depth}){
                input.setInputType(android.text.InputType.TYPE_CLASS_NUMBER);
                input.setFilters(new android.text.InputFilter[]{new android.text.InputFilter.LengthFilter(5)});
            }
            AlertDialog dialog=new AlertDialog.Builder(this).setTitle(model.name+" 적재 공간").setView(box)
                    .setNegativeButton("취소",null).setNeutralButton("기본값",(dlg,i)->{
                        sizes.edit().remove(model.name+".w").remove(model.name+".d").apply();refresh.run();
                    }).setPositiveButton("저장",null).show();
            dialog.getButton(-1).setOnClickListener(v->{
                int x=Integer.parseInt("0"+width.getText()),y=Integer.parseInt("0"+depth.getText());
                if(x<300||x>3000){width.setError("300~3000 mm");return;}
                if(y<300||y>15000){depth.setError("300~15000 mm");return;}
                sizes.edit().putInt(model.name+".w",x).putInt(model.name+".d",y).apply();
                refresh.run();dialog.dismiss();
            });
        });
        HorizontalScrollView viewport=new HorizontalScrollView(this);
        viewport.setFillViewport(true);
        viewport.addView(map,-2,-2);
        page.addView(viewport,-1,-2);
        note(page,"앞쪽부터 싣고 A그룹은 문 가까이에 두세요. 구역과 상자 크기는 예시입니다.");
        vehicle.setOnItemSelectedListener(new AdapterView.OnItemSelectedListener(){
            public void onNothingSelected(AdapterView<?> parent){}
            public void onItemSelected(AdapterView<?> parent,View view,int index,long id){refresh.run();}
        });
        make.setOnItemSelectedListener(new AdapterView.OnItemSelectedListener(){
            public void onNothingSelected(AdapterView<?> parent){}
            public void onItemSelected(AdapterView<?> parent,View view,int index,long id){
                List<Vehicle> models=Vehicle.models(parent.getItemAtPosition(index).toString());
                ArrayAdapter<Vehicle> adapter=new ArrayAdapter<>(MainActivity.this,android.R.layout.simple_spinner_item,models);
                adapter.setDropDownViewResource(android.R.layout.simple_list_item_single_choice);
                vehicle.setAdapter(adapter);
            }
        });
        modes.setOnCheckedChangeListener((group,id)->map.setPerspective(id==group.getChildAt(1).getId()));
        new AlertDialog.Builder(this).setTitle("차량 택배 위치").setView(content)
                .setPositiveButton("닫기",null).show();
    }
    void allBoxes(){
        ArrayList<Box> items=new ArrayList<>();
        for(Box b:s.boxes.values())if(b.group.isEmpty())items.add(b);
        String[] labels=new String[items.size()];int i=0;
        for(Box b:items)labels[i++]=shortCode(b.code)+" · "+b.address;
        new AlertDialog.Builder(this).setTitle("등록한 택배 · 눌러서 제외").setItems(labels,(d,j)->{
            Box b=items.get(j);confirm("분류에서 제외",b.address,"제외",()->{s.boxes.remove(b.code);save();render();});
        }).setNegativeButton("닫기",null).show();
    }
    void lookup(){
        request(new String[]{"android.permission.CAMERA"},()->{
            loop=false;
            startActivityForResult(new Intent(this,Lens.class).putExtra("lookup",true).putExtra("practice",demo).putExtra("mode",s.mode).putExtra("label","상차 확인 · 송장을 비춰 주세요"),SCAN);
        });
    }
    void search(){
        LinearLayout container=column();pad(container,14,6);
        EditText q=field(container,"주소 또는 송장번호 일부","");
        ListView list=new ListView(this);container.addView(list,-1,dp(260));
        ArrayList<Box> items=new ArrayList<>();
        AlertDialog dialog=new AlertDialog.Builder(this).setTitle("택배 찾기").setView(container).setNegativeButton("닫기",null).create();
        Runnable refresh=()->{
            items.clear();ArrayList<String> labels=new ArrayList<>();
            String find=q.getText().toString().trim().replace(" ","").toLowerCase(Locale.ROOT);
            for(Box b:s.boxes.values())if((b.code+" "+b.address).replace(" ","").toLowerCase(Locale.ROOT).contains(find)){
                items.add(b);labels.add(b.group+" 그룹  ·  "+(b.completed()?"완료":"미완료")+"  ·  "+shortCode(b.code)+"\n"+b.address);
            }
            list.setAdapter(new ArrayAdapter<>(this,android.R.layout.simple_list_item_1,labels));
        };
        q.addTextChangedListener(new android.text.TextWatcher(){
            public void beforeTextChanged(CharSequence x,int a,int b,int c){}
            public void onTextChanged(CharSequence x,int a,int b,int c){}
            public void afterTextChanged(android.text.Editable x){refresh.run();}
        });
        list.setOnItemClickListener((v,w,i,id)->{Box b=items.get(i);dialog.dismiss();if(b.completed())proof(b);else detail(b.group);});
        refresh.run();dialog.show();
    }
    void groupCards(boolean reverse){
        TreeMap<String,List<Box>> gs=groups(s.boxes.values());List<String> keys=new ArrayList<>(gs.keySet());if(reverse)Collections.reverse(keys);
        if(!reverse&&active()&&keys.remove(s.selected))keys.add(0,s.selected);
        boolean wide=getResources().getConfiguration().screenWidthDp>=680&&getResources().getConfiguration().fontScale<=1.3f;
        LinearLayout line=null;int n=0;
        for(String g:keys){
            List<Box> arr=gs.get(g);int d=completeCount(arr),size=arr.size();
            if(!reverse&&onlyOpen&&d==size)continue;
            boolean current=active()&&g.equals(s.selected);
            LinearLayout host=body;
            if(wide){if(n++%2==0)line=row(body);host=column();line.addView(host,new LinearLayout.LayoutParams(0,-2,1));}
            LinearLayout c=card(host,current?PALE:WHITE);
            LinearLayout r=row(c);TextView badge=txt(r,g,21,WHITE,true);
            badge.setBackground(bg(current?GREEN:NAVY,14));badge.setGravity(Gravity.CENTER);badge.setLayoutParams(new LinearLayout.LayoutParams(dp(54),dp(54)));
            LinearLayout info=column();pad(info,10,0);r.addView(info,new LinearLayout.LayoutParams(0,-2,1));
            txt(info,(current?"배송 중  ·  ":"")+(d==size?"전체 완료":(size-d)+"개 남음"),17,current?GREEN:NAVY,true);
            note(info,"전체 "+size+"   완료 "+d+"   미완료 "+(size-d));
            ProgressBar bar=new ProgressBar(this,null,android.R.attr.progressBarStyleHorizontal);
            bar.setMax(size);bar.setProgress(d);bar.setProgressTintList(android.content.res.ColorStateList.valueOf(GREEN));c.addView(bar,-1,dp(12));
            Box first=arr.stream().min(Comparator.comparingDouble(b->dist(s.x,s.y,b.lat,b.lon))).get();
            TextView addr=note(c,first.address+"  ·  "+Math.round(dist(s.x,s.y,first.lat,first.lon))+"m");addr.setMaxLines(2);addr.setEllipsize(android.text.TextUtils.TruncateAt.END);
            FieldUI.press(c,bg(current?PALE:WHITE,19));
            c.setOnClickListener(v->detail(g));
            FieldUI.accessible(c,g+" 그룹 "+(current?"배송 중 ":"")+"전체 "+size+"개, 완료 "+d+"개, 미완료 "+(size-d)+"개. 주소 목록 열기");
        }
    }
    void detail(String g){if(tab!=2||!filter.equals(g))remember();focus=g;tab=2;filter=g;render();}
    void mode(){new AlertDialog.Builder(this).setTitle("코드 종류").setSingleChoiceItems(new String[]{"자동 인식","바코드만","QR 코드만"},s.mode,(d,i)->{s.mode=i;save();d.dismiss();render();}).show();}
    void radius(){int[] choices={80,150,250,400,700,1000,2000};new AlertDialog.Builder(this).setTitle("첫 배송지 중심 그룹 반경").setItems(new String[]{"80 m","150 m","250 m","400 m","700 m","1 km","2 km"},(d,i)->{s.radius=choices[i];save();render();}).show();}
    void finishSort(){
        if(count()==0){toast("택배를 먼저 등록하세요");return;}
        if(!valid(s.x,s.y)){gps();return;}
        if(s.phase.equals("adding")&&s.boxes.values().stream().noneMatch(b->b.group.isEmpty())){s.phase=s.dispatch==0?"loaded":done()==count()?"finished":"delivery";save();render();return;}
        boolean freeze=s.phase.equals("adding");
        assign(new ArrayList<>(s.boxes.values()),s.x,s.y,s.radius,freeze);
        s.end=now();s.phase=s.dispatch==0?"loaded":"delivery";s.selected=nextGroup();if(active())s.leg=now();
        save();go(0);
    }
    void addMore(){
        if(!s.pending.isEmpty()){toast("진행 중인 사진 등록을 먼저 마쳐 주세요");return;}
        confirm("분류 추가","상차한 그룹을 유지합니다. 추가 택배는 기존 그룹 중 가장 가까운 곳에 넣습니다. 분류 완료를 누르면 배송을 이어갑니다.","추가",()->{s.phase="adding";save();go(0);});
    }
    String nextGroup(){for(Map.Entry<String,List<Box>> e:groups(s.boxes.values()).entrySet())if(completeCount(e.getValue())<e.getValue().size())return e.getKey();return "";}
    void start(){s.phase="delivery";s.selected=nextGroup();s.dispatch=s.leg=now();save();go(2);}
    void practice(){
        demo=true;s=new Store(this,"practice");s.day=date();s.first=now();s.x=37.5665;s.y=126.978;s.phase="sorting";
        for(int i=0;i<300;i++){
            int j=i/20;String addr="연습마을 "+(j+1)+"단지 "+(101+i%10)+"동 "+(i%20+1)+"호";
            Box b=new Box(String.format(Locale.US,"TEST%03d",i+1),addr,s.x+.001+(j/5)*.005+(i%5)*.00012,s.y+.001+(j%5)*.006+(i%4)*.0001);
            b.scanned=now();s.boxes.put(b.code,b);
        }
        getSharedPreferences("prefs",0).edit().putBoolean("demo",true).apply();save();firstPage();
    }
    void exitPractice(){for(Box b:s.boxes.values())if(b.photo.startsWith("practice-"))deleteFile(b.photo);demo=false;getSharedPreferences("prefs",0).edit().putBoolean("demo",false).apply();tab=0;filter="";load();}

    void request(String[] perms,Runnable fn){
        if(checkSelfPermission(perms[0])==PackageManager.PERMISSION_GRANTED){fn.run();return;}
        permitted=fn;requestPermissions(perms,60);
    }
    public void onRequestPermissionsResult(int req,String[] names,int[] flags){
        super.onRequestPermissionsResult(req,names,flags);Runnable fn=permitted;permitted=null;
        boolean granted=flags.length>0&&flags[0]==PackageManager.PERMISSION_GRANTED;
        for(int i=0;i<flags.length;i++)if(names[i].equals("android.permission.ACCESS_COARSE_LOCATION")&&flags[i]==PackageManager.PERMISSION_GRANTED)granted=true;
        if(fn!=null&&granted)fn.run();
        else{loop=false;toast("권한이 없습니다. 직접 입력이나 파일 선택을 이용하세요.");}
    }
    void gps(){
        request(new String[]{"android.permission.ACCESS_FINE_LOCATION","android.permission.ACCESS_COARSE_LOCATION"},()->{
            stopGps();long id=gpsRequest=now();
            try{
                boolean enabled=false;
                for(String p:new String[]{"gps","network"})if(locations.isProviderEnabled(p)){locations.requestLocationUpdates(p,1000,0,this);enabled=true;}
                if(!enabled){toast("휴대폰 위치 서비스를 켜 주세요");startActivity(new Intent(Settings.ACTION_LOCATION_SOURCE_SETTINGS));return;}
                toast("출발 위치를 확인하고 있습니다");
                handler.postDelayed(()->{if(gpsRequest==id){stopGps();toast("위치를 찾지 못했습니다. 실외에서 재시도하거나 직접 지정하세요.");}},20000);
            }catch(Exception e){stopGps();toast("위치 정보 사용 불가");}
        });
    }
    void stopGps(){gpsRequest=0;try{locations.removeUpdates(this);}catch(Exception ignored){}}
    public void onProviderEnabled(String name){}public void onProviderDisabled(String name){}public void onStatusChanged(String n,int status,Bundle b){}
    public void onLocationChanged(Location l){
        if(gpsRequest==0||!valid(l.getLatitude(),l.getLongitude())||Math.abs(now()-l.getTime())>60000)return;
        stopGps();confirm("출발지 확인","위치 정확도 약 "+Math.round(l.getAccuracy())+"m\n"+l.getLatitude()+", "+l.getLongitude(),"이 위치 사용",()->{s.x=l.getLatitude();s.y=l.getLongitude();save();render();});
    }
    boolean autoOcr(){return getSharedPreferences("prefs",0).getBoolean("autoOcr",true);}
    void ocrSetting(){
        CheckBox check=new CheckBox(this);
        check.setText("주소가 없으면 한글 OCR 자동 인식");
        check.setTextSize(15);check.setTextColor(NAVY);check.setMinHeight(dp(50));check.setChecked(autoOcr());
        check.setOnCheckedChangeListener((v,on)->getSharedPreferences("prefs",0).edit().putBoolean("autoOcr",on).apply());
        body.addView(check,-1,-2);
    }
    void position(Box b){position(b,false);}
    void position(Box b,boolean resume){
        stopGps();LinearLayout p=column();pad(p,16,4);
        ScrollView dialogScroll=new ScrollView(this);dialogScroll.addView(p);
        if(b!=null){
            note(p,"받는 분 주소와 동·호수를 송장과 대조하세요.");
            if(valid(b.lat,b.lon))note(p,"기존 위치가 입력됐어요. 같은 건물인지 확인하세요.");
        }
        EditText a=field(p,"주소",b==null?"":b.address);
        if(b!=null){a.setSingleLine(false);a.setMaxLines(3);}
        double x=b==null?s.x:b.lat,y=b==null?s.y:b.lon;
        EditText la=field(p,"위도",x==0?"":""+x),lo=field(p,"경도",y==0?"":""+y);
        note(p,"주소 검색은 기기의 위치 검색 서비스에 주소를 전달합니다. 동·호수는 제외하고 검색하세요.");
        EditText street=field(p,"검색할 도로명과 건물 번호",b==null?"":KoreanAddress.street(b.address));
        if(b!=null){
            a.addTextChangedListener(new android.text.TextWatcher(){
                public void beforeTextChanged(CharSequence v,int i,int j,int k){}
                public void onTextChanged(CharSequence v,int i,int j,int k){}
                public void afterTextChanged(android.text.Editable v){
                    String road=KoreanAddress.street(v.toString());
                    if(!road.equals(street.getText().toString())){street.setText(road);la.setText("");lo.setText("");}
                }
            });
        }
        AlertDialog d=new AlertDialog.Builder(this).setTitle(b==null?"출발 위치":"주소 확인 · "+shortCode(b.code)).setView(dialogScroll).setNegativeButton("취소",(dd,j)->{loop=false;render();}).setPositiveButton(b==null?"확인":resume?"등록 후 계속":"등록",null).create();
        if(b!=null)btn(p,"카메라로 주소 다시 읽기",PALE,()->{
            request(new String[]{"android.permission.CAMERA"},()->{
                d.dismiss();loop=false;
                startActivityForResult(new Intent(this,Lens.class).putExtra("ocrCode",b.code).putExtra("resumeBatch",resume),SCAN);
            });
        });
        btn(p,"도로명 검색",PALE,()->{
            String q=street.getText().toString().trim();
            if(q.isEmpty()){toast("검색할 도로명과 건물 번호를 입력하세요");return;}
            toast("주소 검색 중");
            io.execute(()->{
                try{
                    List<Address> r=new Geocoder(this,Locale.KOREA).getFromLocationName(q,5);
                    if(r==null||r.isEmpty())throw new IOException();
                    ArrayList<String> choices=new ArrayList<>();for(Address v:r)choices.add(v.getAddressLine(0)+"\n"+v.getLatitude()+", "+v.getLongitude());
                    runOnUiThread(()->{if(d.isShowing())new AlertDialog.Builder(this).setTitle("위치 선택").setItems(choices.toArray(new String[0]),(dd,i)->{la.setText(""+r.get(i).getLatitude());lo.setText(""+r.get(i).getLongitude());if(a.length()==0){a.setText(q);la.setText(""+r.get(i).getLatitude());lo.setText(""+r.get(i).getLongitude());}}).show();});
                }catch(Exception e){runOnUiThread(()->toast("검색 결과가 없습니다. 지도 또는 좌표를 이용하세요."));}
            });
        });
        btn(p,"지도에서 선택",PALE,()->{
            Runnable show=()->{
                RouteMap map=new RouteMap(this,s,true,num(la),num(lo));map.setMinimumHeight(dp(300));
                AlertDialog m=new AlertDialog.Builder(this).setTitle("지점을 누르세요 · © OpenStreetMap").setView(map).setNegativeButton("취소",null).setPositiveButton("선택",(dd,i)->{if(valid(map.px,map.py)){la.setText(""+map.px);lo.setText(""+map.py);}}).create();m.show();
            };
            if(s.tiles)show.run();else enableMap(show);
        });
        d.show();d.getButton(-1).setOnClickListener(v->{
            double xx=num(la),yy=num(lo);
            if(!valid(xx,yy)){toast("위치 좌표를 확인하세요");return;}
            if(b==null){s.x=xx;s.y=yy;save();render();}
            else{b.address=a.getText().toString().trim();if(b.address.isEmpty())b.address=xx+", "+yy;b.lat=xx;b.lon=yy;loop=resume;accept(b);}
            d.dismiss();
        });
        d.setOnCancelListener(dd->{loop=false;render();});
    }
    double num(EditText a){try{return Double.parseDouble(a.getText().toString().trim());}catch(Exception e){return Double.NaN;}}
    void enableMap(Runnable next){
        confirm("도로 지도 사용","화면에 보이는 지역의 지도 타일을 OpenStreetMap에 요청합니다. 송장번호와 사진은 보내지 않습니다. 데이터 연결이 필요합니다.","사용",()->{s.tiles=true;save();next.run();});
    }
    TextView mapButton(FrameLayout surface,String title,int margin){
        TextView button=new FieldUI.Action(this);
        button.setText(title);button.setTextColor(NAVY);button.setGravity(Gravity.CENTER);
        button.setTypeface(Typeface.DEFAULT_BOLD);button.setSingleLine(true);
        button.setAutoSizeTextTypeUniformWithConfiguration(9,13,1,TypedValue.COMPLEX_UNIT_SP);
        button.setElevation(dp(4));button.setFocusable(true);
        FieldUI.press(button,bg(WHITE,34));
        FrameLayout.LayoutParams pin=new FrameLayout.LayoutParams(dp(64),dp(64),Gravity.END|Gravity.BOTTOM);
        pin.setMargins(0,0,dp(margin),dp(34));surface.addView(button,pin);
        return button;
    }
    void mapPanel(){
        pad(body,10,8);
        txt(body,"오늘 "+count()+"개  ·  완료 "+done()+"개  ·  남은 "+(count()-done())+"개",18,NAVY,true);
        RouteMap map=new RouteMap(this,s,false,0,0);
        ArrayList<Box> stops=new ArrayList<>();
        for(List<Box> at:map.stops.values()){
            Box next=at.get(0);
            for(Box item:at)if(!item.completed()){next=item;break;}
            stops.add(next);
        }
        stops.sort(Comparator.comparing(Box::completed));
        String initial=mapHint();
        LinearLayout summary=row(body);
        TextView label=note(summary,initial);
        TreeMap<String,Box> groupStops=new TreeMap<>(ORDER);
        for(Box b:stops)groupStops.putIfAbsent(b.group,b);
        TextView groupMenu=headerButton(summary,"그룹 "+groupStops.size()+" ▾",GREEN,()->{
            ArrayList<Box> items=new ArrayList<>(groupStops.values());
            String[] names=new String[items.size()+1];
            names[0]="전체 그룹";
            for(int i=0;i<items.size();i++){
                Box b=items.get(i);
                names[i+1]=(b.group.isEmpty()?"미분류":b.group+"그룹")+" · "+KoreanAddress.street(b.address);
            }
            new AlertDialog.Builder(this).setTitle("표시할 배송 그룹")
                    .setItems(names,(dialog,index)->map.parcels.selectGroup(index==0?null:items.get(index-1).group))
                    .setNegativeButton("닫기",null).show();
        });
        groupMenu.setVisibility(View.GONE);
        label.setMaxLines(2);label.setEllipsize(android.text.TextUtils.TruncateAt.END);
        FrameLayout surface=new FrameLayout(this);
        body.addView(surface,new LinearLayout.LayoutParams(-1,0,1));
        surface.addView(map,-1,-1);
        TextView locate=mapButton(surface,"현재위치",10);
        TextView deliveries=mapButton(surface,"배송위치",82);
        map.parcels=new DeliveryPins(map,stops,label);
        locate.setOnClickListener(v->{
            stopGps();
            if(!map.parcels.visible)label.setText("빨간 점은 현재위치 · 부채꼴은 휴대폰 방향");
            map.position.locate();
        });
        deliveries.setOnClickListener(v->{
            if(stops.isEmpty()){toast("위치가 등록된 배송지가 없습니다.");return;}
            boolean show=!map.parcels.visible;
            map.parcels.visible=show;
            groupMenu.setVisibility(show?View.VISIBLE:View.GONE);
            deliveries.setSelected(show);
            deliveries.setTextColor(show?WHITE:NAVY);
            FieldUI.press(deliveries,bg(show?GREEN:WHITE,34));
            if(show){
                stopGps();
                map.parcels.overview();
                map.position.locate(false);
            }else{
                map.parcels.stops.select(null);
                map.fit();map.invalidate();label.setText(mapHint());
            }
        });

        map.setContentDescription("배송 지도. 확대하면 배송 건물과 도로명을 표시합니다.");
        if(!stops.isEmpty()){
            LinearLayout actions=row(body);
            btn(actions,"이전",WHITE,()->focusMap(map,stops,label,-1)).setContentDescription("이전 배송지");
            btn(actions,"배송지",PALE,()->focusMap(map,stops,label,0));
            btn(actions,"다음",WHITE,()->focusMap(map,stops,label,1));
            btn(actions,"길찾기",PALE,()->navigate(map.parcels.destination()));
        }
        LinearLayout r=row(body);
        btn(r,"−",WHITE,()->map.zoom(-1)).setContentDescription("지도 축소");
        btn(r,"＋",WHITE,()->map.zoom(1)).setContentDescription("지도 확대");
        btn(r,"전체",WHITE,()->{if(map.parcels.visible)map.parcels.overview();else{map.fit();map.invalidate();label.setText(mapHint());}});
        TextView toggle=btn(r,s.tiles?"도로지도 ✓":"도로지도",PALE,()->{});
        Runnable refresh=()->{
            toggle.setText(s.tiles?"도로지도 ✓":"도로지도");
            if(map.target==null&&!map.parcels.visible)label.setText(mapHint());
            map.invalidate();
        };
        toggle.setOnClickListener(v->{if(s.tiles){s.tiles=false;save();refresh.run();}else enableMap(refresh);});
        ((LinearLayout.LayoutParams)toggle.getLayoutParams()).weight=1.8f;
    }
    String mapHint(){return s.tiles?"확대하면 건물명과 도로명 주소가 보여요":"지명과 주변 건물은 ‘도로지도’를 켜세요";}
    void focusMap(RouteMap map,List<Box> stops,TextView label,int delta){
        if(map.parcels.visible)stops=map.parcels.stops.current();
        int i=stops.indexOf(map.target);
        i=i<0?(delta<0?stops.size()-1:0):Math.floorMod(i+delta,stops.size());
        Box b=stops.get(i);
        map.focusStop(b);
        if(map.parcels.visible)return;
        label.setText((i+1)+"/"+stops.size()+"  "+(b.group.isEmpty()?"":b.group+"그룹  ")+KoreanAddress.street(b.address)+(KoreanAddress.mapTitle(b.address).equals(KoreanAddress.shortRoad(b.address))?"":"  "+KoreanAddress.mapTitle(b.address)));
    }
    void help(){new AlertDialog.Builder(this).setTitle("배송별  v"+BuildConfig.VERSION_NAME+"  ·  사용법").setMessage("출발지 설정 → 송장 스캔 → 분류 완료 → 먼 그룹부터 상차 → A부터 배송\n\n번호만 있으면 한글 OCR로 받는 분 주소를 읽습니다. 송장과 대조 후 도로명 검색으로 위치를 확인하세요. 택배사와 연동하지 않는 개인용 도구입니다.\n\nUTF-8 CSV 첫 줄\ncode,address,lat,lon\n\n예시\n001,연습로 1,37.566,126.978\n\n주소에 쉼표가 있으면 큰따옴표로 감싸세요. 위도·경도가 없으면 주소 검색 또는 지도 선택이 필요합니다.\n\nQR 예시\n001|연습로 1|37.566|126.978\n또는 같은 필드명의 JSON 객체\n\n송장번호만 있는 바코드와 QR은 목록에서 대조합니다. 택배사 비공개 코드 해독이나 서버 조회는 지원하지 않습니다.").setPositiveButton("닫기",null).show();}
    void importList(){
        Intent i=new Intent(Intent.ACTION_OPEN_DOCUMENT).setType("*/*").addCategory(Intent.CATEGORY_OPENABLE);startActivityForResult(i,IMPORT);
    }
    String shortCode(String id){return id.length()>28?id.substring(0,25)+"…":id;}
    void manual(){
        loop=false;LinearLayout p=column();pad(p,18,8);EditText code=field(p,"송장번호 또는 QR 내용","");
        new AlertDialog.Builder(this).setTitle("번호 입력").setView(p).setPositiveButton("확인",(d,i)->scan(code.getText().toString())).setNegativeButton("취소",null).show();
    }
    void lens(boolean photo){
        request(new String[]{"android.permission.CAMERA"},()->{
            Intent i=new Intent(this,Lens.class).putExtra("photo",photo).putExtra("mode",s.mode);
            Box b=s.boxes.get(s.pending);
            i.putExtra("sorting",sorting()).putExtra("autoOcr",autoOcr()).putExtra("batch",sorting()&&loop&&!photo).putExtra("practice",demo);
            i.putExtra("label",photo&&b!=null?b.address:sorting()?"분류  ·  "+count()+"개 등록":"배송 확인  ·  "+s.selected+" 그룹");
            startActivityForResult(i,photo?PHOTO:SCAN);
        });
    }
    static Box parse(Store s,String raw)throws Exception{
        String data=raw.trim();if(data.isEmpty()||data.length()>2048)throw new Exception();
        
        String id=data,addr="";double x=0,y=0;
        if(data.startsWith("{")){
            JSONObject o=new JSONObject(data);id=o.optString("code",o.optString("id",""));addr=o.optString("address","");x=o.optDouble("lat",0);y=o.optDouble("lon",o.optDouble("lng",0));
        }else if(data.contains("|")){
            String[] pair=data.split("\\|",-1);id=pair[0];addr=pair[1];if(pair.length==4){x=Double.parseDouble(pair[2]);y=Double.parseDouble(pair[3]);}
        }else if(data.matches(".*[가-힣]+(로|길|동|리)\\s*[0-9]+.*"))addr=data;
        id=id.trim();if(id.isEmpty())throw new Exception();
        Box known=existing(s.boxes,id);
        if(known!=null)return known;
        Box listed=existing(s.list,id);
        if(listed!=null)return listed;
        return new Box(id,addr,x,y);
    }
    void scan(String raw){
        Box b;
        try{b=parse(s,raw);}catch(Exception e){loop=false;toast("번호 또는 코드 형식을 확인하세요");render();return;}
        if(sorting()){
            if(s.boxes.containsKey(b.code)){loop=false;toast("이미 분류한 번호입니다 · "+shortCode(b.code));render();return;}
            if(!valid(b.lat,b.lon)||b.address.isEmpty()){
                for(Box prior:s.boxes.values())if(!b.address.isEmpty()&&prior.address.equals(b.address)){b.lat=prior.lat;b.lon=prior.lon;break;}
            }
            if(!valid(b.lat,b.lon)||b.address.isEmpty()){loop=false;position(new Box(b.code,b.address,b.lat,b.lon));return;}
            accept(b);
        }else if(active()){
            Box found=s.boxes.get(b.code);
            if(found==null){toast("분류 목록에 없는 택배입니다");return;}
            if(found.completed()){toast("이미 완료한 택배입니다");return;}
            if(!found.group.equals(s.selected)){toast(found.group+" 그룹 택배입니다. 현재 "+s.selected+" 그룹");return;}
            s.pending=found.code;save();go(2);
        }
    }
    void accept(Box a){
        Box b=new Box(a.code,a.address,a.lat,a.lon);b.scanned=now();s.boxes.put(b.code,b);
        if(!save())return;toast(count()+"개  ·  "+b.address);
        if(loop)handler.postDelayed(()->{if(hasWindowFocus()&&sorting()&&loop)lens(false);else render();},550);else render();
    }
    void delivery(){
        summary();
        if(s.phase.equals("loaded"))mainAction("A그룹부터 배송 시작",this::start);
        else if(sorting()||s.phase.equals("ready"))btn(body,"분류 화면으로",GREEN,()->go(0));
        Box pending=s.boxes.get(s.pending);
        if(active()&&pending!=null){
            LinearLayout c=card(body,PALE);txt(c,"코드 확인됨  ·  "+pending.group,15,GREEN,true);txt(c,pending.address,21,NAVY,true);note(c,shortCode(pending.code));
            mainAction("배송 위치 촬영",()->lens(true));btn(c,"사진 파일 등록",WHITE,()->startActivityForResult(new Intent(Intent.ACTION_OPEN_DOCUMENT).setType("image/*").addCategory(Intent.CATEGORY_OPENABLE),FILE));
            btn(c,"스캔 취소",WHITE,()->{s.pending="";save();render();});return;
        }
        if(active()){
            mainAction(s.selected+" 그룹  ·  배송 스캔",()->{loop=false;lens(false);});
            LinearLayout r=row(body);btn(r,"번호 입력",WHITE,this::manual);btn(r,"코드 종류",WHITE,this::mode);btn(r,"분류 추가",PALE,this::addMore);
        }
        if(s.phase.equals("finished"))btn(body,"오늘 결과 보기",GREEN,()->go(3));
        if(active()&&filter.isEmpty())btn(body,s.selected+" 그룹 주소 목록 보기",PALE,()->detail(s.selected));
        if(!s.boxes.isEmpty()&&!sorting()){
            LinearLayout tools=row(body);btn(tools,"주소·번호 검색",WHITE,this::search);
            btn(tools,onlyOpen?"전체 보기":"미완료만 보기",PALE,()->{onlyOpen=!onlyOpen;render();});
        }
        if(filter.isEmpty()){groupCards(false);return;}
        btn(body,"‹  전체 그룹",WHITE,()->go(2));heading(body,filter+" 그룹 배송지");
        List<Box> group=groups(s.boxes.values()).get(filter);if(group==null)return;
        Box last=null;for(Box a:s.boxes.values())if(a.completed()&&(last==null||a.done>last.done))last=a;
        double x=last==null?s.x:last.lat,y=last==null?s.y:last.lon;
        group.sort(Comparator.comparing(Box::completed).thenComparingDouble(a->dist(x,y,a.lat,a.lon)).thenComparing(a->KoreanAddress.building(a.address)).thenComparingInt(a->KoreanAddress.floor(a.address)).thenComparing(a->a.address));
        note(body,(last==null?"출발지":"직전 완료 지점")+"에서 가까운 미완료 주소순입니다.");
        if(onlyOpen&&completeCount(group)==group.size())note(body,"이 그룹에 남은 택배가 없습니다.");
        for(Box b:group){
            if(onlyOpen&&b.completed())continue;
            LinearLayout header=row(card(body,WHITE)),c=column();
            header.addView(c,new LinearLayout.LayoutParams(0,-2,1));
            TextView nav=btn(header,"네비게이션",GREEN,()->navigate(b));
            nav.setTextSize(14);
            nav.setLayoutParams(new LinearLayout.LayoutParams(dp(96),-2));
            nav.setContentDescription(b.address+" 네비게이션");
            txt(c,b.address,17,NAVY,true);
            txt(c,shortCode(b.code)+"  ·  "+(b.completed()?time(b.done)+" 완료":"미완료"),14,b.completed()?GREEN:MUTED,true);
            String action=b.completed()?"사진 보기":demo&&active()?"연습 스캔":"지도 앱에서 열기";
            txt(c,action+"  ›",14,GREEN,true);
            c.setOnClickListener(v->{if(b.completed())proof(b);else if(demo&&active())scan(b.code);else navigate(b);});
            FieldUI.accessible(c,b.address+" "+shortCode(b.code)+" "+action);
        }
    }
    void navigate(Box b){
        if(!valid(b.lat,b.lon)){toast("배송지 좌표를 먼저 등록해 주세요.");return;}
        String name=Uri.encode(b.address);
        String[] packages={"net.daum.android.map","com.nhn.android.nmap","com.skt.tmap.ku"};
        String[] labels={"카카오맵","네이버 지도","T맵","다른 지도 앱에서 열기"};
        String[] links={
            "kakaomap://route?ep="+b.lat+","+b.lon+"&by=CAR",
            "nmap://navigation?dlat="+b.lat+"&dlng="+b.lon+"&dname="+name+"&appname="+getPackageName(),
            "tmap://route?goalx="+b.lon+"&goaly="+b.lat+"&goalname="+name
        };
        boolean[] installed=new boolean[packages.length];
        for(int i=0;i<packages.length;i++){
            try{
                getPackageManager().getPackageInfo(packages[i],0);
                installed[i]=true;
            }catch(PackageManager.NameNotFoundException e){labels[i]+="  ·  설치";}
        }
        new AlertDialog.Builder(this).setTitle("네비게이션 선택\n"+b.address)
            .setItems(labels,(dialog,i)->{
                if(i<packages.length&&!installed[i]){
                    String id=packages[i];
                    if(!openLink("market://details?id="+id,"com.android.vending")&&
                       !openLink("https://play.google.com/store/apps/details?id="+id,null))
                        toast("설치 페이지를 열 수 없습니다.");
                    return;
                }
                if(i<packages.length&&openLink(links[i],packages[i]))return;
                String geo="geo:"+b.lat+","+b.lon+"?q="+b.lat+","+b.lon+"("+name+")";
                if(!openLink(geo,i<packages.length?packages[i]:null))
                    toast("지도를 열 수 없습니다. 다른 앱을 선택해 주세요.");
            }).setNegativeButton("취소",null).show();
    }
    boolean openLink(String uri,String pkg){
        try{
            Intent intent=new Intent(Intent.ACTION_VIEW,Uri.parse(uri));
            if(pkg!=null)intent.setPackage(pkg);
            else if(uri.startsWith("geo:"))intent=Intent.createChooser(intent,"지도 앱 선택");
            startActivity(intent);
            return true;
        }catch(ActivityNotFoundException|SecurityException e){return false;}
    }

    protected void onActivityResult(int code,int result,Intent data){
        super.onActivityResult(code,result,data);
        if(code==SCAN&&loop){
            try{s.load();}catch(Exception e){fatal();return;}
            loop=false;
            if(data!=null&&data.getBooleanExtra("finishSort",false)){finishSort();return;}
        }
        if(result!=RESULT_OK){loop=false;render();return;}
        if(code==SCAN&&data!=null&&data.hasExtra("ocrId")&&sorting()){
            String id=data.getStringExtra("ocrId"),addr=data.getStringExtra("address");
            if(existing(s.boxes,id)!=null){toast("이미 등록한 택배입니다");render();return;}
            Box proposed=new Box(id,addr,0,0);
            String road=KoreanAddress.building(addr);
            if(!road.isEmpty())for(Box prior:s.boxes.values()){
                if(road.equals(KoreanAddress.building(prior.address))){proposed.lat=prior.lat;proposed.lon=prior.lon;break;}
            }
            position(proposed,data.getBooleanExtra("resumeBatch",false));return;
        }
        if(code==SCAN&&data!=null){scan(data.getStringExtra("code"));return;}
        if(code==PHOTO||code==FILE){if(code==FILE&&(data==null||data.getData()==null)){toast("선택한 사진을 읽을 수 없습니다");return;}if(!s.pending.isEmpty())reviewPhoto(code==PHOTO?null:data.getData());return;}
        if(data==null||data.getData()==null)return;
        Uri uri=data.getData();
        if(code==IMPORT){
            try(InputStream in=getContentResolver().openInputStream(uri)){
                LinkedHashMap<String,Box> map=manifest(in);
                confirm("목록 "+map.size()+"건","기존 조회 목록을 교체합니다. 이미 분류한 택배는 그대로 유지됩니다.","불러오기",()->{s.list=map;save();render();});
            }catch(Exception e){toast("가져오기 실패 · "+e.getMessage());}
        }else if(code==EXPORT)export(uri);
    }
    void reviewPhoto(Uri src){
        Box b=s.boxes.get(s.pending);if(b==null||b.completed())return;
        working=true;toast("사진 확인 중");
        io.execute(()->{
            File f=new File(getFilesDir(),"capture.jpg");
            try{
                if(src!=null){
                    try(InputStream in=getContentResolver().openInputStream(src);OutputStream out=new FileOutputStream(f)){
                        byte[] buf=new byte[32768];int len,total=0;
                        while((len=in.read(buf))!=-1){total+=len;if(total>32000000)throw new IOException();out.write(buf,0,len);}
                    }
                }
                Bitmap bitmap=decode(f,1800);if(bitmap==null)throw new IOException();
                runOnUiThread(()->{
                    working=false;if(isFinishing()||isDestroyed())return;
                    ImageView image=new ImageView(this);image.setAdjustViewBounds(true);image.setMaxHeight(getResources().getDisplayMetrics().heightPixels/2);image.setImageBitmap(bitmap);
                    new AlertDialog.Builder(this).setTitle(b.address).setView(image).setMessage("놓은 위치와 주소가 맞는지 확인하세요.\n등록하면 현재 시각으로 완료됩니다.").setPositiveButton("사진 등록",(d,i)->complete(b,bitmap)).setNegativeButton("취소",(d,i)->f.delete()).setOnCancelListener(d->f.delete()).show();
                });
            }catch(Exception ex){runOnUiThread(()->{working=false;toast("사진을 읽을 수 없습니다. 다시 선택해 주세요.");});}
        });
    }
    Bitmap decode(File f,int limit)throws Exception{
        BitmapFactory.Options o=new BitmapFactory.Options();o.inJustDecodeBounds=true;BitmapFactory.decodeFile(f.getPath(),o);
        if(o.outWidth<=0||o.outHeight<=0)throw new IOException();
        o.inSampleSize=1;while(Math.max(o.outWidth,o.outHeight)/o.inSampleSize>limit)o.inSampleSize*=2;
        o.inJustDecodeBounds=false;Bitmap bmp=BitmapFactory.decodeFile(f.getPath(),o);
        int rotation=0;
        try{int rot=new ExifInterface(f.getPath()).getAttributeInt(ExifInterface.TAG_ORIENTATION,1);rotation=rot==6?90:rot==3?180:rot==8?270:0;}catch(Exception ignored){}
        if(rotation==0)return bmp;
        Matrix m=new Matrix();m.postRotate(rotation);return Bitmap.createBitmap(bmp,0,0,bmp.getWidth(),bmp.getHeight(),m,true);
    }
    void complete(Box b,Bitmap img){
        if(working||b.completed()||!s.pending.equals(b.code)||!active())return;
        working=true;
        String name=(demo?"practice-":"proof-")+UUID.randomUUID()+".jpg";
        io.execute(()->{
            try(FileOutputStream out=openFileOutput(name,MODE_PRIVATE)){
                if(!img.compress(Bitmap.CompressFormat.JPEG,88,out))throw new IOException();
                out.getFD().sync();
            }catch(Exception ex){deleteFile(name);runOnUiThread(()->{working=false;toast("저장 실패 · 남은 공간을 확인하세요");});return;}
            runOnUiThread(()->{
                working=false;deleteFile("capture.jpg");b.photo=name;b.done=now();b.start=s.leg;s.leg=b.done;s.pending="";
                String earlier=s.selected;s.selected=nextGroup();
                if(s.selected.isEmpty())s.phase="finished";
                if(!save())return;
                if(s.phase.equals("finished")){go(3);star();}
                else{if(!s.selected.equals(earlier))toast(earlier+" 완료! 다음은 "+s.selected+" 그룹");else toast("배송 완료 · "+time(b.done));detail(s.selected);}
            });
        });
    }
    void proof(Box b){
        try{
            ImageView im=new ImageView(this);im.setAdjustViewBounds(true);im.setMaxHeight(getResources().getDisplayMetrics().heightPixels/2);im.setImageBitmap(decode(new File(getFilesDir(),b.photo),1000));
            new AlertDialog.Builder(this).setTitle(b.address).setView(im).setMessage(time(b.done)+"  ·  "+elapsed(b.done-b.start)).setPositiveButton("닫기",null).show();
        }catch(Exception ex){toast("사진을 열 수 없습니다.");}
    }
    void star(){
        View v=new View(this){
            Paint paint=new Paint(Paint.ANTI_ALIAS_FLAG);
            protected void onDraw(Canvas c){
                c.drawColor(0xcc092b37);
                float x=getWidth()/2f,y=getHeight()/2f,r=Math.min(getWidth(),getHeight())*.47f;
                Path path=new Path();
                for(int i=0;i<10;i++){
                    double angle=Math.PI*i/5-Math.PI/2;float rad=i%2==0?r:r*.62f;
                    float u=x+(float)Math.cos(angle)*rad,w=y+(float)Math.sin(angle)*rad;
                    if(i==0)path.moveTo(u,w);else path.lineTo(u,w);
                }
                path.close();paint.setPathEffect(new CornerPathEffect(r*.09f));paint.setColor(AMBER);c.drawPath(path,paint);
                paint.setColor(NAVY);paint.setTextSize(r*.146f);paint.setTypeface(Typeface.DEFAULT_BOLD);paint.setTextAlign(Paint.Align.CENTER);
                c.drawText("오늘 택배 완료!",x,y,paint);paint.setTextSize(r*.112f);c.drawText(count()+"개 배송",x,y+r*.2f,paint);
            }
        };
        FrameLayout target=frame;target.addView(v,-1,-1);v.setClickable(true);v.announceForAccessibility("오늘 택배 "+count()+"개 배송 완료");v.setScaleX(.65f);v.setScaleY(.65f);
        v.animate().scaleX(1).scaleY(1).setInterpolator(new android.view.animation.OvershootInterpolator()).setDuration(360).start();
        v.postDelayed(()->v.animate().alpha(0).setDuration(250).withEndAction(()->target.removeView(v)).start(),2750);
    }
    void undo(){
        if(sorting()||!s.pending.isEmpty()){toast("진행 중인 등록을 마친 후 시도하세요");return;}
        Box b=s.boxes.values().stream().filter(Box::completed).max(Comparator.comparingLong(a->a.done)).orElse(null);
        if(b==null)return;
        confirm("최근 완료를 취소할까요?",b.group+" 그룹 · "+b.address+"\n"+time(b.done)+"에 등록한 사진이 삭제되고 다시 미완료로 돌아갑니다.","완료 취소",()->{
            String path=b.photo;
            b.photo="";b.start=b.done=0;s.selected=nextGroup();s.phase="delivery";s.leg=now();
            if(save()){deleteFile(path);detail(s.selected);toast("미완료로 되돌렸습니다");}
        });
    }
    void report(){
        summary();
        long[] stats=stats(s.boxes.values());LinearLayout c=card(body,WHITE);
        txt(c,"오늘의 배송 기록",20,NAVY,true);
        note(c,"분류 시작     "+time(s.first));note(c,"분류 종료     "+time(s.end));
        note(c,"배송 시작     "+time(s.dispatch));
        long last=0;for(Box b:s.boxes.values())last=Math.max(last,b.done);
        note(c,"최근 완료     "+time(last));
        txt(c,"최단   "+(done()==0?"—":elapsed(stats[0]))+"      최장   "+(done()==0?"—":elapsed(stats[1])),16,GREEN,true);
        note(c,"배송 시작 또는 직전 완료부터 사진 등록까지의 시간입니다. 이동과 대기가 포함됩니다. 추가 분류 후에는 다시 시작합니다.");
        if(demo)btn(body,"완료 별 미리보기",AMBER,this::star);
        note(body,"사진과 배송 정보는 이 기기에만 저장됩니다. 필요한 경우 배송사 앱에도 별도로 완료를 등록하세요.");
        if(done()>0)btn(body,"최근 완료 건 되돌리기",PALE,this::undo);
        btn(body,"기록과 사진 내보내기",WHITE,()->confirm("개인정보가 포함됩니다","암호화되지 않은 ZIP 파일에 주소, 송장번호와 사진이 포함됩니다. 개인 저장소를 선택하고 다른 사람에게 공유하지 마세요.","저장 위치 선택",()->startActivityForResult(new Intent(Intent.ACTION_CREATE_DOCUMENT).setType("application/zip").putExtra(Intent.EXTRA_TITLE,"ParcelMate-"+s.day+".zip"),EXPORT)));
        btn(body,"사용법과 버전  ·  v"+BuildConfig.VERSION_NAME,WHITE,this::help);
        btn(body,"개인정보 안내",WHITE,()->new AlertDialog.Builder(this).setTitle("내 배송 정보").setMessage("한글 OCR은 기기에서 처리하며 송장 영상은 저장하지 않습니다. Google ML Kit는 인식 성능과 사용 통계를 Google에 보낼 수 있습니다. 송장 이미지와 인식 텍스트는 이 통계에 포함되지 않습니다. 주소·송장·배송 사진은 기기에 저장됩니다. 계정이나 광고 추적이 없습니다. 도로 지도는 화면 지역을 OpenStreetMap에, 주소 검색은 입력한 도로명을 기기 검색 서비스에 전달합니다. 지도 앱 열기는 해당 좌표를 전달합니다. 새 작업일 시작 시 기존 작업을 지우며 내보낸 ZIP은 직접 삭제해야 합니다.").setPositiveButton("확인",null).show());
        if(demo)btn(body,"연습 종료",PALE,this::exitPractice);
        btn(body,"새 작업일 시작",WHITE,()->confirm("기존 작업 삭제","남은 택배 "+(count()-done())+"개를 포함한 현재 목록과 배송 사진을 삭제합니다. 필요하면 먼저 ZIP을 저장하세요.","삭제 후 새로 시작",()->{
            Store old=s;Store fresh=new Store(this,demo?"practice":"today");fresh.mode=old.mode;fresh.radius=old.radius;fresh.tiles=old.tiles;s=fresh;
            if(save()){for(Box b:old.boxes.values())if(!b.photo.isEmpty())deleteFile(b.photo);deleteFile("capture.jpg");firstPage();}
        }));
        groupCards(false);
    }
    void export(Uri uri){
        working=true;toast("기록과 배송 사진을 저장하고 있습니다");
        io.execute(()->{
            boolean ok=false;
            try(ZipOutputStream zip=new ZipOutputStream(getContentResolver().openOutputStream(uri))){
                zip.putNextEntry(new ZipEntry("deliveries.json"));
                JSONObject o=new JSONObject().put("workDay",s.day).put("sortStart",s.first).put("sortEnd",s.end).put("start",s.dispatch);
                JSONArray arr=new JSONArray();for(Box b:s.boxes.values())arr.put(new JSONObject().put("code",b.code).put("address",b.address).put("group",b.group).put("completed",b.completed()).put("time",fmt(b.done,"yyyy-MM-dd HH:mm:ss")).put("durationMs",b.done-b.start).put("photo",b.photo));
                zip.write(o.put("deliveries",arr).toString(2).getBytes("UTF-8"));zip.closeEntry();
                for(Box b:s.boxes.values())if(b.completed()){
                    zip.putNextEntry(new ZipEntry(b.photo));try(InputStream in=openFileInput(b.photo)){byte[] bytes=new byte[65536];int n;while((n=in.read(bytes))!=-1)zip.write(bytes,0,n);}zip.closeEntry();
                }
                zip.finish();ok=true;
            }catch(Exception e){ok=false;}
            final boolean success=ok;runOnUiThread(()->{working=false;toast(success?"ZIP 저장 완료":"저장 실패 · 공간을 확인하세요");});
        });
    }
    public void onBackPressed(){if(working)return;if(!history.isEmpty()||tab!=0)previous();else super.onBackPressed();}
}
