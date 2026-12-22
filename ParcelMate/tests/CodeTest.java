import java.awt.*;
import java.awt.image.BufferedImage;
import java.nio.file.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import javax.imageio.ImageIO;
import com.google.zxing.*;
import com.google.zxing.common.*;
public class CodeTest {
 public static void main(String[] args)throws Exception{
    Path dir=Paths.get("examples");Files.createDirectories(dir);
    StringBuilder csv=new StringBuilder("code,address,lat,lon\n");
    BufferedImage sheet=new BufferedImage(1040,1390,BufferedImage.TYPE_INT_RGB);
    Graphics2D g=sheet.createGraphics();g.setColor(Color.WHITE);g.fillRect(0,0,1040,1390);
    g.setColor(new Color(0x143744));g.setFont(new Font("Malgun Gothic",Font.BOLD,36));g.drawString("배송별   /   연습용 송장 3건",45,65);
    for(int i=1;i<=3;i++){
        String code="BOX00"+i,addr="연습로 "+i+"번지",lat="37.56"+(5+i),lon="126.9"+(70+i*6);
        csv.append(code+","+addr+","+lat+","+lon+"\n");
        String qr=code+"|"+addr+"|"+lat+"|"+lon;
        int y=110+(i-1)*420;
        g.setColor(new Color(0xe5f1ee));g.fillRoundRect(26,y,988,390,22,22);
        g.setColor(new Color(0x143744));g.setFont(new Font("Malgun Gothic",Font.BOLD,26));g.drawString(code+"   ·   "+addr,55,y+45);
        for(int j=0;j<2;j++){
            BarcodeFormat type=j==0?BarcodeFormat.QR_CODE:BarcodeFormat.CODE_128;
            String payload=j==0?qr:code;
            BitMatrix m=new MultiFormatWriter().encode(payload,type,j==0?300:570,j==0?300:154,Collections.singletonMap(EncodeHintType.CHARACTER_SET,"UTF-8"));
            int w=m.getWidth(),h=m.getHeight();int[] pix=new int[w*h];
            for(int t=0;t<h;t++)for(int x=0;x<w;x++)pix[t*w+x]=m.get(x,t)?0xff000000:0xffffffff;
            BufferedImage img=new BufferedImage(w,h,BufferedImage.TYPE_INT_RGB);img.setRGB(0,0,w,h,pix,0,w);
            g.drawImage(img,j==0?55:410,y+(j==0?65:130),null);
            Result result=new MultiFormatReader().decode(new BinaryBitmap(new HybridBinarizer(new RGBLuminanceSource(w,h,pix))));
            if(!result.getText().equals(payload)||result.getBarcodeFormat()!=type)throw new Error();
        }
    }
    g.dispose();ImageIO.write(sheet,"png",dir.resolve("labels.png").toFile());
    Files.write(dir.resolve("manifest.csv"),csv.toString().getBytes(StandardCharsets.UTF_8));
    System.out.println("PASS: 3 Korean QR and 3 Code 128 round trips");
 }
}
