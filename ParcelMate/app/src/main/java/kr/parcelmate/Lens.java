package kr.parcelmate;
import android.app.*;
import android.os.*;
import android.view.*;
import android.graphics.*;
import android.hardware.Camera;
import android.content.*;
import android.widget.*;
import java.util.*;
import java.io.*;
import java.util.concurrent.*;
import com.google.zxing.*;
import com.google.zxing.common.HybridBinarizer;

@SuppressWarnings("deprecation")
public class Lens extends Activity implements SurfaceHolder.Callback,Camera.PreviewCallback{
    HangulReader korean;
    Button shoot;
    String tracking="",previous="";
    long nextFrame;
    int attempts,turn;
    boolean awaiting;
    Store state;boolean lookup;
    Camera cam; SurfaceView view; TextView hint; boolean photo,busy,ready; volatile boolean reading;
    int mode,rotation,number;String last="";long lastTime;
    ExecutorService scan=Executors.newSingleThreadExecutor();
    MultiFormatReader reader=new MultiFormatReader();
    @Override public void onWindowFocusChanged(boolean focused){super.onWindowFocusChanged(focused);if(focused)MainActivity.full(this);}
    @Override public void onCreate(Bundle b){
        super.onCreate(b);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE|WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        lookup=getIntent().getBooleanExtra("lookup",false);
        photo=getIntent().getBooleanExtra("photo",false);mode=getIntent().getIntExtra("mode",0);
        ArrayList<BarcodeFormat> formats=new ArrayList<>();
        if(mode!=1)formats.add(BarcodeFormat.QR_CODE);
        if(mode!=2)Collections.addAll(formats,BarcodeFormat.CODE_128,BarcodeFormat.CODE_39,BarcodeFormat.CODE_93,BarcodeFormat.ITF,BarcodeFormat.CODABAR,BarcodeFormat.EAN_8,BarcodeFormat.EAN_13,BarcodeFormat.UPC_A,BarcodeFormat.UPC_E);
        Map<DecodeHintType,Object> opts=new EnumMap<>(DecodeHintType.class);
        opts.put(DecodeHintType.POSSIBLE_FORMATS,formats);reader.setHints(opts);
        if(lookup||getIntent().getBooleanExtra("sorting",false)||getIntent().getBooleanExtra("batch",false)){
            state=new Store(this,getIntent().getBooleanExtra("practice",false)?"practice":"today");
            try{state.load();}catch(Exception e){finish();return;}
        }
        FrameLayout root=new FrameLayout(this);root.setBackgroundColor(Color.BLACK);
        view=new SurfaceView(this);root.addView(view);view.getHolder().addCallback(this);
        if(!photo)root.addView(new FieldUI.Target(this),new FrameLayout.LayoutParams(-1,-1));
        hint=new TextView(this);hint.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);hint.setTextColor(Color.WHITE);hint.setTextSize(18);hint.setGravity(Gravity.CENTER);hint.setBackgroundColor(0x99000000);hint.setPadding(dp(16),dp(40),dp(16),dp(22));
        hint.setText(photo?"놓은 위치가 보이도록 촬영하세요\n"+getIntent().getStringExtra("label"):getIntent().getStringExtra("label")+"\n"+new String[]{"바코드 + QR","바코드 전용","QR 전용"}[mode]+"  ·  화면 안에 한 장만");
        root.addView(hint,new FrameLayout.LayoutParams(-1,-2,Gravity.TOP));
        LinearLayout actions=new LinearLayout(this);actions.setBackgroundColor(0xee102f3c);actions.setPadding(dp(10),dp(14),dp(10),dp(26));
        Button close=new Button(this);close.setText("닫기");close.setOnClickListener(v->finish());actions.addView(close);
        Button flash=new Button(this);flash.setText("조명");flash.setOnClickListener(v->{try{Camera.Parameters p=cam.getParameters();p.setFlashMode("torch".equals(p.getFlashMode())?"off":"torch");cam.setParameters(p);}catch(Exception e){hint.setText("조명을 사용할 수 없습니다");}});actions.addView(flash);
        shoot=new Button(this);shoot.setText(photo?"사진 촬영":lookup?"상차 확인 끝":batch()?"분류 완료":"초점 맞추기");shoot.setOnClickListener(v->{if(!tracking.isEmpty())returnAddress("");else if(photo)capture();else if(lookup)finish();else if(batch()){busy=true;setResult(RESULT_OK,new Intent().putExtra("finishSort",true));finish();}else focus();});actions.addView(shoot,new LinearLayout.LayoutParams(0,-2,1));
        for(Button v:new Button[]{close,flash,shoot}){
            v.setTextColor(v==shoot?0xff102f3c:Color.WHITE);v.setMinHeight(dp(56));v.setMinWidth(dp(65));v.setTextSize(16);
            android.graphics.drawable.GradientDrawable bg=new android.graphics.drawable.GradientDrawable();
            bg.setColor(v==shoot?0xff80ffdb:0xff294954);bg.setCornerRadius(dp(16));FieldUI.press(v,bg);
            ((LinearLayout.LayoutParams)v.getLayoutParams()).setMargins(dp(3),0,dp(3),0);
        }
        view.setContentDescription("카메라 미리보기, 눌러서 초점 맞추기");
        root.addView(actions,new FrameLayout.LayoutParams(-1,-2,Gravity.BOTTOM));setContentView(root);
        view.setOnClickListener(v->focus());
        String code=getIntent().getStringExtra("ocrCode");
        if(code!=null&&!code.isEmpty())beginAddress(code);
    }
    int dp(int n){return Math.round(n*getResources().getDisplayMetrics().density);}
    void focus(){try{cam.cancelAutoFocus();cam.autoFocus((ok,c)->{});}catch(Exception ignored){}}
    public void surfaceCreated(SurfaceHolder h){ready=true;open();}
    public void surfaceDestroyed(SurfaceHolder h){ready=false;release();}
    public void surfaceChanged(SurfaceHolder h,int f,int w,int k){}
    protected void onResume(){super.onResume();open();}
    protected void onPause(){release();super.onPause();}
    protected void onDestroy(){if(korean!=null)korean.close();scan.shutdownNow();super.onDestroy();}
    void release(){if(cam!=null){try{cam.setPreviewCallback(null);cam.stopPreview();}catch(Exception ignored){}cam.release();cam=null;}}
    Camera.Size choose(List<Camera.Size> sizes,int target){
        return Collections.min(sizes,Comparator.comparingDouble(s->Math.abs(s.width-target)+Math.abs((double)s.width/s.height-16./9)*350));
    }
    void open(){
        if(!ready||cam!=null||busy)return;
        try{
            Camera.CameraInfo info=new Camera.CameraInfo();int id=0;
            for(int j=0;j<Camera.getNumberOfCameras();j++){Camera.getCameraInfo(j,info);if(info.facing==Camera.CameraInfo.CAMERA_FACING_BACK){id=j;break;}}
            Camera.getCameraInfo(id,info);cam=Camera.open(id);
            rotation=(info.orientation-getWindowManager().getDefaultDisplay().getRotation()*90+360)%360;
            cam.setDisplayOrientation(rotation);
            Camera.Parameters p=cam.getParameters();p.setPreviewFormat(ImageFormat.NV21);
            Camera.Size sz=choose(p.getSupportedPreviewSizes(),1280);p.setPreviewSize(sz.width,sz.height);
            Camera.Size pic=choose(p.getSupportedPictureSizes(),1920);p.setPictureSize(pic.width,pic.height);
            p.setRotation(rotation);p.setJpegQuality(88);
            if(p.getSupportedFocusModes().contains("continuous-picture"))p.setFocusMode("continuous-picture");
            cam.setParameters(p);cam.setPreviewDisplay(view.getHolder());
            if(!photo)cam.setPreviewCallback(this);cam.startPreview();
        }catch(Exception e){release();hint.setText("카메라를 열 수 없습니다. 권한과 다른 카메라 앱을 확인하세요.");}
    }
    static Result read(MultiFormatReader r,LuminanceSource l){
        try{return r.decodeWithState(new BinaryBitmap(new HybridBinarizer(l)));}catch(Exception ignored){return null;}finally{r.reset();}
    }
    boolean batch(){return getIntent().getBooleanExtra("batch",false);}
    void beginAddress(String code){
        tracking=code;previous="";attempts=0;turn=0;busy=false;
        nextFrame=SystemClock.elapsedRealtime()+350;
        hint.setTextSize(18);
        hint.setText("받는 분 주소를 가까이 비춰 주세요\n송장 끝자리  "+code.substring(Math.max(0,code.length()-6))+"  ·  한글 자동 인식 중");
        shoot.setText("직접 입력");
        focus();
    }
    void returnAddress(String addr){
        if(busy||isFinishing())return;
        busy=true;
        setResult(RESULT_OK,new Intent().putExtra("ocrId",tracking).putExtra("address",addr).putExtra("resumeBatch",batch()||getIntent().getBooleanExtra("resumeBatch",false)));finish();
    }
    void recognize(byte[] raw,Camera c){
        if(awaiting||SystemClock.elapsedRealtime()<nextFrame)return;
        awaiting=true;nextFrame=SystemClock.elapsedRealtime()+420;
        Camera.Size sz=c.getParameters().getPreviewSize();
        try{
            if(korean==null)korean=new HangulReader();
            korean.run(raw.clone(),sz.width,sz.height,(rotation+turn*90)%360,(choices,failed)->{
                awaiting=false;
                if(isFinishing()||isDestroyed()||busy||cam==null)return;
                if(failed){hint.setText("한글 인식 실패 · 초점을 맞추거나 직접 입력하세요");nextFrame=SystemClock.elapsedRealtime()+2000;return;}
                if(choices.isEmpty()){
                    previous="";
                    if(++attempts%2==0)turn=(turn+1)%4;
                    if(attempts%8==0){hint.setText("도로명과 건물 번호가 보이게 비춰 주세요\n보내는 분 주소는 가려 주세요");focus();}
                    return;
                }
                String first=choices.get(0);
                if(!first.equals(previous)){previous=first;hint.setText("주소 확인 중 · 잠시 멈춰 주세요\n"+first);return;}
                view.performHapticFeedback(HapticFeedbackConstants.LONG_PRESS);
                if(choices.size()==1){returnAddress(first);return;}
                busy=true;
                new AlertDialog.Builder(this).setTitle("받는 분 주소 선택")
                    .setItems(choices.toArray(new String[0]),(d,i)->{busy=false;returnAddress(choices.get(i));})
                    .setNegativeButton("다시 읽기",(d,i)->beginAddress(tracking))
                    .setOnCancelListener(d->beginAddress(tracking)).show();
            });
        }catch(RuntimeException|LinkageError ex){
            awaiting=false;nextFrame=SystemClock.elapsedRealtime()+3000;
            hint.setText("한글 인식을 시작하지 못했습니다. 직접 입력해 주세요.");
        }
    }
    public void onPreviewFrame(byte[] raw,Camera c){
        if(reading||busy||raw==null||scan.isShutdown())return;
        if(!tracking.isEmpty()){recognize(raw,c);return;}
        reading=true;
        Camera.Size s=c.getParameters().getPreviewSize();int w=s.width,h=s.height;
        byte[] frame=state!=null&&!lookup&&getIntent().getBooleanExtra("autoOcr",true)?raw.clone():raw;
        byte[] y=Arrays.copyOf(frame,w*h);
        scan.execute(()->{
            try{
                Result r=read(reader,new PlanarYUVLuminanceSource(y,w,h,0,0,w,h,false));
                if(r==null&&mode!=2){
                    byte[] t=new byte[y.length];
                    for(int j=0;j<h;j++)for(int i=0;i<w;i++)t[i*h+h-1-j]=y[j*w+i];
                    r=read(reader,new PlanarYUVLuminanceSource(t,h,w,0,0,h,w,false));
                }
                if(r!=null){
                    String code=r.getText().trim();
                    runOnUiThread(()->{
                        if(busy||cam!=c||code.isEmpty()||!tracking.isEmpty())return;
                        if(state!=null){
                            if(code.equals(last)&&System.currentTimeMillis()-lastTime<2400)return;
                            last=code;lastTime=System.currentTimeMillis();
                            try{
                                Routes.Box b=MainActivity.parse(state,code);
                                if(lookup){
                                    Routes.Box known=state.boxes.get(b.code);
                                    if(known==null||known.group.isEmpty()){hint.setTextSize(19);hint.setText("목록에 없는 택배예요. 송장을 확인하세요.");return;}
                                    int total=Routes.groups(state.boxes.values()).size();
                                    String pos=Routes.loadPosition(known.group,total);
                                    hint.setTextSize(24);hint.setText(known.group+" 그룹  ·  "+pos+"\n"+known.address);
                                    view.performHapticFeedback(HapticFeedbackConstants.LONG_PRESS);return;
                                }
                                if(batch()&&state.boxes.containsKey(b.code)){hint.setText("이미 등록한 송장입니다 · "+state.boxes.size()+"개\n다음 택배를 비춰 주세요");return;}
                                if(!state.boxes.containsKey(b.code)&&b.address.isEmpty()&&getIntent().getBooleanExtra("autoOcr",true)){
                                    view.performHapticFeedback(HapticFeedbackConstants.LONG_PRESS);
                                    beginAddress(b.code);
                                    nextFrame=0;
                                    recognize(frame,c);
                                    return;
                                }
                                if(batch()&&!b.address.isEmpty()&&Routes.valid(b.lat,b.lon)){
                                    b.scanned=System.currentTimeMillis();
                                    state.boxes.put(b.code,b);
                                    try{state.save();}catch(Exception err){state.boxes.remove(b.code);hint.setText("저장 실패 · 공간 확인 후 다시 스캔하세요");return;}
                                    view.performHapticFeedback(HapticFeedbackConstants.LONG_PRESS);
                                    hint.setText("✓  "+state.boxes.size()+"개 등록  ·  다음 송장 스캔\n"+b.address);
                                    return;
                                }
                            }catch(Exception ignored){}
                            if(lookup){hint.setText("코드를 다시 확인하세요");return;}
                        }
                        busy=true;view.performHapticFeedback(HapticFeedbackConstants.LONG_PRESS);
                        setResult(RESULT_OK,new Intent().putExtra("code",code));finish();
                    });
                }
            }finally{reading=false;}
        });
    }
    void capture(){
        if(busy||cam==null)return;
        busy=true;
        try{cam.takePicture(null,null,(bytes,c)->{
            try(FileOutputStream out=openFileOutput("capture.jpg",MODE_PRIVATE)){
                out.write(bytes);out.getFD().sync();setResult(RESULT_OK);finish();
            }catch(IOException ex){busy=false;hint.setText("저장 공간을 확인하세요");c.startPreview();}
        });}catch(Exception ex){busy=false;hint.setText("다시 촬영해 주세요");}
    }
}
