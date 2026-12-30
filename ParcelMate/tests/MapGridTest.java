package kr.parcelmate;

public class MapGridTest {
    public static void main(String[] args){
        for(int[] dims:new int[][]{{320,350},{360,450},{410,550},{720,300}}){
            int w=dims[0],h=dims[1];
            MapGrid grid=new MapGrid(w,h);
            grid.reserve(150,120,11);
            grid.reserve(150,90,15);
            MapGrid.Slot s=grid.label(150,120,25);
            assert s!=null && s.x==150 && s.y==142;
            assert grid.label(150,120,25).x==188;
            assert grid.label(150,120,25).x==112;
            assert grid.label(150,120,25)==null;
            assert grid.label(w-20,h-55,25)==null;
            assert grid.label(15,h-35,25)==null;
            assert grid.label(115,5,25).y==27;
        }
        System.out.println("PASS: nearby distance labels avoid pins, GPS, controls and other labels");
    }
}
