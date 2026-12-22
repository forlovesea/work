package kr.parcelmate;

import java.util.*;

/** Diagram proportions only, not dimensions or payload ratings. */
final class Vehicle {
    enum Layout {
        MINI(50,155), SEDAN(42,135), SMALL_SUV(46,185), SUV(40,220),
        LARGE_SUV(34,245), VAN(26,280), MINI_CARGO(46,175), CARGO(23,310), BED(30,270), BUS(32,145);

        final int inset,depth;
        Layout(int inset,int depth){this.inset=inset;this.depth=depth;}
    }

    static final class Floor {
        final int width,depth;
        final String source;
        Floor(int width,int depth,String source){this.width=width;this.depth=depth;this.source=source;}
    }

    Floor floor(){
        return switch(name){
            // Overseas owner measurements in inches, rounded to 10 mm. See cargo-sources.md.
            case "카니발" -> new Floor(1220,1420,"해외 VIP 2열 뒤 · 3열 접음 · 약");
            case "팰리세이드" -> new Floor(1090,2130,"해외 1세대 · 2·3열 접음 · 약");
            case "PV5 카고" -> new Floor(1565,2255,"기아 일반형 화물실 제원 · 최대 폭");
            case "타스만" -> new Floor(1572,1512,"기아 적재함 제원 · 최대 폭");
            case "ST1 카고" -> new Floor(1810,2642,"현대 화물실 내측 제원");
            case "ST1 카고 냉동" -> new Floor(1750,2562,"현대 냉동실 내측 제원");
            default -> null;
        };
    }

    final String name;
    final Layout layout;
    private Vehicle(String name,Layout layout){this.name=name;this.layout=layout;}
    @Override public String toString(){return name;}

    private static void add(List<Vehicle> list,Layout layout,String... names){
        for(String name:names)list.add(new Vehicle(name,layout));
    }

    static List<Vehicle> models(String make){
        List<Vehicle> list=new ArrayList<>();
        if(make.equals("기아")){
            add(list,Layout.VAN,"카니발","카니발 하이리무진","PV5 패신저","PV5 WAV","카렌스","카스타","프레지오");
            add(list,Layout.MINI,"모닝","레이","레이 EV","비스토","프라이드","쏘울","쏘울 EV");
            add(list,Layout.SEDAN,"K3","K5","K7","K8","K9","EV4","스팅어","포르테","로체","오피러스","옵티마","쎄라토","스펙트라");
            add(list,Layout.SMALL_SUV,"셀토스","니로","니로 EV","니로 플러스","스토닉","EV3");
            add(list,Layout.SUV,"스포티지","EV5","EV6");
            add(list,Layout.LARGE_SUV,"쏘렌토","모하비","EV9","쏘렌토 R","레토나");
            add(list,Layout.MINI_CARGO,"레이 밴","레이 EV 밴");
            add(list,Layout.CARGO,"PV5 카고","PV5 내장탑차","PV5 냉동탑차","봉고Ⅲ 탑차","봉고Ⅲ 윙바디","봉고Ⅲ EV 탑차","봉고Ⅲ EV 윙바디");
            add(list,Layout.BED,"타스만","PV5 오픈베드","봉고Ⅲ","봉고Ⅲ EV","봉고Ⅲ 파워게이트","봉고Ⅲ EV 파워게이트");
            add(list,Layout.BUS,"그랜버드");
        }else if(make.equals("현대")){
            add(list,Layout.LARGE_SUV,"팰리세이드","싼타페","아이오닉 9","맥스크루즈","베라크루즈","테라칸");
            add(list,Layout.MINI,"캐스퍼","캐스퍼 일렉트릭","클릭","i30","벨로스터","아토스");
            add(list,Layout.SEDAN,"아반떼","쏘나타","그랜저","아이오닉","아이오닉 6","엑센트","베르나","i40","아슬란","에쿠스","제네시스","제네시스 쿠페","투스카니");
            add(list,Layout.SMALL_SUV,"베뉴","코나","코나 일렉트릭","갤로퍼");
            add(list,Layout.SUV,"투싼","넥쏘","아이오닉 5","투싼 ix");
            add(list,Layout.VAN,"스타리아","스타리아 라운지","스타리아 리무진","스타리아 일렉트릭","스타렉스","그랜드 스타렉스","트라제 XG","쏠라티");
            add(list,Layout.MINI_CARGO,"캐스퍼 밴");
            add(list,Layout.CARGO,"스타리아 카고","스타리아 카고 일렉트릭","그랜드 스타렉스 밴","ST1 카고","ST1 카고 냉동","포터Ⅱ 탑차","포터Ⅱ 윙바디","포터Ⅱ 일렉트릭 탑차");
            add(list,Layout.BED,"포터Ⅱ","포터Ⅱ 일렉트릭","마이티","파비스","엑시언트","메가트럭","뉴파워트럭");
            add(list,Layout.BUS,"카운티","카운티 일렉트릭","일렉시티","일렉시티 타운","유니버스","유니버스 수소전기버스","슈퍼 에어로시티","그린시티");
        }
        return list;
    }
}
