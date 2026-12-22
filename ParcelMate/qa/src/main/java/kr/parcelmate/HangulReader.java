package kr.parcelmate;
import java.util.*;
final class HangulReader{
    interface Callback{void result(List<String> choices,boolean failed);}
    void run(byte[] image,int width,int height,int rotation,Callback callback){callback.result(Collections.emptyList(),true);}
    void close(){}
}
