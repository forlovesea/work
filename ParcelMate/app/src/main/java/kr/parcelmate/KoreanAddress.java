package kr.parcelmate;
import java.util.*;
import java.util.regex.*;
import java.text.Normalizer;
public final class KoreanAddress {
    private KoreanAddress(){}
    private static final Pattern FROM=Pattern.compile("보내[는실신]?\\s*(분|사람|곳|이)|발송[인자처]|송하인|보낸[분곳]|반품\\s*주소|출고지|발신[인자]|공급자");
    private static final Pattern TO=Pattern.compile("받[는으]\\s*(시는|실|신)?\\s*(분|사람|곳|이)|수[취령][인자처]|수하인|도착지|배송지|배달지");
    private static final Pattern OTHER=Pattern.compile("연락처|전화|주문번호|품명|상품명|배송\\s*(요청|메모|메세지|메시지)|공동현관|운송장|고객센터|박스수|취급주의|결제|요청사항|비밀번호|TEL",Pattern.CASE_INSENSITIVE);
    private static final Pattern REGION=Pattern.compile("(?:서울|부산|대구|인천|광주|대전|울산|세종|경기|강원|충북|충남|전북|전남|경북|경남|제주|충청[남북]|경상[남북]|전라[남북])(?:특별자치도|특별자치시|특별시|광역시|도|시)?(?=\\s|[가-힣])");
    private static final Pattern DISTRICT=Pattern.compile("[가-힣]{1,8}(?:시|군|구|읍|면)\\s*");
    private static final Pattern ROAD=Pattern.compile("(?:[가-힣0-9·.\\-]{1,28}(?:대로|로|길)(?:\\s*\\d{1,4}(?:번)?길)?|[가-힣0-9]{1,20}(?:동|리|가)\\s*(?:산\\s*)?)\\s*\\d{1,5}(?:\\s*-\\s*\\d{1,5})?(?!\\d|\\s*(?:동|호|층))");
    private static final Pattern UNIT=Pattern.compile("(?:[A-Za-z가-힣0-9]{1,8}\\s*동\\s*)?(?:[B지하]*\\d{1,5}\\s*층\\s*)?\\d{1,6}\\s*호|\\d{1,4}\\s*동(?:\\s*\\d{1,5}\\s*호)?|(?:\\d{1,3}\\s*[,·/]\\s*)*\\d{1,3}\\s*층|\\d{2,4}-\\d{3,4}");
    private static final Pattern PHONE=Pattern.compile("(?:\\+82[- ]?|0)[0-9*]{1,3}[- .)]*[0-9*]{3,4}[- .]*[0-9*]{4}|[0-9]{9,}");
    private static String tidy(String v){
        return Normalizer.normalize(v,Normalizer.Form.NFKC).replaceAll("[\\t \\u00a0]+"," ").replaceAll("[|:：]"," ").replaceAll("(?<=\\d)\\s*-\\s*(?=\\d)","-").trim();
    }
    public static String street(String addr){
        String s=tidy(addr);
        Matcher m=ROAD.matcher(s);if(!m.find())return "";
        return s.substring(0,m.end()).trim();
    }
    public static String building(String address){
        return street(address).replaceFirst("^서울(?:특별시|시)?\\s+","서울 ")
            .replaceFirst("^경기(?:도)?\\s+","경기 ")
            .replaceFirst("^(.*?[구군시])\\s+[가-힣0-9]+동\\s+(?=[가-힣0-9]+(?:로|길))","$1 ")
            .replaceAll("\\s+"," ");
    }
    // Keep apartment numbers, recipient names and contact details off map markers.
    public static String mapTitle(String address){
        String road=street(address);
        if(road.isEmpty())return "배송지";
        String tail=tidy(address).substring(road.length()).trim()
            .replaceFirst("^\\([가-힣0-9]+[동리가]\\)\\s*","")
            .replaceFirst("^\\([가-힣0-9]+[동리가],\\s*","")
            .replaceFirst("^[, (]+","").split("[)\\[\\]*]|\\s*(?:지하|B)?\\d+(?:[,·/]\\d+)*\\s*(?:동|층|호)",2)[0].trim();
        if(tail.matches("[가-힣a-zA-Z0-9 .·-]{2,26}")&&!PHONE.matcher(tail).find()
            &&(UNIT.matcher(address.substring(Math.min(address.length(),road.length()))).find()
            ||tail.matches(".*(빌딩|아파트|타워|센터|상가|빌라|오피스텔|학교|병원|테크노|회관|프라자|플라자)$")))return tail;
        return shortRoad(address);
    }
    public static String shortRoad(String address){
        String road=street(address);
        return road.isEmpty()?"배송지":road.replaceFirst("^.*\\s(?=[^ ]+\\s+\\d+(?:-\\d+)?$)","");
    }
    public static int floor(String address){
        Matcher m=Pattern.compile("(\\d{1,3})(?:[,·/]\\d{1,3})*\\s*층").matcher(address);
        return m.find()?Integer.parseInt(m.group(1)):Integer.MAX_VALUE;
    }
    private static String sanitize(String s){
        s=PHONE.matcher(s).replaceAll(" ").replaceAll("\\[?\\b\\d{5}\\b\\]?\\s*(?=[가-힣])"," ");
        s=s.replaceAll("^(?:주소|배송지|우편번호|수취인)\\s*","").trim();
        Matcher region=REGION.matcher(s);
        if(region.find()&&region.start()<24&&!ROAD.matcher(s.substring(0,region.start())).find())s=s.substring(region.start());
        s=tidy(s);
        String road=street(s);
        if(road.isEmpty())return "";
        String tail=s.substring(road.length()).trim();
        Matcher u=UNIT.matcher(tail);
        if(u.find()&&u.start()<=32){
            String detail=tail.substring(0,u.end()).replaceAll("^[, ]+","");
            detail=detail.replaceAll("\\s*\\[.*$","").trim();
            if(!detail.contains("*")&&!detail.contains("전화"))return road+" "+detail;
        }
        return road;
    }
    public static List<String> candidates(String raw){
        LinkedHashMap<String,Integer> scores=new LinkedHashMap<>();
        int who=0;
        List<String> lines=new ArrayList<>();List<Integer> roles=new ArrayList<>();
        for(String row:raw.replace("\r","\n").split("\n")){
            String l=tidy(row).replaceAll("받\\s*는\\s*분","받는분").replaceAll("보\\s*내\\s*는\\s*분","보내는분")
                .replaceAll("(로|길)\\s+(\\d{1,4}(?:번)?길)","$1$2")
                .replaceAll("(?<=\\d)\\s*[,·/]\\s*(?=\\d{1,3}층)",",");
            if(l.matches("^[가-힣]+\\d+\\s+\\d+-\\d+.*"))continue;
            if(l.isEmpty())continue;
            Matcher a=FROM.matcher(l),b=TO.matcher(l);
            if(b.find()){who=2;l=l.substring(b.end());}
            else if(a.find()){who=-1;l=l.substring(a.end());}
            Matcher end=OTHER.matcher(l);if(end.find())l=l.substring(0,end.start());
            if(who<0&&row.contains("운송장"))who=0;
            if(who<0||l.trim().isEmpty()){lines.add("");roles.add(who);continue;}
            lines.add(l.trim());roles.add(who);
        }
        for(int i=0;i<lines.size();i++){
            String t=lines.get(i);if(t.isEmpty())continue;
            if(!REGION.matcher(t).find()&&!DISTRICT.matcher(t).find()&&!ROAD.matcher(t).find()&&!t.matches(".*[가-힣](길|로|동|리)$"))continue;
            if(street(t).isEmpty()&&i+1<lines.size()&&roles.get(i).equals(roles.get(i+1))&&!lines.get(i+1).isEmpty()){
                String n=lines.get(i+1);
                if(!REGION.matcher(n).lookingAt())t+=" "+n;
            }
            if(i+1<lines.size()&&roles.get(i).equals(roles.get(i+1))){
                String n=lines.get(i+1);
                if(!n.isEmpty()&&!REGION.matcher(n).lookingAt()&&UNIT.matcher(n).find()&&!ROAD.matcher(n).find()&&!t.endsWith(n))t+=" "+n;
            }
            String addr=sanitize(t);if(addr.isEmpty()||addr.length()>110)continue;
            int score=roles.get(i)*20+(REGION.matcher(addr).lookingAt()?10:0)+(DISTRICT.matcher(addr).find()?5:0)+(addr.length()>street(addr).length()?2:0);
            scores.put(addr,Math.max(scores.getOrDefault(addr,-1),score));
        }
        List<String> choices=new ArrayList<>(scores.keySet());choices.sort((a,b)->scores.get(b)-scores.get(a));
        ArrayList<String> result=new ArrayList<>();
        for(String addr:choices){
            boolean suffix=false;for(String old:result)if(old.endsWith(addr)||old.startsWith(addr+" "))suffix=true;
            if(!suffix)result.add(addr);
            if(result.size()==5)break;
        }
        return result;
    }
}
