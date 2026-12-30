package kr.parcelmate;

import android.graphics.*;
import android.location.Location;
import android.widget.TextView;
import java.util.*;
import static kr.parcelmate.Routes.*;

/** Delivery stops, independent of the saved departure point and route order. */
final class DeliveryPins {
    private final RouteMap map;
    final MapStops stops;
    private final TextView label;
    private final float dp;
    private final Paint paint=new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Map<Box,String> distances=new IdentityHashMap<>();
    private Box nearest;
    private final ArrayList<Box> visibleStops=new ArrayList<>();
    boolean visible;

    DeliveryPins(RouteMap map,List<Box> stops,TextView label){
        this.map=map;this.stops=new MapStops(stops);this.label=label;dp=map.dp;
        for(Box b:stops)colors.computeIfAbsent(b.group,g->Color.HSVToColor(new float[]{(205+colors.size()*137.508f)%360,.85f,.76f}));
        paint.setTypeface(Typeface.DEFAULT_BOLD);
        paint.setTextAlign(Paint.Align.CENTER);
    }

    Box destination(){
        if(map.target!=null)return map.target;
        return visible&&nearest!=null?nearest:stops.current().get(0);
    }

    void overview(){
        selectGroup(null);
    }

    void selectGroup(String group){
        stops.select(group);
        visibleStops.clear();badges.clear();
        map.overview=true;map.target=null;
        fitBounds();
        update();map.invalidate();
    }

    void fitBounds(){
        Box first=stops.current().get(0);
        double left=RouteMap.mx(first.lon),right=left,top=RouteMap.my(first.lat),bottom=top;
        for(Box b:stops.current()){
            double x=RouteMap.mx(b.lon),y=RouteMap.my(b.lat);
            left=Math.min(left,x);right=Math.max(right,x);
            top=Math.min(top,y);bottom=Math.max(bottom,y);
        }
        Location fix=map.position.current();
        if(fix!=null){
            double x=RouteMap.mx(fix.getLongitude()),y=RouteMap.my(fix.getLatitude());
            left=Math.min(left,x);right=Math.max(right,x);
            top=Math.min(top,y);bottom=Math.max(bottom,y);
        }
        map.z=18;
        while(map.z>3&&((right-left)*map.world()>Math.max(dp,map.getWidth()-90*dp)
                ||(bottom-top)*map.world()>Math.max(dp,map.getHeight()-190*dp)))map.z--;
        map.cx=(left+right)*.5;map.cy=(top+bottom)*.5+Math.min(20*dp,map.getHeight()*.06)/map.world();
        map.init=true;
    }

    void update(){
        if(!visible||stops.current().isEmpty())return;
        Location fix=map.position.current();
        distances.clear();nearest=null;
        double best=Double.POSITIVE_INFINITY;
        if(fix!=null)for(Box b:stops.current()){
            double meters=dist(fix.getLatitude(),fix.getLongitude(),b.lat,b.lon);
            distances.put(b,gpsDistance(meters));
            if(!b.completed()&&meters<best){nearest=b;best=meters;}
        }
        Box b=destination();
        String group=b.group.isEmpty()?"미분류":b.group+"그룹";
        String status=map.target==null&&nearest!=null?"가까운 미배송지 · ":b.completed()?"완료 · ":"";
        String distance=fix==null?"현재위치 확인 필요":distances.get(b);
        label.setText(status+group+" · "+distance+"\n"+KoreanAddress.street(b.address));
    }

    private final Map<String,Integer> colors=new HashMap<>();
    private final Map<RectF,Box> badges=new LinkedHashMap<>();

    void tap(float x,float y){
        Box hit=null;
        float best=22*dp;
        for(Box b:visibleStops){
            float d=(float)Math.hypot(map.sx(b.lon)-x,map.sy(b.lat)-y);
            if(d<best){hit=b;best=d;}
        }
        if(best>10*dp)for(Map.Entry<RectF,Box> badge:badges.entrySet()){
            if(badge.getKey().contains(x,y)){hit=badge.getValue();break;}
        }
        if(hit!=null)map.focusStop(hit);
    }

    void draw(Canvas c){
        visibleStops.clear();badges.clear();
        Box selected=destination();
        MapGrid grid=new MapGrid(map.getWidth()/dp,map.getHeight()/dp);
        Location fix=map.position.current();
        if(fix!=null)grid.reserve(map.sx(fix.getLongitude())/dp,map.sy(fix.getLatitude())/dp,15);
        for(Box b:stops.current()){
            float x=map.sx(b.lon)/dp,y=map.sy(b.lat)/dp;
            if(x<0||y<0||x>grid.width||y>grid.height-26)continue;
            grid.reserve(x,y,11);
            if(b==selected)visibleStops.add(0,b);else visibleStops.add(b);
        }
        // Draw the selected stop last, at its exact projected coordinate.
        for(int i=visibleStops.size()-1;i>=0;i--){
            Box b=visibleStops.get(i);
            float x=map.sx(b.lon),y=map.sy(b.lat),r=(b==selected?8:6)*dp;
            if(b==selected){paint.setColor(MainActivity.NAVY);c.drawCircle(x,y,r+3*dp,paint);}
            paint.setColor(Color.WHITE);c.drawCircle(x,y,r+1.7f*dp,paint);
            paint.setColor(colors.get(b.group));c.drawCircle(x,y,r,paint);
            if(b.completed()){paint.setColor(Color.WHITE);c.drawCircle(x,y,r*.5f,paint);}
        }
        paint.setTextSize(11*dp);
        for(Box b:visibleStops){
            String distance=distances.get(b);
            if(distance==null)continue;
            float half=paint.measureText(distance)/dp/2+7;
            MapGrid.Slot s=grid.label(map.sx(b.lon)/dp,map.sy(b.lat)/dp,half);
            if(s==null)continue;
            RectF rect=new RectF((s.x-half)*dp,(s.y-9)*dp,(s.x+half)*dp,(s.y+9)*dp);
            badges.put(rect,b);
            paint.setColor(b==selected?0xff005eb8:MainActivity.NAVY);
            c.drawRoundRect(rect,6*dp,6*dp,paint);
            paint.setColor(Color.WHITE);
            c.drawText(distance,rect.centerX(),rect.centerY()-(paint.ascent()+paint.descent())/2,paint);
        }
    }
}
