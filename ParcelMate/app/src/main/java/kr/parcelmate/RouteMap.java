package kr.parcelmate;
import android.content.*;
import android.view.*;
import android.graphics.*;
import android.util.LruCache;
import java.util.*;
import java.util.concurrent.*;
import java.net.*;
import java.io.*;
import static kr.parcelmate.Routes.*;

public class RouteMap extends View{
    final MainActivity owner;
    final MapPosition position;
    final Store s;
    final Paint paint=new Paint(Paint.ANTI_ALIAS_FLAG|Paint.FILTER_BITMAP_FLAG);
    final float dp;
    int z=14;
    double cx,cy;
    boolean init=false;
    final boolean picker;
    double px,py;
    final LinkedHashMap<RectF,String> hits=new LinkedHashMap<>();
    final GestureDetector gestures;
    final ScaleGestureDetector scales;
    final LruCache<String,Bitmap> cache=new LruCache<>(50);
    final Set<String> loading=new HashSet<>();
    final ExecutorService exec=Executors.newFixedThreadPool(2);
    final TreeMap<String,List<Box>> groups;
    float acc=1;
    final LinkedHashMap<String,List<Box>> stops=new LinkedHashMap<>();
    Box target;
    DeliveryPins parcels;
    boolean overview=true;
    int drawnTiles;
    String stopKey(Box b){return b.group+"|"+b.lat+"|"+b.lon+"|"+KoreanAddress.building(b.address);}
    void focusStop(Box b){
        target=b;
        if(parcels!=null)parcels.update();
        cx=mx(b.lon);cy=my(b.lat);z=18;overview=false;init=true;invalidate();
    }
    RouteMap(MainActivity a,Store state,boolean pick,double x,double y){
        super(a);owner=a;s=state;picker=pick;px=x;py=y;dp=getResources().getDisplayMetrics().density;
        position=pick?null:new MapPosition(this);
        groups=groups(s.boxes.values());
        if(!pick){
            ArrayList<Box> order=new ArrayList<>(s.boxes.values());
            order.sort(Comparator.comparing((Box b)->!b.group.equals(s.selected)).thenComparing(b->b.group,ORDER)
                .thenComparingDouble(b->dist(s.x,s.y,b.lat,b.lon)));
            for(Box b:order)if(valid(b.lat,b.lon))stops.computeIfAbsent(stopKey(b),k->new ArrayList<>()).add(b);
        }
        setBackgroundColor(0xffe8f0ed);
        gestures=new GestureDetector(a,new GestureDetector.SimpleOnGestureListener(){
            public boolean onDown(MotionEvent e){return true;}
            public boolean onScroll(MotionEvent a,MotionEvent b,float dx,float dy){
                if(b.getPointerCount()==1){overview=false;cx+=dx/world();cy=Math.max(0,Math.min(1,cy+dy/world()));invalidate();}return true;
            }
            public boolean onSingleTapConfirmed(MotionEvent e){
                if(picker){px=lat(cy+(e.getY()-getHeight()/2.)/world());py=(cx+(e.getX()-getWidth()/2.)/world())*360-180;invalidate();}
                else if(parcels!=null&&parcels.visible)parcels.tap(e.getX(),e.getY());
                else for(Map.Entry<RectF,String> h:hits.entrySet())if(h.getKey().contains(e.getX(),e.getY())){if(!h.getValue().isEmpty())owner.detail(h.getValue());break;}
                return true;
            }
            public boolean onDoubleTap(MotionEvent e){zoomAt(1,e.getX(),e.getY());return true;}
        });
        scales=new ScaleGestureDetector(a,new ScaleGestureDetector.SimpleOnScaleGestureListener(){
            public boolean onScale(ScaleGestureDetector d){acc*=d.getScaleFactor();if(acc>1.4||acc<.7){zoomAt(acc>1?1:-1,d.getFocusX(),d.getFocusY());acc=1;}return true;}
        });
    }
    public boolean onTouchEvent(MotionEvent e){getParent().requestDisallowInterceptTouchEvent(true);scales.onTouchEvent(e);gestures.onTouchEvent(e);return true;}
    void zoom(int d){zoomAt(d,getWidth()/2f,getHeight()/2f);}
    void zoomAt(int d,float x,float y){
        double old=world();z=Math.max(3,Math.min(19,z+d));
        cx+=(x-getWidth()/2.)*(1/old-1/world());
        cy+=(y-getHeight()/2.)*(1/old-1/world());
        overview=false;invalidate();
    }
    double world(){return (1<<z)*256.*dp;}
    static double mx(double lon){return (lon+180)/360;}
    static double my(double lat){return .5-Math.log(Math.tan(Math.PI/4+Math.toRadians(lat)/2))/(2*Math.PI);}
    static double lat(double y){return Math.toDegrees(Math.atan(Math.sinh(Math.PI*(1-2*y))));}
    float sx(double lon){return (float)((mx(lon)-cx)*world()+getWidth()/2.);}
    float sy(double lat){return (float)((my(lat)-cy)*world()+getHeight()/2.);}
    void fit(){
        overview=true;target=null;
        double x=valid(s.x,s.y)?s.x:37.5665,y=valid(s.x,s.y)?s.y:126.978;
        if(picker){if(valid(px,py)){x=px;y=py;}cx=mx(y);cy=my(x);z=16;return;}
        double l=mx(y),r=l,t=my(x),b=t;
        for(Box a:s.boxes.values()){l=Math.min(l,mx(a.lon));r=Math.max(r,mx(a.lon));t=Math.min(t,my(a.lat));b=Math.max(b,my(a.lat));}
        cx=(l+r)/2;cy=(t+b)/2;z=18;
        while(z>3&&((r-l)*world()>getWidth()-110*dp||(b-t)*world()>getHeight()-130*dp))z--;
    }
    @Override protected void onSizeChanged(int w,int h,int oldW,int oldH){
        super.onSizeChanged(w,h,oldW,oldH);
        if(parcels!=null&&parcels.visible&&overview)parcels.fitBounds();
    }
    protected void onWindowVisibilityChanged(int visibility){
        super.onWindowVisibilityChanged(visibility);
        if(visibility!=VISIBLE&&position!=null)position.stop();
    }
    protected void onDetachedFromWindow(){
        if(position!=null)position.stop();
        exec.shutdownNow();super.onDetachedFromWindow();
    }
    void tile(Canvas canvas,int a,int b,RectF rect){
        int zoom=z;
        String key=zoom+"_"+a+"_"+b;
        Bitmap bmp=cache.get(key);
        if(bmp!=null){drawnTiles++;canvas.drawBitmap(bmp,null,rect,paint);return;}
        if(loading.size()>28||!loading.add(key)||exec.isShutdown())return;
        exec.submit(()->{
            File f=new File(getContext().getCacheDir(),"osm_"+key+".png");
            Bitmap img=BitmapFactory.decodeFile(f.getPath());
            if(img==null||System.currentTimeMillis()-f.lastModified()>7L*86400000){
                try{
                    HttpURLConnection conn=(HttpURLConnection)new URL("https://tile.openstreetmap.org/"+zoom+"/"+a+"/"+b+".png").openConnection();
                    conn.setRequestProperty("User-Agent","ParcelMateAndroid/"+BuildConfig.VERSION_NAME+" (kr.parcelmate; personal delivery route viewer)");
                    conn.setConnectTimeout(6000);conn.setReadTimeout(8000);
                    if(f.exists())conn.setIfModifiedSince(f.lastModified());
                    if(conn.getResponseCode()==304)f.setLastModified(System.currentTimeMillis());
                    else if(conn.getResponseCode()==200){
                        try(InputStream in=conn.getInputStream()){
                            Bitmap value=BitmapFactory.decodeStream(in);
                            if(value!=null){img=value;try(FileOutputStream out=new FileOutputStream(f)){value.compress(Bitmap.CompressFormat.PNG,100,out);}}
                        }
                    }
                    conn.disconnect();
                }catch(Exception ignored){}
            }
            Bitmap result=img;
            post(()->{if(result!=null){cache.put(key,result);loading.remove(key);invalidate();}else postDelayed(()->{loading.remove(key);if(isAttachedToWindow())invalidate();},60000);});
        });
    }
    void text(Canvas c,String v,float x,float y,int col,int size){
        paint.setTextSize(dp*size);paint.setTypeface(Typeface.DEFAULT_BOLD);paint.setColor(col);paint.setTextAlign(Paint.Align.CENTER);
        c.drawText(v,x,y,paint);
    }
    void stopPin(Canvas c,List<Box> boxes,boolean selected){
        Box b=boxes.get(0);
        float x=sx(b.lon),y=sy(b.lat);
        if(x<0||x>getWidth()||y<0||y>getHeight()-26*dp)return;
        int n=boxes.size(),done=completeCount(boxes);
        int col=done==n?0xff526575:selected?0xff1254bf:0xff006d5b;
        paint.setColor(Color.WHITE);c.drawCircle(x,y,9*dp,paint);
        paint.setColor(col);c.drawCircle(x,y,6*dp,paint);
        String title=KoreanAddress.mapTitle(b.address),road=KoreanAddress.shortRoad(b.address);
        String status=(b.group.isEmpty()?"":b.group+" · ")+done+"/"+n;
        String sub=title.equals(road)?status:road+"  "+status;
        paint.setTypeface(Typeface.DEFAULT_BOLD);paint.setTextSize(15*dp);
        float width=Math.min(getWidth()-12*dp,Math.min(222*dp,Math.max(108*dp,paint.measureText(title)+24*dp)));
        paint.setTextSize(12*dp);
        width=Math.min(getWidth()-12*dp,Math.max(width,Math.min(222*dp,paint.measureText(sub)+24*dp)));
        if(width<60*dp)return;
        float l=Math.max(6*dp,Math.min(x-width/2,getWidth()-width-6*dp));
        for(int direction:new int[]{-1,1}){
            float top=y+(direction<0?-69:13)*dp;
            RectF r=new RectF(l,top,l+width,top+56*dp);
            if(r.top<4*dp||r.bottom>getHeight()-28*dp)continue;
            boolean free=true;
            for(RectF other:hits.keySet())if(RectF.intersects(r,other)){free=false;break;}
            if(!free)continue;
            paint.setColor(col);
            c.drawRoundRect(r,13*dp,13*dp,paint);
            RectF inner=new RectF(r);inner.inset(2*dp,2*dp);
            paint.setColor(Color.WHITE);c.drawRoundRect(inner,11*dp,11*dp,paint);
            text(c,shorten(title,width,15),r.centerX(),top+23*dp,0xff102f3c,15);
            text(c,shorten(sub,width,12),r.centerX(),top+42*dp,col,12);
            hits.put(r,b.group);return;
        }
    }
    String shorten(String value,float width,int size){
        paint.setTextSize(size*dp);
        if(paint.measureText(value)<=width-16*dp)return value;
        return value.substring(0,paint.breakText(value,true,width-32*dp,null))+"…";
    }
    protected void onDraw(Canvas c){
        if(!init){fit();init=true;}
        int w=getWidth(),h=getHeight();float side=256*dp;
        drawnTiles=0;
        if(s.tiles){
            double left=cx*world()-w/2.,top=cy*world()-h/2.;
            for(int a=(int)Math.floor(left/side);a*(double)side<left+w;a++)for(int b=(int)Math.floor(top/side);b*(double)side<top+h;b++){
                if(a<0||b<0||a>=(1<<z)||b>=(1<<z))continue;
                float x=(float)(a*(double)side-left),y=(float)(b*(double)side-top);tile(c,a,b,new RectF(x,y,x+side+1,y+side+1));
            }
        }else{
            paint.setColor(0xffd5e4de);for(float x=0;x<w;x+=44*dp)c.drawLine(x,0,x,h,paint);for(float y=0;y<h;y+=44*dp)c.drawLine(0,y,w,y,paint);
        }
        hits.clear();
        if(valid(s.x,s.y)){
            float ax=sx(s.y),ay=sy(s.x);paint.setColor(Color.WHITE);c.drawCircle(ax,ay,10*dp,paint);paint.setColor(0xff2762e5);c.drawCircle(ax,ay,7*dp,paint);text(c,"출발",ax,ay+24*dp,0xff214aad,12);
        }
        if(s.tiles&&drawnTiles==0)text(c,"지도 불러오는 중 · 데이터 연결 확인",w/2f,24*dp,0xff375569,13);
        if(parcels!=null&&parcels.visible)parcels.draw(c);
        else if(!picker&&((z>=17&&!overview)||groups.isEmpty())){
            List<Box> first=target==null?null:stops.get(stopKey(target));
            if(first!=null)stopPin(c,first,true);
            for(List<Box> boxes:stops.values())if(boxes!=first)stopPin(c,boxes,false);
        }else if(!picker)for(Map.Entry<String,List<Box>> e:groups.entrySet()){
            double x=0,y=0;int n=e.getValue().size(),done=completeCount(e.getValue());
            for(Box b:e.getValue()){
                x+=sx(b.lon);y+=sy(b.lat);paint.setColor(b.completed()?0xff98a5a5:0xff058876);c.drawCircle(sx(b.lon),sy(b.lat),4*dp,paint);
            }
            x/=n;y/=n;
            RectF r=new RectF((float)x-42*dp,(float)y-52*dp,(float)x+42*dp,(float)y-4*dp);
            for(int k=0;k<12;k++){
                boolean overlap=false;for(RectF other:hits.keySet())if(RectF.intersects(other,r)){overlap=true;break;}
                if(!overlap)break;r.offset(0,51*dp);
            }
            paint.setColor(done==n?0xff65787e:e.getKey().equals(s.selected)?0xff007c69:0xff173947);c.drawRoundRect(r,16*dp,16*dp,paint);
            text(c,e.getKey()+" "+done+"/"+n,r.centerX(),r.centerY()+5*dp,Color.WHITE,14);hits.put(r,e.getKey());
        }
        if(picker&&valid(px,py)){paint.setColor(0xffeb5139);c.drawCircle(sx(py),sy(px),10*dp,paint);}
        if(position!=null)position.draw(c);
        double meter=40075016.686*Math.cos(Math.toRadians(lat(cy)))/world();
        if(meter>0&&h>120*dp){
            double max=78*dp*meter,pow=Math.pow(10,Math.floor(Math.log10(max)));
            int length=(int)(pow*(max/pow>=5?5:max/pow>=2?2:1));
            float right=12*dp+(float)(length/meter);
            paint.setColor(0xefffffff);c.drawRoundRect(new RectF(6*dp,h-60*dp,right+6*dp,h-29*dp),6*dp,6*dp,paint);
            text(c,length>=1000?length/1000+" km":length+" m",(12*dp+right)/2,h-43*dp,0xff102f3c,11);
            paint.setStrokeWidth(2*dp);c.drawLine(12*dp,h-36*dp,right,h-36*dp,paint);
        }
        paint.setColor(0xeaffffff);c.drawRect(0,h-26*dp,w,h,paint);
        text(c,s.tiles?"© OpenStreetMap contributors  ·  openstreetmap.org/copyright":"오프라인 위치도  ·  파란 점은 출발지",w/2f,h-9*dp,0xff203a47,11);
    }
}
