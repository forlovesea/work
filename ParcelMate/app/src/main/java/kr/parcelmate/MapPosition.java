package kr.parcelmate;

import android.Manifest;
import android.content.Context;
import android.content.pm.PackageManager;
import android.graphics.*;
import android.hardware.*;
import android.location.*;
import android.os.Bundle;
import android.os.SystemClock;
import android.provider.Settings;
import android.content.Intent;
import android.view.Surface;

// Foreground map overlay only. The route's departure point is never modified.
final class MapPosition implements LocationListener, SensorEventListener {
    private final RouteMap map;
    private final MainActivity owner;
    private final SensorManager sensors;
    private final Paint paint=new Paint(Paint.ANTI_ALIAS_FLAG);
    private final float[] rotation=new float[9],screen=new float[9];
    private final RectF cone=new RectF();
    private final RadialGradient beam;
    private Location fix;
    private boolean running,center;
    private float bearing=Float.NaN,declination;
    private final Runnable timeout=this::timedOut;
    private void timedOut(){
        if(center){stop();owner.toast("현재위치를 찾지 못했습니다. 실외에서 다시 시도하세요.");}
    }

    MapPosition(RouteMap view){
        map=view;owner=view.owner;
        sensors=(SensorManager)owner.getSystemService(Context.SENSOR_SERVICE);
        float radius=94*map.dp;
        cone.set(-radius,-radius,radius,radius);
        beam=new RadialGradient(0,0,radius,0xc5ff382e,0x00ff6036,Shader.TileMode.CLAMP);
    }

    private boolean follow;
    Location current(){return fix;}
    void locate(){locate(true);}
    void locate(boolean moveToUser){
        follow=moveToUser;
        if(running && !follow)return;
        if(owner.checkSelfPermission(Manifest.permission.ACCESS_COARSE_LOCATION)==PackageManager.PERMISSION_GRANTED)start();
        else owner.request(new String[]{Manifest.permission.ACCESS_FINE_LOCATION,Manifest.permission.ACCESS_COARSE_LOCATION},this::start);
    }

    private void start(){
        if(!map.isAttachedToWindow())return;
        stop();
        for(String provider:new String[]{LocationManager.GPS_PROVIDER,LocationManager.NETWORK_PROVIDER}){
            try{
                if(owner.locations.isProviderEnabled(provider)){
                    owner.locations.requestLocationUpdates(provider,1200,0,this);
                    running=true;
                }
            }catch(SecurityException|IllegalArgumentException ignored){}
        }
        if(!running){
            owner.toast("휴대폰 위치 서비스와 앱 위치 권한을 확인하세요.");
            Intent settings=new Intent(Settings.ACTION_LOCATION_SOURCE_SETTINGS);
            if(settings.resolveActivity(owner.getPackageManager())!=null)owner.startActivity(settings);
            return;
        }
        center=true;
        owner.handler.postDelayed(timeout,25000);
        Sensor sensor=sensors.getDefaultSensor(Sensor.TYPE_ROTATION_VECTOR);
        if(sensor==null)sensor=sensors.getDefaultSensor(Sensor.TYPE_GEOMAGNETIC_ROTATION_VECTOR);
        if(sensor==null||!sensors.registerListener(this,sensor,60000))
            owner.toast("방향 센서를 사용할 수 없어 위치만 표시합니다.");
        else owner.toast("현재위치를 찾고 있습니다.");
    }

    void stop(){
        owner.handler.removeCallbacks(timeout);
        if(running){
            try{owner.locations.removeUpdates(this);}catch(SecurityException ignored){}
            sensors.unregisterListener(this);
        }
        running=false;center=false;fix=null;bearing=Float.NaN;
        if(map.parcels!=null)map.parcels.update();
        map.invalidate();
    }

    @Override public void onLocationChanged(Location next){
        if(!running||SystemClock.elapsedRealtimeNanos()-next.getElapsedRealtimeNanos()>30000000000L)return;
        if(fix!=null && next.getAccuracy()>fix.getAccuracy()*2 &&
                next.getElapsedRealtimeNanos()-fix.getElapsedRealtimeNanos()<10000000000L)return;
        boolean firstFix=fix==null;
        fix=next;
        declination=new GeomagneticField((float)fix.getLatitude(),(float)fix.getLongitude(),
                (float)fix.getAltitude(),System.currentTimeMillis()).getDeclination();
        if(center){
            center=false;owner.handler.removeCallbacks(timeout);
            if(follow){
                map.cx=RouteMap.mx(fix.getLongitude());map.cy=RouteMap.my(fix.getLatitude());
                map.z=fix.getAccuracy()>500?13:17;
                map.init=true;map.overview=false;
                if(map.parcels==null||!map.parcels.visible)map.target=null;
            }

            owner.toast("현재위치 · 정확도 약 "+Math.round(fix.getAccuracy())+" m");
        }
        if(map.parcels!=null&&map.parcels.visible){
            if(map.overview){
                float x=map.sx(fix.getLongitude()),y=map.sy(fix.getLatitude());
                if(firstFix||x<16*map.dp||x>map.getWidth()-16*map.dp||y<16*map.dp||y>map.getHeight()-103*map.dp)
                    map.parcels.fitBounds();
            }
            map.parcels.update();
        }
        map.invalidate();
    }
    public void onProviderEnabled(String name){}
    public void onProviderDisabled(String name){}
    public void onStatusChanged(String name,int status,Bundle extras){}
    public void onAccuracyChanged(Sensor sensor,int accuracy){}

    @Override public void onSensorChanged(SensorEvent event){
        if(!running||map.getDisplay()==null)return;
        SensorManager.getRotationMatrixFromVector(rotation,event.values);
        int x=SensorManager.AXIS_X,y=SensorManager.AXIS_Y;
        switch(map.getDisplay().getRotation()){
            case Surface.ROTATION_90: x=SensorManager.AXIS_Y;y=SensorManager.AXIS_MINUS_X;break;
            case Surface.ROTATION_180: x=SensorManager.AXIS_MINUS_X;y=SensorManager.AXIS_MINUS_Y;break;
            case Surface.ROTATION_270: x=SensorManager.AXIS_MINUS_Y;y=SensorManager.AXIS_X;break;
        }
        SensorManager.remapCoordinateSystem(rotation,x,y,screen);
        // Project the screen's top edge onto the ground. When upright use the back camera axis.
        double east=screen[1],north=screen[4];
        if(screen[7]>.85f){east=-screen[2];north=-screen[5];}
        float angle=(float)Math.toDegrees(Math.atan2(east,north));
        if(Float.isNaN(bearing))bearing=angle;
        else bearing+=.32f*((angle-bearing+540)%360-180);
        bearing=(bearing+360)%360;
        if(fix!=null)map.postInvalidateOnAnimation();
    }

    void draw(Canvas canvas){
        if(fix==null)return;
        canvas.save();
        canvas.translate(map.sx(fix.getLongitude()),map.sy(fix.getLatitude()));
        if(!Float.isNaN(bearing)){
            canvas.rotate(bearing+declination);
            paint.setShader(beam);paint.setColor(Color.WHITE);
            canvas.drawArc(cone,-121,62,true,paint);
            paint.setShader(null);
        }
        paint.setColor(0x36000000);canvas.drawCircle(0,0,12*map.dp,paint);
        paint.setColor(Color.WHITE);canvas.drawCircle(0,0,10*map.dp,paint);
        paint.setColor(0xffe52223);canvas.drawCircle(0,0,7.5f*map.dp,paint);
        canvas.restore();
    }
}
