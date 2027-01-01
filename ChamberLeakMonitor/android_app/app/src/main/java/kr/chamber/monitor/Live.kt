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

internal val http = OkHttpClient.Builder().followRedirects(false).followSslRedirects(false)
    .pingInterval(12,TimeUnit.SECONDS).callTimeout(12,TimeUnit.SECONDS).build()
private class Denied : Exception()
internal fun request(url:String, key:String) = Request.Builder().url(url)
    .header("Authorization","Bearer $key")
private suspend fun api(http:OkHttpClient,base:String, path:String, key:String,login:String="",password:String="") = withContext(Dispatchers.IO) {
    val builder=request(base+path,key)
    if(path=="enroll" && login.isNotEmpty()){
        builder.header("X-Chamber-Login",android.util.Base64.encodeToString(
            "$login:$password".toByteArray(Charsets.UTF_8),android.util.Base64.NO_WRAP))
    }
    if(path!="events" && path!="state") builder.post(ByteArray(0).toRequestBody())
    http.newCall(builder.build()).execute().use {
        if(it.code==401) throw Denied()
        check(it.isSuccessful)
        JSONObject(it.body!!.string())
    }
}
private fun alarm(d:JSONObject) = d.optString("sensor_id")+"  "+d.optString("type")+"  "+d.optString("ts")

