package kr.parcelmate;
import java.util.*;
import android.util.AtomicFile;
import android.content.Context;
import org.json.*;
import java.io.*;
import static kr.parcelmate.Routes.*;
class Store{
    LinkedHashMap<String,Box> boxes=new LinkedHashMap<>(),list=new LinkedHashMap<>();
    long first,end,dispatch,leg;
    int radius=250,mode;
    String day="",phase="ready",selected="",pending="";
    double x,y;
    boolean tiles=true;
    final AtomicFile file;
    Store(Context c,String name){file=new AtomicFile(new File(c.getFilesDir(),name+".json"));}
    void load()throws Exception{
        if(!file.getBaseFile().exists()&&!new File(file.getBaseFile()+".bak").exists())return;
        JSONObject o=new JSONObject(new String(file.readFully(),"UTF-8"));
        first=o.getLong("first");end=o.getLong("end");dispatch=o.getLong("dispatch");leg=o.getLong("leg");
        radius=o.getInt("radius");mode=o.getInt("mode");day=o.getString("day");phase=o.getString("phase");
        selected=o.getString("selected");pending=o.getString("pending");x=o.getDouble("x");y=o.getDouble("y");tiles=o.optBoolean("roadMapEnabled",true);
        boxes=unpack(o.getJSONArray("boxes"));list=unpack(o.getJSONArray("list"));
    }
    static LinkedHashMap<String,Box> unpack(JSONArray all)throws JSONException{
        LinkedHashMap<String,Box> map=new LinkedHashMap<>();
        for(int i=0;i<all.length();i++){
            JSONArray a=all.getJSONArray(i);Box b=new Box(a.getString(0),a.getString(1),a.getDouble(2),a.getDouble(3));
            b.group=a.getString(4);b.scanned=a.getLong(5);b.start=a.getLong(6);b.done=a.getLong(7);b.photo=a.getString(8);map.put(b.code,b);
        }
        return map;
    }
    static JSONArray pack(Collection<Box> items)throws JSONException{
        JSONArray all=new JSONArray();
        for(Box b:items)all.put(new JSONArray().put(b.code).put(b.address).put(b.lat).put(b.lon).put(b.group).put(b.scanned).put(b.start).put(b.done).put(b.photo));
        return all;
    }
    void save()throws Exception{
        JSONObject o=new JSONObject().put("first",first).put("end",end).put("dispatch",dispatch).put("leg",leg).put("radius",radius).put("mode",mode).put("day",day).put("phase",phase).put("selected",selected).put("pending",pending).put("x",x).put("y",y).put("roadMapEnabled",tiles).put("boxes",pack(boxes.values())).put("list",pack(list.values()));
        byte[] data=o.toString().getBytes("UTF-8");FileOutputStream out=file.startWrite();
        try{out.write(data);file.finishWrite(out);}catch(Exception e){file.failWrite(out);throw e;}
    }
}
