package kr.parcelmate;

import android.content.Context;
import android.graphics.*;
import android.view.View;
import java.util.*;
import static kr.parcelmate.MainActivity.*;

final class CargoView extends View {
    private final Paint paint=new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Path face=new Path();
    private final ArrayList<String> names=new ArrayList<>();
    private final ArrayList<Integer> counts=new ArrayList<>();
    private int total,step;
    private Vehicle.Layout layout=Vehicle.Layout.VAN;
    private Vehicle.Floor floor;
    private boolean perspective;
    private float width,depth,ox,oy,scale;

    CargoView(Context context,SortedMap<String,List<Routes.Box>> groups){
        super(context);
        names.addAll(groups.keySet());
        Collections.reverse(names);
        for(String name:names){
            int n=groups.get(name).size();
            counts.add(n);total+=n;
        }
        paint.setTypeface(Typeface.DEFAULT_BOLD);
        paint.setTextAlign(Paint.Align.CENTER);
        setStep(count()-1);
    }

    int count(){return names.size();}
    void setStep(int index){
        step=index;
        setContentDescription(stepLabel());
        invalidate();
    }

    String stepLabel(){
        if(step<0)return "배정된 그룹이 없습니다.";
        String result=(step+1)+" / "+count()+"  ·  "+names.get(step)+"그룹 "+counts.get(step)+"개";
        if(floor==null)return result;
        int start=0;
        for(int i=step+1;i<count();i++)start+=counts.get(i);
        float unit=floor.depth/(10f*total);
        return result+"\n입구에서 약 "+Math.round(start*unit)+"~"+Math.round((start+counts.get(step))*unit)+" cm";
    }

    void setVehicle(Vehicle.Layout value,Vehicle.Floor size){
        layout=value;floor=size;
        setStep(step);requestLayout();
    }
    void setPerspective(boolean value){
        perspective=value;requestLayout();invalidate();
    }

    // Orthographic view from behind the vehicle. X runs across the floor,
    // Y goes from seats to hatch, Z is height above the floor.
    private float x(float a,float b){return ox+scale*(perspective?.87f*a-.5f*b:a);}
    private float y(float a,float b,float z){return oy+scale*(perspective?.34f*a+.59f*b-.73f*z:b);}

    @Override protected void onMeasure(int w,int h){
        int pixels=MeasureSpec.getSize(w);
        width=floor==null?268-2*layout.inset:floor.width;
        depth=floor==null?layout.depth:floor.depth;
        float span=perspective?.87f*width+.5f*depth:width;
        float rise=perspective?.34f*width+.59f*depth+.28f*width:depth;
        scale=Math.min(242/span,340/rise);
        ox=(300-span*scale)/2+(perspective?.5f*depth*scale:0);
        oy=perspective?40+.28f*width*scale:76;
        setMeasuredDimension(pixels,Math.round(pixels/300f*(rise*scale+(perspective?98:136))));
    }

    private void caption(Canvas c,String text,float a,float b,float size,int color){
        paint.setColor(color);paint.setTextSize(size);
        c.drawText(text,a,b-(paint.ascent()+paint.descent())/2,paint);
    }

    private void quad(Canvas c,int color,float x1,float y1,float x2,float y2,float x3,float y3,float x4,float y4){
        face.rewind();face.moveTo(x1,y1);face.lineTo(x2,y2);face.lineTo(x3,y3);face.lineTo(x4,y4);face.close();
        paint.setColor(color);c.drawPath(face,paint);
    }

    private void block(Canvas c,float a,float b,float r,float d,float z,int color){
        float p=x(a,b),q=x(r,b),u=x(r,d),v=x(a,d);
        float j=y(a,b,z),k=y(r,b,z),l=y(r,d,z),m=y(a,d,z);
        if(perspective){
            quad(c,shade(color,.54f),q,k,u,l,u,y(r,d,0),q,y(r,b,0));
            quad(c,shade(color,.76f),v,m,u,l,u,y(r,d,0),v,y(a,d,0));
        }
        quad(c,color,p,j,q,k,u,l,v,m);
    }

    private int shade(int color,float factor){
        return Color.rgb((int)(Color.red(color)*factor),(int)(Color.green(color)*factor),(int)(Color.blue(color)*factor));
    }

    @Override protected void onDraw(Canvas c){
        float s=getWidth()/300f;
        if(s<=0)return;
        c.scale(s,s);
        float bottom=getHeight()/s;
        caption(c,"▲  차량 앞쪽",150,16,15,NAVY);
        if(!perspective){
            paint.setColor(NAVY);
            c.drawRoundRect(ox-12,34,300-ox+12,bottom-40,18,18,paint);
            paint.setColor(0xffa7c0cb);
            for(float center:new float[]{ox+width*scale*.25f,ox+width*scale*.75f}){
                float half=Math.min(34,width*scale*.21f);
                c.drawRoundRect(center-half,46,center+half,68,7,7,paint);
            }
        }
        float rim=5/scale;
        block(c,-rim,-rim,width+rim,depth+rim,0,0xffcbdbe1);
        if(perspective){
            block(c,-rim,-rim,width+rim,0,width*.32f,0xff658398);
            block(c,-rim,0,0,depth,width*.21f,0xff8aa8b7);
            for(int i=1;i<5;i++){
                float line=depth*i/5;
                block(c,0,line,width,line+1/scale,0,0xffa3bbc5);
            }
        }
        int loaded=0;
        for(int i=0;i<=step;i++){
            int n=counts.get(i);
            float b=depth*loaded/total;
            loaded+=n;
            float d=depth*loaded/total;
            float gap=Math.min(2/scale,(d-b)*.08f);
            float z=perspective?width*.15f:0;
            int color=i==count()-1?GREEN:(i%2==0?0xff386592:0xff217d89);
            int pieces=perspective?Math.min(3,n):1;
            for(int j=0;j<pieces;j++){
                float a=width*j/pieces+gap,r=width*(j+1)/pieces-gap;
                block(c,a,b+gap,r,d-gap,z,color);
                if(perspective && (d-b)*scale>8){
                    float mid=(a+r)/2;
                    block(c,mid-width*.014f,b+gap,mid+width*.014f,d-gap,z,shade(color,1.3f));
                }
            }
        }
        if(perspective){
            block(c,width,0,width+rim,depth,width*.035f,0xff46667a);
            block(c,-rim,depth,width+rim,depth+rim,width*.025f,NAVY);
        }
        // Draw labels last so the selected group remains readable even in a dense load.
        loaded=0;
        for(int i=0;i<=step;i++){
            int n=counts.get(i);
            float mid=depth*(loaded+n*.5f)/total;
            loaded+=n;
            float room=depth*n/total*scale*(perspective?.59f:1);
            if(room<19 && i!=step)continue;
            float cx=x(width*.5f,mid),cy=y(width*.5f,mid,perspective?width*.15f:0);
            String label=names.get(i)+(room>=24 && width*scale>122?"그룹 "+n+"개":"");
            paint.setTextSize(14);
            float half=paint.measureText(label)/2+7;
            paint.setColor(i==step?0xffffd378:0xdf102f3c);
            c.drawRoundRect(cx-half,cy-10,cx+half,cy+10,6,6,paint);
            caption(c,label,cx,cy,14,i==step?NAVY:WHITE);
        }
        String door=switch(layout){
            case BED -> "적재함 뒤쪽";
            case CARGO, MINI_CARGO -> "화물칸 입구";
            case BUS -> "수하물칸 입구";
            default -> "트렁크 문";
        };
        caption(c,door+"  ▼",150,bottom-19,15,NAVY);
    }
}