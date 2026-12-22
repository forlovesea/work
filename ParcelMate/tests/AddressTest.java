import java.util.*;
import static kr.parcelmate.KoreanAddress.*;
public class AddressTest{
    static void expect(String input,String addr,String query){
        List<String> a=candidates(input);
        if(a.isEmpty()||!a.get(0).equals(addr)||!street(a.get(0)).equals(query))throw new AssertionError(input+" => "+a);
    }
    public static void main(String[] args){
        expect("보내는 분 서울시 강남구 역삼로 10\n받는 분 홍*동 010-1234-5678\n[12345] 경기도 수원시 영통구 광교로 123-4\n101동 1203호\n배송메모 문 앞","경기도 수원시 영통구 광교로 123-4 101동 1203호","경기도 수원시 영통구 광교로 123-4");
        expect("수취인: 부산광역시 해운대구 센텀중앙로 77 (우동) 3층","부산광역시 해운대구 센텀중앙로 77 (우동) 3층","부산광역시 해운대구 센텀중앙로 77");
        expect("서울특별시 강남구\n테헤란로 152\n010-0000-0000","서울특별시 강남구 테헤란로 152","서울특별시 강남구 테헤란로 152");
        expect("경기 성남시 분당구 정자동 12-3 202동 502호","경기 성남시 분당구 정자동 12-3 202동 502호","경기 성남시 분당구 정자동 12-3");
        expect("서울 송파구 올림픽로35길 10","서울 송파구 올림픽로35길 10","서울 송파구 올림픽로35길 10");
        expect("제주특별자치도 제주시 연삼로 11 201호","제주특별자치도 제주시 연삼로 11 201호","제주특별자치도 제주시 연삼로 11");
        assert candidates("보내는 분 서울 강남구 테헤란로 123").isEmpty();
        assert candidates("홍길동 010-1234-5678\n배송요청사항: 비밀번호 1234").isEmpty();
        assert candidates("받는 분\n서울시 강동구 강동대로 88\n보내는 분\n부산 해운대구 센텀로 99").size()==1;
        expect("보 내 는 분 서울 강남구 삼성로82길 24\n받 는 분\n서울특별시 강서구 등촌동 화곡로68길 15 아벨테크노 13,15층 (주)","서울특별시 강서구 등촌동 화곡로68길 15 아벨테크노 13,15층","서울특별시 강서구 등촌동 화곡로68길 15");
        expect("받는분\n서울시 강서구 화곡로 68길 15 아벨테크노 15층 연구소","서울시 강서구 화곡로68길 15 아벨테크노 15층","서울시 강서구 화곡로68길 15");
        assert building("서울특별시 강서구 등촌동 화곡로68길 15").equals(building("서울시 강서구 화곡로68길 15"));
        assert floor("13,15층")==13;
        assert kr.parcelmate.Routes.number("0012-3456-7890").equals("001234567890");
        assert mapTitle("서울 강서구 화곡로68길 15 (등촌동)아벨테크노 13,15층").equals("아벨테크노");
        assert shortRoad("서울시 강서구 화곡로68길 15").equals("화곡로68길 15");
        assert mapTitle("경기도 수원시 영통구 광교로 123-4 101동 1203호").equals("광교로 123-4");
        assert mapTitle("서울 강남구 테헤란로 123 한빛빌딩").equals("한빛빌딩");
        System.out.println("PASS: Korean addresses, split lines, sender exclusion, units, privacy");
    }
}