@Composable fun LiveDashboard() {
    val context=androidx.compose.ui.platform.LocalContext.current
    var notifications by remember { mutableStateOf(context.getSystemService(android.app.NotificationManager::class.java).areNotificationsEnabled()) }
    val permission=androidx.activity.compose.rememberLauncherForActivityResult(androidx.activity.result.contract.ActivityResultContracts.RequestPermission()){notifications=it}
    val vault=remember { SessionVault(context.applicationContext) }
    val saved=remember { vault.read()?.takeIf { runCatching { privateClient(it.third) }.isSuccess } }
    var cert by remember { mutableStateOf(saved?.third ?: "") }
    val http=remember(cert){runCatching { privateClient(cert) }.getOrNull()}
    if(http==null){
        Column(Modifier.safeDrawingPadding().padding(20.dp)){
            Text("노트북 시험 인증서 만료 또는 오류")
            Button(onClick={vault.clear();cert=""}){Text("등록 초기화")}
        }
        return
    }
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
    var login by remember { mutableStateOf("") }
    var password by remember { mutableStateOf("") }
    var lastState by remember { mutableLongStateOf(0L) }
    val scan=androidx.activity.compose.rememberLauncherForActivityResult(com.journeyapps.barcodescanner.ScanContract()){ result->
        result.contents?.let { text->
            runCatching { parsePair(text) }.onSuccess { pair->
                cert=pair.cert
                base="https://"+pair.host+"/mobile/v1/"
                host=pair.host
                code=pair.code
                refresh=""
                access="";lastState=0L;state=null;video=false
                login=pair.login
                password=""
                status=if(login.isEmpty()) "공용 제어 연결 중" else "ID 확인 후 암호를 입력하세요."
                active=login.isEmpty()
            }.onFailure { status="등록 QR과 노트북·휴대전화 시간을 확인하세요" }
        }
    }
    val scope=rememberCoroutineScope()
    var age by remember { mutableLongStateOf(0L) }
    LaunchedEffect(lastState) {
        while(isActive) {
            age=android.os.SystemClock.elapsedRealtime()-lastState
            delay(500)
        }
    }
    LaunchedEffect(active,http) {
        if(!active) return@LaunchedEffect
        var expiry=0L
        while(isActive) {
            try {
                status="연결 중"
                if(android.os.SystemClock.elapsedRealtime()>=expiry) {
                    val grant=if(refresh.isEmpty()) api(http,base,"enroll",code,login,password) else api(http,base,"refresh",refresh)
                    if(access.isEmpty() && grant.optString("user")=="guest") video=true
                    code="";password="";login=""
                    access=grant.getString("access_token")
                    refresh=grant.getString("refresh_token")
                    runCatching { vault.save(base,refresh,cert) }.onFailure { vault.clear() }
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
                    launch {
                        try {
                            val token=access
                            val rows=api(http,base,"events",token).getJSONArray("items")
                            if(token==access) history=(history+(0 until rows.length()).map { alarm(rows.getJSONObject(it)) }).distinct().take(100)
                        } catch(e:CancellationException){throw e} catch(_:Exception){}
                    }
                    while(isActive && android.os.SystemClock.elapsedRealtime()<expiry) {
                        val msg=withTimeoutOrNull(22000){ messages.receiveCatching().getOrNull() } ?: break
                        val obj=JSONObject(msg)
                        when(obj.optString("type")){
                            "state" -> { state=obj; lastState=android.os.SystemClock.elapsedRealtime(); age=0L; status="WSS 연결됨" }
                            "incident" -> {
                                val event=obj.getJSONObject("data")
                                history=(listOf(alarm(event))+history).distinct().take(100)
                                runCatching { notifyLeak(context,event) }
                            }
                        }
                    }
                } finally { socket.cancel(); messages.cancel() }
            } catch(e:CancellationException){ throw e }
            catch(e:Denied){ vault.clear(); active=false; password=""; refresh=""; access=""
                if(login.isEmpty()){code="";status="등록 만료 또는 공용 접속 종료 · 새 QR을 스캔하세요."}
                else status="암호 또는 QR을 확인하세요. 5회 실패 또는 10분 경과 시 QR을 재발급하세요.";  state=null; history=emptyList(); break }
            catch(e:Exception){
                if(login.isNotEmpty()){
                    active=false;password="";status="등록 연결 실패 · 네트워크와 QR을 확인하세요.";break
                }
            }
            if(age>=3000) status="실시간 상태 연결 재시도 중"
            delay(2000)
        }
    }
    LaunchedEffect(access,http){
        if(access.isEmpty())return@LaunchedEffect
        while(isActive){
            val before=lastState
            if(before==0L || android.os.SystemClock.elapsedRealtime()-before>=3000){
                try {
                    val snapshot=api(http,base,"state",access)
                    if(before==lastState){
                        state=snapshot
                        lastState=android.os.SystemClock.elapsedRealtime()
                        age=0L
                        status="HTTPS 상태 수신 · 실시간 연결 확인 중"
                    }
                } catch(e:CancellationException){throw e}
                catch(e:Denied){
                    vault.clear();active=false;state=null;access="";refresh="";video=false;history=emptyList()
                    status="접속 종료 · 새 QR을 스캔하세요."
                    break
                } catch(_:Exception){status="상태 수신 실패 · 노트북 송출과 Wi-Fi를 확인하세요."}
            }
            delay(1500)
        }
    }
    val online=state?.optBoolean("online")==true && age<10000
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
        Text("챔버 누수 감시   v0.0.13",style=MaterialTheme.typography.headlineSmall)
        Text(status)
        if(!notifications) OutlinedButton(onClick={permission.launch(android.Manifest.permission.POST_NOTIFICATIONS)}){Text("WSS 누수 알림 허용")}
        Text("알림은 앱의 WSS 연결 유지 중에만 동작합니다.")
        if(!active){
            Button(onClick={
                scan.launch(com.journeyapps.barcodescanner.ScanOptions().setDesiredBarcodeFormats("QR_CODE")
                    .setOrientationLocked(false).setBeepEnabled(false).setPrompt("노트북의 기기 등록 QR을 스캔하세요"))
            }){Text("노트북 TLS 등록 QR 스캔")}
            Text("신뢰하는 노트북의 QR만 스캔하세요. 공용 QR은 암호 없이 조회와 전원 제어가 가능합니다.")
            if(login.isNotEmpty()){
                Text("등록 ID   $login")
                OutlinedTextField(password,{ password=it.take(128) },label={Text("Windows에 등록한 앱 암호")},
                    singleLine=true,visualTransformation=PasswordVisualTransformation(),
                    keyboardOptions=androidx.compose.foundation.text.KeyboardOptions(keyboardType=androidx.compose.ui.text.input.KeyboardType.Password))
                Button(enabled=password.isNotBlank(),onClick={active=true}){Text("인증 및 연결")}
                TextButton(onClick={login="";password="";code="";cert="";host="";status="등록 대기"}){Text("등록 취소")}
            } else {
            Text("별도 TLS 시험 서버 등록",style=MaterialTheme.typography.titleMedium)
            OutlinedTextField(host,{host=it.trim()},label={Text("서버 주소:11443")},singleLine=true)
            OutlinedTextField(code,{code=it.trim()},label={Text("일회용 등록 코드")},singleLine=true,
                visualTransformation=PasswordVisualTransformation())
            Button(enabled=code.length>=20,onClick={
                if(host.matches(Regex("[A-Za-z0-9.-]+(:[0-9]{1,5})?"))){
                    cert=""
                    base="https://$host/mobile/v1/"
                    active=true
                } else status="서버 주소 확인 필요"
            }){Text("등록 및 연결")}
            Text("시험용 · 등록 후 자동 재접속합니다. 로그아웃하면 새 코드가 필요합니다.")
            }
        } else {
            val d=state?.optJSONObject("data")
            Text(if(online) "CHAMBER 01  /  "+d?.optString("mode") else "OFFLINE · 상태 미확인")
            if(online && d!=null) OutlinedButton(onClick={video=!video}){Text(if(video)"영상 닫기" else "시험 영상 보기")}
            if(online && d!=null) {
                for(id in listOf("S1","S2")){
                    val value=d.getJSONObject("sensors").getJSONObject(id).getString("state")
                    Text("$id     $value",color=if(value=="WET")Color.Red else MaterialTheme.colorScheme.onSurface,
                        style=MaterialTheme.typography.headlineMedium)
                }
                val p=d.getJSONObject("power")
                val watts=if(age<10000 && p.optString("meter_quality")=="VALID") p.optString("watts") else "--"
                Text("출력 "+(if(age<10000) p.optString("output") else "UNKNOWN")+"    $watts W    "+(if(age<10000) p.optString("meter_quality") else "STALE"))
                if(!p.isNull("meter_observed_at")) Text("마지막 유효 조회 "+p.optString("meter_observed_at"))
                if(d.optString("mode")=="simulator") Text("센서 모의 시험 · 펌프 운전 판단 금지")

                if(video) frame?.let { Image(it.asImageBitmap(),"시험 영상",Modifier.fillMaxWidth()) } ?: Text("영상 대기 · 카메라 "+d.optJSONObject("camera")?.optString("state"))

            }
            Bench(http,base,access,if(online) d else null,video && frame!=null,age<5000)
            Button(onClick={
                vault.clear()
                val old=access
                val url=base
                active=false; password="";login="";state=null; access=""; refresh=""; code=""; history=emptyList(); video=false
                status="연결 종료"
                if(old.isNotEmpty()) scope.launch { runCatching { api(http,url,"logout",old) } }
            }){Text("연결 종료 및 로그아웃")}
            Text("최근 알람",style=MaterialTheme.typography.titleLarge)
            history.forEach { Text(it) }
        }
    }
}
