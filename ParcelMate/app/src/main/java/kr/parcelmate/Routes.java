package kr.parcelmate;
import java.util.*;
import java.io.*;
import java.nio.charset.StandardCharsets;
public final class Routes {
    public static class Box {
        public String code,address,group="",photo="";
        public double lat,lon;
        public long scanned,done,start;
        public Box(String id,String addr,double x,double y){
            code=id.trim();address=addr.trim();lat=x;lon=y;
        }
        public boolean completed(){return done>0&&!photo.isEmpty();}
    }
    /** Map selection is independent of camera position and zoom. Null means all groups. */
    public static final class MapStops {
        private final List<Box> all;
        private List<Box> active;
        public MapStops(List<Box> stops){
            all=Collections.unmodifiableList(new ArrayList<>(stops));
            active=all;
        }
        public List<Box> current(){return active;}
        public void select(String group){
            if(group==null){active=all;return;}
            List<Box> matches=new ArrayList<>();
            for(Box b:all)if(group.equals(b.group))matches.add(b);
            if(!matches.isEmpty())active=Collections.unmodifiableList(matches);
        }
    }
    public static String number(String id){
        return id.matches("[0-9][0-9 -]{6,30}[0-9]")?id.replace("-","").replace(" ",""):id;
    }
    public static Box existing(Map<String,Box> map,String id){
        if(map.containsKey(id))return map.get(id);
        String key=number(id);
        if(key.matches("[0-9]{8,}"))for(Box box:map.values())if(number(box.code).equals(key))return box;
        return null;
    }
    public static boolean valid(double x,double y){return Math.abs(x)<=85&&Math.abs(y)<=180&&(x!=0||y!=0);}
    public static String gpsDistance(double meters){
        return "g: "+(meters<1000?Math.round(meters)+" m":String.format(Locale.KOREA,"%.1f km",meters/1000));
    }
    public static double dist(double x,double y,double a,double b){
        double u=Math.sin(Math.toRadians(a-x)/2),v=Math.sin(Math.toRadians(b-y)/2);
        return 12742000*Math.asin(Math.min(1,Math.sqrt(u*u+Math.cos(Math.toRadians(x))*Math.cos(Math.toRadians(a))*v*v)));
    }
    public static String label(int index){
        String s="";
        for(int k=index+1;k>0;k=(k-1)/26)s=(char)(65+(k-1)%26)+s;
        return s;
    }
    public static String loadPosition(String group,int total){
        if(group.equals("A"))return "차 문 가까이";
        if(group.equals(label(total-1)))return "가장 안쪽";
        int n=0;for(int j=0;j<group.length();j++)n=n*26+group.charAt(j)-64;
        return "문에서 "+n+"번째";
    }
    public static final Comparator<String> ORDER=(a,b)->a.length()==b.length()?a.compareTo(b):Integer.compare(a.length(),b.length());
    public static TreeMap<String,List<Box>> groups(Collection<Box> boxes){
        TreeMap<String,List<Box>> g=new TreeMap<>(ORDER);
        for(Box b:boxes)if(!b.group.isEmpty())g.computeIfAbsent(b.group,k->new ArrayList<>()).add(b);
        return g;
    }
    // Every member lies within radius of its group's nearest-to-depot seed.
    public static void assign(List<Box> items,double x,double y,int radius,boolean freeze){
        if(!valid(x,y))throw new IllegalArgumentException("출발 좌표를 확인하세요");
        ArrayList<Box> sorted=new ArrayList<>(items);
        for(Box b:sorted)if(!valid(b.lat,b.lon))throw new IllegalArgumentException("미확인 주소가 있습니다");
        sorted.sort(Comparator.comparingDouble((Box b)->dist(x,y,b.lat,b.lon)).thenComparing(b->b.code));
        Map<String,Box> anchors=new TreeMap<>(ORDER);
        HashMap<String,String> same=new HashMap<>();
        for(Box b:sorted){
            if(!freeze)b.group="";
            if(b.group.length()>0){anchors.putIfAbsent(b.group,b);same.put(key(b),b.group);}
        }
        for(Box b:sorted){
            if(!b.group.isEmpty())continue;
            String group=same.get(key(b));
            if(group==null){
                double best=freeze?Double.POSITIVE_INFINITY:radius+0.001;
                for(Box a:anchors.values()){
                    double d=dist(b.lat,b.lon,a.lat,a.lon);
                    if(d<best){best=d;group=a.group;}
                }
            }
            if(group==null){
                int n=0;while(anchors.containsKey(label(n)))n++;
                group=label(n);b.group=group;anchors.put(group,b);
            }
            b.group=group;same.put(key(b),group);
        }
    }
    private static String key(Box b){return b.address.isEmpty()?b.lat+","+b.lon:b.address.replaceAll("\\s+","");}
    public static List<String> csv(String line){
        ArrayList<String> cols=new ArrayList<>();StringBuilder s=new StringBuilder();boolean q=false;
        for(int i=0;i<line.length();i++){
            char c=line.charAt(i);
            if(c=='"'){
                if(q&&i+1<line.length()&&line.charAt(i+1)=='"'){s.append(c);i++;}
                else q=!q;
            }else if(c==','&&!q){cols.add(s.toString().trim());s.setLength(0);}
            else s.append(c);
        }
        if(q)throw new IllegalArgumentException("CSV 따옴표 확인");
        cols.add(s.toString().trim());return cols;
    }
    public static LinkedHashMap<String,Box> manifest(InputStream stream)throws IOException{
        LinkedHashMap<String,Box> out=new LinkedHashMap<>();Set<String> seen=new HashSet<>();
        try(BufferedReader r=new BufferedReader(new InputStreamReader(stream,StandardCharsets.UTF_8))){
            String line;int i=0;
            while((line=r.readLine())!=null){
                i++;if(line.trim().isEmpty())continue;
                List<String> a=csv(line.replace("\ufeff",""));
                if(i==1&&(a.get(0).equalsIgnoreCase("code")||a.get(0).equals("송장번호")))continue;
                if(a.size()!=2&&a.size()!=4||a.get(0).isEmpty()||a.get(1).isEmpty()||!seen.add(number(a.get(0)))||out.size()>=3000)throw new IOException(i+"행 · 형식 또는 중복 확인");
                double x=0,y=0;
                if(a.size()==4&&!(a.get(2).isEmpty()&&a.get(3).isEmpty())){
                    try{x=Double.parseDouble(a.get(2));y=Double.parseDouble(a.get(3));}catch(Exception e){throw new IOException(i+"행 좌표 확인");}
                    if(!valid(x,y))throw new IOException(i+"행 좌표 범위 확인");
                }
                out.put(a.get(0),new Box(a.get(0),a.get(1),x,y));
            }
        }
        if(out.isEmpty())throw new IOException("목록이 비어 있습니다");
        return out;
    }
    public static int completeCount(Collection<Box> items){int n=0;for(Box b:items)if(b.completed())n++;return n;}
    public static long[] stats(Collection<Box> items){
        long min=Long.MAX_VALUE,max=0;
        for(Box b:items)if(b.completed()&&b.start>0&&b.done>=b.start){long d=b.done-b.start;min=Math.min(min,d);max=Math.max(max,d);}
        return new long[]{min==Long.MAX_VALUE?0:min,max};
    }
}
