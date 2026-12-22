package kr.parcelmate;
import com.google.mlkit.vision.common.InputImage;
import com.google.mlkit.vision.text.TextRecognizer;
import com.google.mlkit.vision.text.TextRecognition;
import com.google.mlkit.vision.text.Text;
import com.google.mlkit.vision.text.korean.KoreanTextRecognizerOptions;
import java.util.*;
final class HangulReader{
    interface Callback{void result(List<String> choices,boolean failed);}
    private final TextRecognizer model=TextRecognition.getClient(new KoreanTextRecognizerOptions.Builder().build());
    void run(byte[] image,int width,int height,int rotation,Callback callback){
        InputImage input=InputImage.fromByteArray(image,width,height,rotation,InputImage.IMAGE_FORMAT_NV21);
        model.process(input).addOnCompleteListener(task->{
            if(!task.isSuccessful()){callback.result(Collections.emptyList(),true);return;}
            StringBuilder lines=new StringBuilder();
            for(Text.TextBlock block:task.getResult().getTextBlocks())
                for(Text.Line line:block.getLines())lines.append(line.getText()).append((char)10);
            callback.result(KoreanAddress.candidates(lines.toString()),false);
        });
    }
    void close(){model.close();}
}
