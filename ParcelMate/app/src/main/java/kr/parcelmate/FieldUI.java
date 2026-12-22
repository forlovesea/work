package kr.parcelmate;
import android.content.*;
import android.content.res.ColorStateList;
import android.graphics.*;
import android.graphics.drawable.*;
import android.os.*;
import android.view.*;
import android.view.accessibility.*;
import android.widget.*;
import static kr.parcelmate.MainActivity.*;
final class FieldUI {
    static class Action extends TextView {
        Action(Context c){super(c);}
        public CharSequence getAccessibilityClassName(){return Button.class.getName();}
    }
    static void accessible(View v,String label){
        v.setFocusable(true);v.setContentDescription(label);v.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_YES);
        v.setAccessibilityDelegate(new View.AccessibilityDelegate(){
            public void onInitializeAccessibilityNodeInfo(View view,AccessibilityNodeInfo node){
                super.onInitializeAccessibilityNodeInfo(view,node);node.setClassName(Button.class.getName());
            }
        });
    }
    static void press(View v,GradientDrawable normal){
        v.setBackground(new RippleDrawable(ColorStateList.valueOf(0x3323b897),normal,null));
    }
    static class Glyph extends Drawable {
        final int kind,color,size;
        Glyph(int k,int c,int px){kind=k;color=c;size=px;}
        public int getIntrinsicWidth(){return size;}public int getIntrinsicHeight(){return size;}
        public int getOpacity(){return PixelFormat.TRANSLUCENT;}
        public void setAlpha(int a){}public void setColorFilter(ColorFilter f){}
        public void draw(Canvas c){
            c.save();c.translate(getBounds().left,getBounds().top);c.scale(size/24f,size/24f);
            Paint p=new Paint(3);p.setColor(color);p.setStrokeWidth(1.8f);p.setStrokeCap(Paint.Cap.ROUND);p.setStrokeJoin(Paint.Join.ROUND);p.setStyle(Paint.Style.STROKE);
            Path path=new Path();
            switch(kind){
            case 0:
                path.moveTo(3,7);path.lineTo(12,2.5f);path.lineTo(21,7);path.lineTo(21,17);path.lineTo(12,22);path.lineTo(3,17);path.close();
                path.moveTo(3,7);path.lineTo(12,12);path.lineTo(21,7);path.moveTo(12,12);path.lineTo(12,22);path.moveTo(7,5);path.lineTo(16,10);break;
            case 1:
                c.drawCircle(12,9,2.4f,p);path.moveTo(12,22);path.cubicTo(4,14,2,6,9,3);path.cubicTo(18,-1,26,10,12,22);break;
            case 2:
                path.moveTo(4,17);path.lineTo(2,17);path.lineTo(2,6);path.lineTo(14,6);path.lineTo(14,17);path.lineTo(9,17);path.moveTo(14,10);path.lineTo(19,10);path.lineTo(22,14);path.lineTo(22,17);path.lineTo(20,17);c.drawCircle(6.5f,17.5f,2.3f,p);c.drawCircle(17.5f,17.5f,2.3f,p);break;
            case 3:
                c.drawRoundRect(4,3,20,21,3,3,p);c.drawLine(8,8,16,8,p);c.drawLine(8,12,16,12,p);c.drawLine(8,16,12,16,p);break;
            default:
                for(int i=0;i<4;i++){path.moveTo(3,8);path.lineTo(3,3);path.lineTo(8,3);c.drawPath(path,p);path.reset();c.rotate(90,12,12);}
                c.drawLine(4,12,20,12,p);
            }
            c.drawPath(path,p);c.restore();
        }
    }
    static class Ring extends View{
        int all,done;
        Ring(Context c,int d,int n){super(c);all=n;done=d;setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO);}
        protected void onDraw(Canvas c){
            float r=Math.min(getWidth(),getHeight())*.5f;
            Paint p=new Paint(3);p.setStyle(Paint.Style.STROKE);p.setStrokeWidth(r*.14f);p.setStrokeCap(Paint.Cap.ROUND);
            p.setColor(0xff355965);c.drawCircle(r,r,r*.88f,p);
            p.setColor(0xff7df1cb);if(done>0)c.drawArc(.12f*r,.12f*r,1.88f*r,1.88f*r,-90,360f*done/Math.max(1,all),false,p);
            p.setStyle(Paint.Style.FILL);p.setColor(WHITE);p.setTextSize(.42f*r);p.setTypeface(Typeface.DEFAULT_BOLD);p.setTextAlign(Paint.Align.CENTER);
            c.drawText((100*done/Math.max(1,all))+"%",r,r*1.15f,p);
        }
    }
    static class Target extends View {
        Target(Context c){super(c);setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO);}
        protected void onDraw(Canvas c){
            Paint p=new Paint(3);float d=getResources().getDisplayMetrics().density;
            float w=Math.min(getWidth()*.84f,490*d),h=Math.min(getHeight()*.42f,w*.78f);
            float x=(getWidth()-w)/2,y=(getHeight()-h)/2;
            Path border=new Path();border.addRect(0,0,getWidth(),getHeight(),Path.Direction.CW);border.addRoundRect(new RectF(x,y,x+w,y+h),18*d,18*d,Path.Direction.CCW);
            p.setColor(0x52071823);c.drawPath(border,p);
            p.setStyle(Paint.Style.STROKE);p.setStrokeWidth(3*d);p.setColor(0xff80ffdb);p.setStrokeCap(Paint.Cap.ROUND);
            for(int i=0;i<4;i++)c.drawArc((i==0||i==3?x:x+w-36*d),(i<2?y:y+h-36*d),(i==0||i==3?x+36*d:x+w),(i<2?y+36*d:y+h),180+i*90,90,false,p);
        }
    }
}
