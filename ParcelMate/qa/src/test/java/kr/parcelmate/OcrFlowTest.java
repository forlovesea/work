package kr.parcelmate;
import android.app.*;
import android.content.*;
import android.widget.*;
import org.junit.*;
import org.junit.runner.RunWith;
import org.robolectric.*;
import org.robolectric.annotation.*;
import org.robolectric.shadows.ShadowAlertDialog;
import static org.junit.Assert.*;

@RunWith(RobolectricTestRunner.class)
@Config(sdk={28,35},manifest=Config.NONE)
public class OcrFlowTest {
 @Test public void confirmationBeforeAdding(){
    try(var activity=Robolectric.buildActivity(MainActivity.class)){
        activity.get().setTheme(android.R.style.Theme_Material_Light_NoActionBar);
        MainActivity a=activity.setup().get();
        a.s.phase="sorting";a.s.x=37.55;a.s.y=126.97;
        String street="서울특별시 강남구 테헤란로 152";
        Routes.Box old=new Routes.Box("prior",street+" 101동 101호",37.5,127.0);
        a.s.boxes.put(old.code,old);a.save();a.loop=true;
        Intent result=new Intent().putExtra("ocrId","CODE-A").putExtra("address",street+" 102동 302호");
        a.onActivityResult(MainActivity.SCAN,Activity.RESULT_OK,result);
        AlertDialog dialog=ShadowAlertDialog.getLatestAlertDialog();
        assertTrue(dialog.isShowing());assertEquals(1,a.count());
        dialog.getButton(-1).performClick();
        assertEquals(2,a.count());Routes.Box added=a.s.boxes.get("CODE-A");
        assertEquals(street+" 102동 302호",added.address);
        assertEquals(37.5,added.lat,0.000001);
        a.onActivityResult(MainActivity.SCAN,Activity.RESULT_OK,result);
        assertEquals(2,a.count());
    }
 }
}
