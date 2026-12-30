package kr.parcelmate;

import java.util.ArrayList;

/** Only labels may move. All dimensions are in dp. */
final class MapGrid {
    static final class Slot {
        final float x,y,rx,ry;
        Slot(float x,float y,float rx,float ry){this.x=x;this.y=y;this.rx=rx;this.ry=ry;}
    }
    final float width,height;
    private final ArrayList<Slot> occupied=new ArrayList<>();
    MapGrid(float w,float h){width=w;height=h;}
    void reserve(float x,float y,float r){occupied.add(new Slot(x,y,r,r));}

    Slot label(float x,float y,float half){
        for(int side=0;side<4;side++){
            float cx=x+(side==2?half+13:side==3?-half-13:0);
            float cy=y+(side==0?-22:side==1?22:0);
            if(cx-half<1||cx+half>width-1||cy<10||cy+9>height-28)continue;
            if(cy+9>height-101&&cx+half>width-150)continue;
            if(cy+9>height-62&&cx-half<100)continue;
            boolean free=true;
            for(Slot s:occupied)if(Math.abs(s.x-cx)<half+s.rx+1&&Math.abs(s.y-cy)<10+s.ry){
                free=false;break;
            }
            if(free){
                Slot label=new Slot(cx,cy,half,9);
                occupied.add(label);
                return label;
            }
        }
        return null;
    }
}