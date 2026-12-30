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
    private int rows,columns;
    private float labelSize,unit;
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
            counts.add(n);
        }
        paint.setTypeface(Typeface.DEFAULT_BOLD);
        paint.setTextAlign(Paint.Align.CENTER);
        setContentDescription("차량 안쪽부터 입구까지 "+String.join(", ",names));
    }

    int count(){return names.size();}
    private int rowCount(int row){return Math.min(columns,count()-row*columns);}

    void setVehicle(Vehicle.Layout value,Vehicle.Floor size){
        layout=value;floor=size;
        invalidate();requestLayout();
    }
    void setPerspective(boolean value){
        perspective=value;requestLayout();invalidate();
    }

    // Orthographic view from behind the vehicle. X runs across the floor,
    // Y goes from seats to hatch, Z is height above the floor.
    private float x(float a,float b){return ox+scale*(perspective?.87f*a-.5f*b:a);}
    private float y(float a,float b,float z){return oy+scale*(perspective?.34f*a+.59f*b-.73f*z:b);}

    @Override protected void onMeasure(int w,int h){
        float dp=getResources().getDisplayMetrics().density;
        int pixels=Math.max(MeasureSpec.getSize(w),Math.round(dp*230));
        width=floor==null?268-2*layout.inset:floor.width;
        depth=floor==null?layout.depth:floor.depth;
        float span=perspective?.87f*width+.5f*depth:width;
        float rise=perspective?.34f*width+.59f*depth+.28f*width:depth;
        // Keep the floor aspect ratio. Choose a grid that leaves room for every label.
        columns=1;float minimum=Float.MAX_VALUE;
        paint.setTextSize(13);
        float badge=23;
        for(String name:names)badge=Math.max(badge,paint.measureText(name)+10);
        int n=Math.max(1,count());
        for(int cols=1;cols<=n;cols++){
            int lines=(n+cols-1)/cols;
            float required=Math.max(cols*badge/(width*(perspective?.87f:1)),lines*23/(depth*(perspective?.59f:1)));
            if(required<minimum){minimum=required;columns=cols;}
        }
        rows=(n+columns-1)/columns;
        float fit=Math.min(242/span,340/rise);
        unit=Math.max(pixels/300f,dp*minimum/fit);
        scale=fit;
        labelSize=Math.min(16,13*dp/unit);
        ox=(300-span*scale)/2+(perspective?.5f*depth*scale:0);
        oy=perspective?40+.28f*width*scale:76;
        setMeasuredDimension(Math.round(unit*300),Math.round(unit*(rise*scale+(perspective?98:136))));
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
        caption(c,"▲  차량 앞쪽",150,16,labelSize,NAVY);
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
        float cellDepth=depth/rows;
        float z=perspective?Math.min(width*.15f,cellDepth*.42f):0;
        // Draw the whole load, back to front, then overlay all group labels.
        for(int pass=0;pass<2;pass++){
            for(int i=0;i<count();i++){
                int row=i/columns,col=i%columns;
                float cellWidth=width/rowCount(row);
                float a=col*cellWidth,b=row*cellDepth;
                float gap=Math.min(2/scale,Math.min(cellWidth,cellDepth)*.07f);
                boolean first=i==count()-1;
                if(pass==0){
                    int color=first?GREEN:((row+col)%2==0?0xff386592:0xff217d89);
                    block(c,a+gap,b+gap,a+cellWidth-gap,b+cellDepth-gap,z,color);
                    if(perspective){
                        float strip=a+cellWidth*.22f;
                        block(c,strip,b+gap,strip+cellWidth*.07f,b+cellDepth-gap,z,shade(color,1.35f));
                    }
                }else{
                    float cx=x(a+cellWidth/2,b+cellDepth/2);
                    float cy=y(a+cellWidth/2,b+cellDepth/2,z);
                    float available=cellWidth*scale*(perspective?.87f:1);
                    String name=names.get(i),full=name+"그룹 "+counts.get(i)+"개";
                    paint.setTextSize(labelSize);
                    String label=paint.measureText(full)+labelSize*1.3f<available?full:name;
                    float half=paint.measureText(label)/2+labelSize*.3f;
                    float height=labelSize*.73f;
                    paint.setColor(first?0xffffd378:0xf0102f3c);
                    c.drawRoundRect(cx-half,cy-height,cx+half,cy+height,height*.55f,height*.55f,paint);
                    caption(c,label,cx,cy,labelSize,first?NAVY:WHITE);
                }
            }
            if(pass==0 && perspective){
                block(c,width,0,width+rim,depth,width*.035f,0xff46667a);
                block(c,-rim,depth,width+rim,depth+rim,width*.025f,NAVY);
            }
        }
        String door=switch(layout){
            case BED -> "적재함 뒤쪽";
            case CARGO, MINI_CARGO -> "화물칸 입구";
            case BUS -> "수하물칸 입구";
            default -> "트렁크 문";
        };
        caption(c,door+"  ▼",150,bottom-19,labelSize,NAVY);
    }
}