import java.awt.*;
import java.awt.image.BufferedImage;
import java.io.*;
import javax.imageio.ImageIO;
import com.google.zxing.*;
import com.google.zxing.common.BitMatrix;
public class OcrLabel {
 public static void main(String[] args)throws Exception{
  BufferedImage page=new BufferedImage(1250,750,BufferedImage.TYPE_INT_RGB);
  Graphics2D g=page.createGraphics();
  g.setRenderingHint(RenderingHints.KEY_TEXT_ANTIALIASING,RenderingHints.VALUE_TEXT_ANTIALIAS_ON);
  g.setColor(Color.WHITE);g.fillRect(0,0,1250,750);
  g.setColor(Color.BLACK);g.setFont(new Font("Malgun Gothic",Font.BOLD,30));g.drawString("배송별   /   테스트 전용 가상 송장",55,60);
  BitMatrix m=new MultiFormatWriter().encode("OCR001234567",BarcodeFormat.CODE_128,960,149);
  for(int y=0;y<m.getHeight();y++)for(int x=0;x<m.getWidth();x++)if(m.get(x,y))page.setRGB(x+125,y+92,0xff000000);
  g.setFont(new Font("Monospaced",Font.BOLD,34));g.drawString("OCR001234567",475,285);
  g.drawLine(55,315,1195,315);
  g.setFont(new Font("Malgun Gothic",Font.BOLD,45));g.drawString("받는 분",65,388);
  g.setFont(new Font("Malgun Gothic",Font.BOLD,65));g.drawString("서울특별시 강남구 테헤란로 152",65,490);
  g.drawString("101동 1203호",65,578);
  g.drawLine(55,618,1195,618);g.setFont(new Font("Malgun Gothic",Font.PLAIN,29));g.drawString("보내는 분   부산광역시 해운대구 센텀중앙로 77",65,690);
  g.dispose();ImageIO.write(page,"png",new File("examples/ocr-label.png"));
 }
}
