package kr.parcelmate;
import android.app.*;
import android.view.*;
import org.junit.*;
import org.junit.runner.RunWith;
import org.robolectric.*;
import org.robolectric.annotation.*;
import static org.junit.Assert.*;
@RunWith(RobolectricTestRunner.class)
@Config(sdk={28,35},manifest=Config.NONE)
public class StartupTest {
 @Test public void resetCancelConfirmAndExit() throws Exception {
    try(var activity=Robolectric.buildActivity(MainActivity.class)){
        activity.get().setTheme(android.R.style.Theme_Material_Light_NoActionBar);
        MainActivity a=activity.setup().get();
        a.s.phase="sorting";a.s.radius=700;a.s.x=37;a.s.y=127;a.save();
        a.practice();a.go(3);
        a.getSharedPreferences("prefs",0).edit().putBoolean("autoOcr",false).commit();
        for(String name:new String[]{"proof-one.jpg","practice-two.jpg","capture.jpg","keep.jpg"})a.openFileOutput(name,0).close();
        android.widget.LinearLayout top=(android.widget.LinearLayout)a.shell.getChildAt(0);
        View reset=top.getChildAt(top.getChildCount()-2);
        reset.performClick();
        org.robolectric.shadows.ShadowAlertDialog.getLatestAlertDialog().getButton(-2).performClick();
        assertEquals(300,a.count());assertTrue(a.demo);assertTrue(a.getFileStreamPath("proof-one.jpg").exists());
        reset.performClick();
        org.robolectric.shadows.ShadowAlertDialog.getLatestAlertDialog().getButton(-1).performClick();
        Shadows.shadowOf(android.os.Looper.getMainLooper()).idle();
        a.io.submit(()->{}).get(10,java.util.concurrent.TimeUnit.SECONDS);
        Shadows.shadowOf(android.os.Looper.getMainLooper()).idle();
        assertFalse("working",a.working);assertFalse("demo",a.demo);assertEquals(0,a.tab);assertEquals(0,a.count());
        assertTrue(a.autoOcr());assertEquals(250,a.s.radius);assertEquals("ready",a.s.phase);
        for(String name:new String[]{"proof-one.jpg","practice-two.jpg","capture.jpg","today.json","practice.json"})assertFalse(a.getFileStreamPath(name).exists());
        assertTrue(a.getFileStreamPath("keep.jpg").exists());
        a.s.phase="sorting";a.s.radius=500;
        top=(android.widget.LinearLayout)a.shell.getChildAt(0);
        top.getChildAt(top.getChildCount()-1).performClick();
        Store saved=new Store(a,"today");saved.load();assertEquals(500,saved.radius);assertEquals("sorting",saved.phase);
    }
 }
 @Test public void freshInstall(){
    try(var activity=Robolectric.buildActivity(MainActivity.class)){
        activity.get().setTheme(android.R.style.Theme_Material_Light_NoActionBar);
        MainActivity a=activity.setup().get();
        assertEquals("ready",a.s.phase);
        assertTrue(a.body.getChildCount()>0); assertTrue(a.frame.isAttachedToWindow()); assertNotNull(a.primary);
        a.onWindowFocusChanged(true);
        for(int n:new int[]{1,2,3,0})a.go(n); a.practice(); a.finishSort(); a.start(); assertEquals(300,a.count()); assertEquals("A",a.s.selected); a.go(1);
        RouteMap m=null;
        for(int i=0;i<a.body.getChildCount();i++)if(a.body.getChildAt(i) instanceof RouteMap)m=(RouteMap)a.body.getChildAt(i);
        assertNotNull(m);assertFalse(m.stops.isEmpty());
        m.layout(0,0,1080,1500);
        android.graphics.Canvas canvas=new android.graphics.Canvas(android.graphics.Bitmap.createBitmap(1080,1500,android.graphics.Bitmap.Config.ARGB_8888));
        m.draw(canvas);assertFalse(m.hits.isEmpty());
        m.focusStop(m.stops.values().iterator().next().get(0));m.draw(canvas);
        assertEquals(18,m.z);assertFalse(m.hits.isEmpty());assertNotNull(m.target);
        m.fit();assertNull(m.target);a.exitPractice();
    }
 }
}

