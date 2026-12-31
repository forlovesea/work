package kr.chamber.monitor

import android.graphics.BitmapFactory
import androidx.compose.foundation.Image
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.*
import kotlinx.coroutines.channels.Channel
import okhttp3.*
import okhttp3.RequestBody.Companion.toRequestBody
import okio.ByteString
import org.json.JSONObject
import java.util.concurrent.TimeUnit

private val http = OkHttpClient.Builder().followRedirects(false).followSslRedirects(false)
    .pingInterval(12,TimeUnit.SECONDS).callTimeout(12,TimeUnit.SECONDS).build()
private class Denied : Exception()
private fun request(url:String, key:String) = Request.Builder().url(url)
    .header("Authorization","Bearer $key")
private suspend fun api(base:String, path:String, key:String) = withContext(Dispatchers.IO) {
    val builder=request(base+path,key)
    if(path!="events") builder.post(ByteArray(0).toRequestBody())
    http.newCall(builder.build()).execute().use {
        if(it.code==401) throw Denied()
        check(it.isSuccessful)
        JSONObject(it.body!!.string())
    }
}
private fun alarm(d:JSONObject) = d.optString("sensor_id")+"  "+d.optString("type")+"  "+d.optString("ts")

@Composable fun LiveDashboard() {
    val context=androidx.compose.ui.platform.LocalContext.current
    val vault=remember { SessionVault(context.applicationContext) }
    val saved=remember { vault.read() }
    var host by remember { mutableStateOf(saved?.first?.removePrefix("https://")?.substringBefore("/") ?: "") }
    var code by remember { mutableStateOf("") }
    var active by remember { mutableStateOf(saved!=null) }
    var status by remember { mutableStateOf("등록 대기") }
    var state by remember { mutableStateOf<JSONObject?>(null) }
    var history by remember { mutableStateOf(listOf<String>()) }
    var video by remember { mutableStateOf(false) }
    var frame by remember { mutableStateOf<android.graphics.Bitmap?>(null) }
    var access by remember { mutableStateOf("") }
    var refresh by remember { mutableStateOf(saved?.second ?: "") }
    var base by remember { mutableStateOf(saved?.first ?: "") }
    val scope=rememberCoroutineScope()
    LaunchedEffect(active) {
        if(!active) return@LaunchedEffect
        var expiry=0L
        while(isActive) {
            try {
                status="연결 중"
                if(android.os.SystemClock.elapsedRealtime()>=expiry) {
                    val grant=if(refresh.isEmpty()) api(base,"enroll",code) else api(base,"refresh",refresh)
                    code=""
                    access=grant.getString("access_token")
                    refresh=grant.getString("refresh_token")
                    vault.save(base,refresh)
                    expiry=android.os.SystemClock.elapsedRealtime()+grant.getLong("expires_in")*1000
                }
                val messages=Channel<String>(128)
                val socket=http.newWebSocket(request(base+"ws/state",access).build(),object:WebSocketListener(){
                    override fun onMessage(ws:WebSocket,text:String) {
                        if(!messages.trySend(text).isSuccess) messages.close()
                    }
                    override fun onFailure(ws:WebSocket,t:Throwable,response:Response?) { messages.close() }
                    override fun onClosing(ws:WebSocket,code:Int,reason:String) { messages.close() }
                })
                try {
                    val rows=api(base,"events",access).getJSONArray("items")
                    history=(0 until rows.length()).map { alarm(rows.getJSONObject(it)) }
                    while(isActive && android.os.SystemClock.elapsedRealtime()<expiry) {
                        val msg=withTimeoutOrNull(22000){ messages.receiveCatching().getOrNull() } ?: break
                        val obj=JSONObject(msg)
                        when(obj.optString("type")){
                            "state" -> { state=obj; status="WSS 연결됨" }
                            "incident" -> history=(listOf(alarm(obj.getJSONObject("data")))+history).distinct().take(100)
                        }
                    }
                } finally { socket.cancel(); messages.cancel() }
            } catch(e:CancellationException){ throw e }
            catch(e:Denied){ vault.clear(); active=false; code=""; refresh=""; access=""; status="인증 만료 · 재등록 필요"; state=null; history=emptyList(); break }
            catch(e:Exception){ }
            state=null
            status="연결 중단 · 재시도 중"
            delay(2000)
        }
    }
    val online=state?.optBoolean("online")==true
    LaunchedEffect(video,access,online) {
        frame=null
        if(!video || !online) return@LaunchedEffect
        while(isActive) {
            val frames=Channel<ByteString>(Channel.CONFLATED)
            val socket=http.newWebSocket(request(base+"ws/video",access).build(),object:WebSocketListener(){
                override fun onMessage(ws:WebSocket,bytes:ByteString) { if(bytes.size<=262144) frames.trySend(bytes) }
                override fun onFailure(ws:WebSocket,t:Throwable,response:Response?) { frames.close() }
                override fun onClosing(ws:WebSocket,code:Int,reason:String) { frames.close() }
            })
            try {
                while(isActive) {
                    val bytes=withTimeoutOrNull(5000){frames.receiveCatching().getOrNull()} ?: break
                    frame=withContext(Dispatchers.Default){ BitmapFactory.decodeByteArray(bytes.toByteArray(),0,bytes.size) }
                }
            } finally { socket.cancel(); frames.cancel(); frame=null }
            delay(3000)
        }
    }
    Column(Modifier.fillMaxSize().safeDrawingPadding().verticalScroll(rememberScrollState()).padding(20.dp),
        verticalArrangement=Arrangement.spacedBy(14.dp)){
        Text("챔버 누수 감시   v0.0.3",style=MaterialTheme.typography.headlineSmall)
        Text(status)
        if(!active){
            OutlinedTextField(host,{host=it.trim()},label={Text("서버 주소:11443")},singleLine=true)
            OutlinedTextField(code,{code=it.trim()},label={Text("일회용 등록 코드")},singleLine=true,
                visualTransformation=PasswordVisualTransformation())
            Button(enabled=code.length>=20,onClick={
                if(host.matches(Regex("[A-Za-z0-9.-]+(:[0-9]{1,5})?"))){
                    base="https://$host/mobile/v1/"
                    active=true
                } else status="서버 주소 확인 필요"
            }){Text("등록 및 연결")}
            Text("시험용 · 등록 후 자동 재접속합니다. 로그아웃하면 새 코드가 필요합니다.")
        } else {
            val d=state?.optJSONObject("data")
            Text(if(online) "CHAMBER 01  /  "+d?.optString("mode") else "OFFLINE · 상태 미확인")
            if(online && d!=null) {
                for(id in listOf("S1","S2")){
                    val value=d.getJSONObject("sensors").getJSONObject(id).getString("state")
                    Text("$id     $value",color=if(value=="WET")Color.Red else MaterialTheme.colorScheme.onSurface,
                        style=MaterialTheme.typography.headlineMedium)
                }
                val p=d.getJSONObject("power")
                val watts=if(p.optString("meter_quality")=="VALID") p.optString("watts") else "--"
                Text("출력 "+p.optString("output")+"    $watts W    "+p.optString("meter_quality"))
                OutlinedButton(onClick={video=!video}){Text(if(video)"영상 닫기" else "시험 영상 보기")}
                if(video) frame?.let { Image(it.asImageBitmap(),"시험 영상",Modifier.fillMaxWidth()) } ?: Text("영상 대기")
            }
            Button(onClick={
                vault.clear()
                val old=access
                val url=base
                active=false; state=null; access=""; refresh=""; code=""; history=emptyList(); video=false
                status="연결 종료"
                if(old.isNotEmpty()) scope.launch { runCatching { api(url,"logout",old) } }
            }){Text("연결 종료 및 로그아웃")}
            Text("최근 알람",style=MaterialTheme.typography.titleLarge)
            history.forEach { Text(it) }
        }
    }
}
