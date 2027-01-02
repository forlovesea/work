package kr.chamber.monitor

import android.graphics.Bitmap
import android.graphics.BitmapFactory
import androidx.compose.foundation.*
import androidx.compose.foundation.gestures.rememberTransformableState
import androidx.compose.foundation.gestures.transformable
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import kotlinx.coroutines.*
import kotlinx.coroutines.channels.Channel
import okhttp3.*
import okio.ByteString
import java.io.File

internal val widths=listOf("640","1280","1920","2560")
internal class Speed {
    var level=1
    var good=0
    fun sample(ms:Long,n:Int):String {
        if(ms>1200){ level=maxOf(0,level-1);good=0 }
        else if(ms<680){
            if(++good>=3){level=minOf(3,level+1);good=0}
        } else good=0
        val bars=1+listOf(1400,850,480).count{ms<it}
        return "▂▄▆█".take(bars)+"·".repeat(4-bars)+"  %.2f Mbps".format(n*.008/ms.coerceAtLeast(1))
    }
}

private fun File.photos()=listFiles()?.filter{it.name.matches(Regex("Chamber_[0-9]+[.]jpg"))}?.sortedByDescending{it.name}.orEmpty()
private fun decode(data:ByteArray):Bitmap? {
    val opts=BitmapFactory.Options().apply{inJustDecodeBounds=true}
    BitmapFactory.decodeByteArray(data,0,data.size,opts)
    if(opts.outWidth !in 1..4096 || opts.outHeight !in 1..4096 || opts.outWidth.toLong()*opts.outHeight>9000000)return null
    return BitmapFactory.decodeByteArray(data,0,data.size)
}

@Composable private fun Large(image:Bitmap?,close:()->Unit,controls:@Composable ()->Unit){
    Dialog(onDismissRequest=close,properties=DialogProperties(usePlatformDefaultWidth=false,decorFitsSystemWindows=false)){
        var zoom by remember{mutableFloatStateOf(1f)}
        var offset by remember{mutableStateOf(Offset.Zero)}
        val touch=rememberTransformableState { z,p,_ ->
            zoom=(zoom*z).coerceIn(1f,6f)
            offset=if(zoom<=1f) Offset.Zero else offset+p
        }
        Box(Modifier.fillMaxSize().background(Color.Black).safeDrawingPadding()){
            if(image!=null)Image(image.asImageBitmap(),"확대 영상",Modifier.fillMaxSize().graphicsLayer{
                scaleX=zoom;scaleY=zoom;translationX=offset.x;translationY=offset.y
            }.transformable(touch))
            else Text("영상 대기",color=Color.White,modifier=Modifier.align(Alignment.Center))
            Row(Modifier.align(Alignment.TopEnd)){
                Button(onClick={zoom=1f;offset=Offset.Zero}){Text("원래 크기")}
                Button(onClick=close){Text("닫기")}
            }
            Row(Modifier.align(Alignment.BottomCenter)){controls()}
        }
    }
}

