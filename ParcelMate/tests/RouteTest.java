import kr.parcelmate.Routes;
import kr.parcelmate.Routes.Box;
import java.util.*;
import java.io.*;
import static kr.parcelmate.Routes.*;
public class RouteTest{
 public static void main(String[] args)throws Exception{
  assert gpsDistance(dist(37.4,127,37.4,127)).equals("g: 0 m");
  assert gpsDistance(499.9).equals("g: 500 m");
  assert gpsDistance(1000).equals("g: 1.0 km");
  assert gpsDistance(1530).equals("g: 1.5 km");
  ArrayList<Box> a=new ArrayList<>();
  for(int i=0;i<300;i++)a.add(new Box("P"+i,"addr"+(i/2),37.4+i/10*.003,127));
  Collections.shuffle(a,new Random(4));assign(a,37.399,127,120,false);
  assert groups(a).size()==30;
  MapStops pins=new MapStops(a);
  pins.select("A");
  for(int zoom:new int[]{18,12,3,12,18}){
   List<Box> visible=new ArrayList<>();
   for(Box b:pins.current())if(zoom<=12||b.lat<37.42)visible.add(b);
   assert visible.stream().allMatch(b->b.group.equals("A"));
   if(zoom<=12)assert visible.size()==10;
  }
  pins.select("AD");
  assert pins.current().size()==10&&pins.current().stream().allMatch(b->b.group.equals("AD"));
  pins.select(null);
  assert pins.current().equals(a);
  Box ungrouped=new Box("U","addr",37.4,127);
  pins=new MapStops(Arrays.asList(ungrouped,a.get(0)));
  pins.select("");
  assert pins.current().equals(Collections.singletonList(ungrouped));
  assert groups(a).get("A").size()==10;
  assert groups(a).get("AD").size()==10;
  assert label(26).equals("AA")&&label(701).equals("ZZ")&&label(702).equals("AAA");
  assert loadPosition("A",30).equals("차 문 가까이");
  assert loadPosition("AD",30).equals("가장 안쪽");
  assert loadPosition("AA",30).equals("문에서 27번째");
  Box b=groups(a).get("A").get(0);b.start=100;b.done=500;assert !b.completed();b.photo="a";
  Box other=groups(a).get("B").get(0);other.start=200;other.done=800;other.photo="b";
  Box extra=new Box("x","x",37.4001,127);a.add(extra);assign(a,37.399,127,120,true);
  assert extra.group.equals("A")&&completeCount(a)==2;
  assert stats(a)[0]==400&&stats(a)[1]==600;
  assert manifest(new ByteArrayInputStream("code,address,lat,lon\n001,\"X, Y\",37,127\n".getBytes())).get("001").address.equals("X, Y");
  try{manifest(new ByteArrayInputStream("x,a\nx,b".getBytes()));throw new Error();}catch(IOException ok){}
  assert !valid(Double.NaN,1)&&!valid(0,0);
  System.out.println("PASS: 300 parcels, 30 groups, stable addition, duplicate CSV, stats and proof");
 }
}