@Composable internal fun Camera(base:String,token:String,user:String,show:(Bitmap?)->Unit){
    val named=user.isNotBlank() && user!="guest"
    val folder=File(LocalContext.current.filesDir,"camera-"+user.filter{it.isLetterOrDigit()})
    var image by remember{mutableStateOf<Bitmap?>(null)}
    var full by remember{mutableStateOf(false)}
    var choice by remember{mutableStateOf("자동")}
    var signal by remember{mutableStateOf("측정 중")}
    var note by remember{mutableStateOf("")}
    var fallback by remember{mutableStateOf(false)}
    var photo by remember{mutableStateOf(false)}
    var files by remember{mutableStateOf(emptyList<File>())}
    var pos by remember{mutableIntStateOf(-1)}
    LaunchedEffect(token,named,choice){
        val speed=Speed()
        var legacy=!named
        fallback=false
        while(isActive){
            val frames=Channel<ByteString>(1, kotlinx.coroutines.channels.BufferOverflow.DROP_OLDEST)
            val builder=request(base+"ws/video",token)
            if(!legacy)builder.header("X-Chamber-Media","pull")
            val socket=http.newWebSocket(builder.build(),object:WebSocketListener(){
                override fun onMessage(ws:WebSocket,bytes:ByteString){
                    if(bytes.size<=8388608)frames.trySend(bytes) else frames.close()
                }
                override fun onFailure(ws:WebSocket,t:Throwable,response:Response?){frames.close()}
                override fun onClosing(ws:WebSocket,code:Int,reason:String){frames.close()}
            })
            try{
                while(isActive){
                    val snap=photo && !legacy
                    val start=android.os.SystemClock.elapsedRealtime()
                    if(!legacy && !socket.send(if(snap)"photo" else if(choice=="자동")widths[speed.level] else choice))break
                    val packet=withTimeoutOrNull(if(snap)20000L else 6000L){frames.receiveCatching().getOrNull()}
                    if(packet==null){
                        if(snap){photo=false;note="캡처 응답 없음"}
                        if(!legacy && image==null){legacy=true;fallback=true;note="기본 영상 · 서버 및 Windows 업데이트 확인"}
                        break
                    }
                    val elapsed=android.os.SystemClock.elapsedRealtime()-start
                    val data=packet.toByteArray()
                    val bitmap=withContext(Dispatchers.Default){decode(data)}
                    if(snap){
                        photo=false
                        if(bitmap==null){note="캡처 실패 · stream1을 확인하세요";continue}
                        try{
                            files=withContext(Dispatchers.IO){
                                folder.mkdirs()
                                val file=File(folder,"Chamber_"+System.currentTimeMillis()+".jpg")
                                file.writeBytes(data)
                                folder.photos().drop(30).forEach{it.delete()}
                                folder.photos()
                            }
                            note="저장 완료 · ${bitmap.width} × ${bitmap.height}"
                        }catch(e:java.io.IOException){note="저장 실패 · 저장 공간 확인"}
                        continue
                    }
                    image=bitmap;show(bitmap)
                    if(bitmap==null){
                        signal="영상 대기 · Windows 연결 확인"
                        delay(750)
                    }else{
                        signal=speed.sample(elapsed,data.size)+" · ${bitmap.width} × ${bitmap.height}"
                        if(!legacy)delay((400-elapsed).coerceAtLeast(0))
                    }
                }
            }finally{socket.cancel();frames.cancel();image=null;show(null);signal="영상 재연결 중"}
            if(legacy && named){photo=false;delay(1500);legacy=false;fallback=false}else delay(1000)
        }
    }
    DisposableEffect(Unit){onDispose{show(null)}}
    Text(signal)
    if(named)Row(Modifier.horizontalScroll(rememberScrollState())){
        for(v in listOf("자동")+widths)FilterChip(selected=v==choice,enabled=!photo,onClick={choice=v},label={Text(v)})
    }
    image?.let{Image(it.asImageBitmap(),"실시간 영상",Modifier.fillMaxWidth().clickable{full=true})}
    val capture:@Composable ()->Unit={
        if(named)Button(enabled=!photo && image!=null && !fallback,onClick={photo=true;note="고화질 캡처 중…"}){Text(if(photo)"저장 중" else "고화질 캡처")}
    }
    Row(Modifier.horizontalScroll(rememberScrollState())){
        Button(onClick={full=true}){Text("전체 화면")}
        capture()
        if(named)OutlinedButton(onClick={files=folder.photos();pos=if(files.isEmpty())-1 else 0;if(pos<0)note="저장한 사진 없음"}){Text("사진함")}
    }
    if(note.isNotEmpty())Text(note)
    if(full)Large(image,{full=false}){capture();Text(note,color=Color.White)}
    if(pos in files.indices){
        val file=files[pos]
        val saved by produceState<Bitmap?>(null,file){value=withContext(Dispatchers.IO){BitmapFactory.decodeFile(file.path)}}
        Large(saved,{pos=-1}){
            Button(enabled=pos>0,onClick={pos--}){Text("최신 쪽")}
            Text(java.text.SimpleDateFormat("MM/dd HH:mm:ss").format(java.util.Date(file.lastModified()))+"  ${pos+1}/${files.size}",color=Color.White)
            Button(enabled=pos<files.lastIndex,onClick={pos++}){Text("이전")}
        }
    }
}
