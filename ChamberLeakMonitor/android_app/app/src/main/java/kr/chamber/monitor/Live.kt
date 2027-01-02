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
internal class HttpFailure(val status:Int):java.io.IOException()
internal fun explain(t:Throwable):String=when(t){
    is HttpFailure -> when(t.status){
        429 -> "HTTP 429 · 공용 등록 한도 초과, Windows에서 공용 모드를 껐다 켜세요."
        else -> "HTTP "+t.status
    }
    is javax.net.ssl.SSLException -> "TLS 인증 실패 · Windows의 현재 QR과 양쪽 시각 확인"
    is java.net.SocketTimeoutException -> "응답 시간 초과 · 같은 Wi-Fi와 Windows 방화벽 확인"
    is java.net.ConnectException -> "접속 실패 · Windows 송출과 TCP 11443 확인"
    is java.net.NoRouteToHostException -> "네트워크 경로 없음 · Wi-Fi와 노트북 IPv4 확인"
    is SecurityException -> "네트워크 권한 확인"
    else -> t.javaClass.simpleName
}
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
        if(!it.isSuccessful) throw HttpFailure(it.code)
        JSONObject(it.body!!.string())
    }
}
private fun alarm(d:JSONObject) = d.optString("sensor_id")+"  "+leakLabel(d.optString("type"))+"  "+d.optString("ts")

@Composable fun LiveDashboard() {
    val context=androidx.compose.ui.platform.LocalContext.current
    var notifications by remember { mutableStateOf(context.getSystemService(android.app.NotificationManager::class.java).areNotificationsEnabled()) }
    val permission=androidx.activity.compose.rememberLauncherForActivityResult(androidx.activity.result.contract.ActivityResultContracts.RequestPermission()){notifications=it}
    val vault=remember { SessionVault(context.applicationContext) }
    val watch=remember { android.content.Intent(context,LeakWatch::class.java) }
    var since by remember { mutableLongStateOf(vault.registration()?.getOrNull(4)?.toLongOrNull() ?: 0L) }
    var watchError by remember { mutableStateOf("") }
    fun startWatch(){
        runCatching { context.startForegroundService(watch) }
            .onSuccess { watchError="" }.onFailure { watchError="잠금 중 감시 시작 실패 · 앱을 다시 열어 주세요." }
    }
    val saved=remember { vault.read()?.takeIf { runCatching { privateClient(it.third) }.isSuccess } }
    var cert by remember { mutableStateOf(saved?.third ?: "") }
    val http=remember(cert){runCatching { privateClient(cert) }.getOrNull()}
    if(http==null){
        Column(Modifier.safeDrawingPadding().padding(20.dp)){
            Text("노트북 TLS 인증서 만료 또는 오류")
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
    val clipboard=androidx.compose.ui.platform.LocalClipboardManager.current
    fun importRegistration(text:String){
            runCatching { parsePair(text) }.onSuccess { pair->
                cert=pair.cert
                base="https://"+pair.host+"/mobile/v1/"
                host=pair.host
                code=pair.code
                refresh=""
                access="";lastState=0L;state=null;video=false
                login=pair.login
                password=""
                status=if(cert.isEmpty()) "서버 주소를 확인한 뒤 등록하세요." else if(login.isEmpty()) "공용 제어 연결 중" else "ID 확인 후 암호를 입력하세요."
                active=cert.isNotEmpty() && login.isEmpty()
            }.onFailure { status="등록 QR과 노트북·휴대전화 시간을 확인하세요" }
    }
    val scan=androidx.activity.compose.rememberLauncherForActivityResult(com.journeyapps.barcodescanner.ScanContract()){ result->
        result.contents?.let { importRegistration(it.trim()) }
    }
    val scope=rememberCoroutineScope()
    var connectionIssue by remember { mutableStateOf("") }
    var retry by remember { mutableIntStateOf(0) }
    var age by remember { mutableLongStateOf(0L) }
    LaunchedEffect(lastState) {
        while(isActive) {
            age=android.os.SystemClock.elapsedRealtime()-lastState
            delay(500)
        }
    }
    LaunchedEffect(active,http,retry) {
        if(!active) return@LaunchedEffect
        connectionIssue=""
        var failures=0
        var expiry=0L
        while(isActive) {
            try {
                if(access.isEmpty())status=if(refresh.isEmpty()) "HTTPS 등록 중 · $host" else "세션 갱신 중 · $host"
                if(android.os.SystemClock.elapsedRealtime()>=expiry) {
                    val grant=if(refresh.isEmpty()) api(http,base,"enroll",code,login,password) else api(http,base,"refresh",refresh)
                    status="인증 성공 · 실시간 상태 대기"
                    if(access.isEmpty() && (cert.isEmpty() || grant.optString("user")=="guest")) video=true
                    code="";password="";login=""
                    access=grant.getString("access_token")
                    refresh=grant.getString("refresh_token")
                    val monitor=grant.optString("monitor_token")
                    if(since==0L)since=grant.optLong("server_ms",System.currentTimeMillis())
                    val push=if(cert.isEmpty())grant.optJSONObject("fcm")?.put("binding",grant.getString("binding"))?.toString().orEmpty() else ""
                    runCatching { vault.save(base,refresh,cert,monitor,since,push) }.onSuccess {
                        PushLink.connect(context.applicationContext)
                        if(monitor.isNotEmpty())startWatch() else context.stopService(watch)
                    }.onFailure { watchError="등록 저장 실패 · 휴대전화 저장소 확인" }
                    expiry=android.os.SystemClock.elapsedRealtime()+maxOf(1L,grant.getLong("expires_in")-30)*1000
                }
                val messages=Channel<String>(128)
                val socket=http.newWebSocket(request(base+"ws/state",access).build(),object:WebSocketListener(){
                    override fun onMessage(ws:WebSocket,text:String) {
                        if(!messages.trySend(text).isSuccess) messages.close()
                    }
                    override fun onFailure(ws:WebSocket,t:Throwable,response:Response?) { messages.close(response?.let { HttpFailure(it.code) } ?: t) }
                    override fun onClosing(ws:WebSocket,code:Int,reason:String) { messages.close(HttpFailure(code)) }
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
                        val msg=withTimeoutOrNull(22000){ messages.receive() } ?: throw java.net.SocketTimeoutException()
                        val obj=JSONObject(msg)
                        when(obj.optString("type")){
                            "state" -> { state=obj; lastState=android.os.SystemClock.elapsedRealtime(); age=0L; status=if(obj.optBoolean("online")) "WSS 연결됨" else "휴대전화 연결됨 · Windows 송출 대기"; failures=0;connectionIssue="" }
                            "incident" -> {
                                val event=obj.getJSONObject("data")
                                history=(listOf(alarm(event))+history).distinct().take(100)
                                runCatching { notifyLeak(context,event) }
                            }
                        }
                    }
                } finally { socket.cancel(); messages.cancel() }
            } catch(e:CancellationException){ throw e }
            catch(e:Denied){ context.stopService(watch);vault.clear();since=0L; active=false; password=""; refresh=""; access=""
                if(login.isEmpty()){code="";status="등록 해제 또는 공용 만료 · 개인은 기존 코드로 등록하세요."}
                else status="암호 또는 QR을 확인하세요. 5회 실패 시 Windows에서 QR을 다시 표시하세요.";  state=null; history=emptyList(); break }
            catch(e:Exception){
                failures=(failures+1).coerceAtMost(6)
                val wait=minOf(30L,1L shl failures)
                connectionIssue=explain(e)+" · "+wait+"초 후 자동 재연결"
                if(access.isEmpty())status="연결 복구 중 · 등록 정보 유지"
                delay(wait*1000)
            }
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
                    if(refresh.isNotEmpty() && isActive) { access=""; retry++ }
                    status="접속 갱신 중"
                    break
                } catch(e:Exception){status="HTTPS 상태 조회 실패 · $host · "+explain(e)}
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
        OceanPanel(MaterialTheme.colorScheme.primaryContainer){
            Text("챔버 누수 감시   v0.0.25",style=MaterialTheme.typography.headlineSmall)
            Text(status)
        }
        if(active && connectionIssue.isNotEmpty()){
            Text(connectionIssue)
            OutlinedButton(onClick={retry++}){Text("실시간 연결 다시 시도")}
        }
        if(!notifications) OutlinedButton(onClick={permission.launch(android.Manifest.permission.POST_NOTIFICATIONS)}){Text("WSS 누수 알림 허용")}
        LockAlarmSettings()
        if(watchError.isNotEmpty())Text(watchError)
        if(active && cert.isEmpty()){
            val pushStatus by PushLink.status.collectAsState()
            Text(pushStatus)
            if(pushStatus.contains("오류") || pushStatus.contains("실패"))
                TextButton(onClick={PushLink.connect(context.applicationContext)}){Text("푸시 다시 등록")}
        }
        if(active){
            val nm=context.getSystemService(android.app.NotificationManager::class.java)
            val quiet=remember(age/10000,notifications){listOf("critical_v21","leak_test_v1").any { id->
                nm.getNotificationChannel(id)?.let { it.importance<android.app.NotificationManager.IMPORTANCE_HIGH || it.sound==null }==true
            }}
            if(!nm.areNotificationsEnabled() || quiet){
                Text("경보음 설정 확인 필요 · 알림 허용 및 소리를 확인하세요.",color=MaterialTheme.colorScheme.error)
                OutlinedButton(onClick={context.startActivity(android.content.Intent(android.provider.Settings.ACTION_APP_NOTIFICATION_SETTINGS)
                    .putExtra(android.provider.Settings.EXTRA_APP_PACKAGE,context.packageName))}){Text("알림 설정 열기")}
            }
            Text("개인 감시 · 누수 미복구 시 1분 간격 경보 · 30초 이상 센서 미확인 시 장애 알림")
        }
        if(active)Text((if(cert.isEmpty())"Ubuntu Relay  " else "현장 TLS  ")+host)
        if(!active){
            Button(onClick={
                scan.launch(com.journeyapps.barcodescanner.ScanOptions().setDesiredBarcodeFormats("QR_CODE")
                    .setOrientationLocked(false).setBeepEnabled(false).setPrompt("노트북의 기기 등록 QR을 스캔하세요"))
            }){Text("등록 QR 스캔")}
            OutlinedButton(onClick={
                val line=clipboard.getText()?.text?.lineSequence()?.map { it.trim() }?.firstOrNull { it.startsWith("CLMR1|") }
                if(line!=null) importRegistration(line) else status="메일의 CLMR1 등록 정보를 복사하세요."
            }){Text("이메일 등록 정보 붙여넣기")}
            Text("신뢰하는 노트북의 QR만 스캔하세요. 공용 QR은 암호 없이 조회와 전원 제어가 가능합니다.")
            if(login.isNotEmpty()){
                Text("등록 ID   $login")
                OutlinedTextField(password,{ password=it.take(128) },label={Text("Windows에 등록한 앱 암호")},
                    singleLine=true,visualTransformation=PasswordVisualTransformation(),
                    keyboardOptions=androidx.compose.foundation.text.KeyboardOptions(keyboardType=androidx.compose.ui.text.input.KeyboardType.Password))
                Button(enabled=password.isNotBlank(),onClick={active=true}){Text("인증 및 연결")}
                TextButton(onClick={login="";password="";code="";cert="";host="";status="등록 대기"}){Text("등록 취소")}
            } else {
            Text("Ubuntu Relay 등록",style=MaterialTheme.typography.titleMedium)
            OutlinedTextField(host,{host=it.trim()},label={Text("서버 도메인 또는 IP와 포트 (예: relay.example.org:11443)")},singleLine=true)
            OutlinedTextField(code,{code=it.trim()},label={Text("개인 영구 코드 또는 공용 일회용 코드")},singleLine=true,
                visualTransformation=PasswordVisualTransformation())
            Button(enabled=code.length>=20,onClick={
                if(host.matches(Regex("[A-Za-z0-9.-]+(:[0-9]{1,5})?"))){
                    cert=""
                    base="https://$host/mobile/v1/"
                    active=true
                } else status="서버 주소 확인 필요"
            }){Text("등록 및 연결")}
            Text("개인 코드는 계속 사용할 수 있습니다. 공용 코드는 10분 내 한 번만 사용하세요.")
            }
        } else if(access.isEmpty()){
            if(refresh.isEmpty())OutlinedButton(onClick={active=false;password="";code="";login="";status="등록 취소됨"}){Text("취소 및 QR 다시 스캔")}
            else OutlinedButton(onClick={retry++}){Text("지금 다시 연결")}
        } else {
            val d=state?.optJSONObject("data")
            OceanPanel{
            Text(if(online) "CHAMBER 01  /  "+d?.optString("mode") else "오프라인 · 센서 상태 미확인")
            if(online && d!=null) OutlinedButton(onClick={video=!video}){Text(if(video)"영상 닫기" else "실시간 영상 보기")}
            if(online && d!=null) {
                for(id in listOf("S1","S2")){
                    val value=d.getJSONObject("sensors").getJSONObject(id).getString("state")
                    Text("$id     "+sensorLabel(value),color=androidx.compose.ui.graphics.Color(when(value){
                        "DRY" -> 0xFF167548
                        "WET" -> 0xFFB3261E
                        else -> 0xFFAB5100
                    }),
                        style=MaterialTheme.typography.headlineMedium)
                }
                val p=d.getJSONObject("power")
                val watts=if(age<10000 && p.optString("meter_quality")=="VALID") p.optString("watts") else "--"
                PowerStatus(if(age<10000) p.optString("output") else "UNKNOWN","$watts W    "+(if(age<10000) p.optString("meter_quality") else "STALE"))
                if(!p.isNull("meter_observed_at")) Text("마지막 유효 조회 "+p.optString("meter_observed_at"))
                if(d.optString("mode")=="simulator") Text("센서 모의 · 펌프 운전 판단 금지")

                if(video) frame?.let { Image(it.asImageBitmap(),"실시간 영상",Modifier.fillMaxWidth()) } ?: Text("영상 대기 · 카메라 "+d.optJSONObject("camera")?.optString("state"))

            }
            }
            OceanPanel{Bench(http,base,access,if(online) d else null,video && frame!=null,age<5000)}
            Button(onClick={
                context.stopService(watch)
                vault.clear()
                since=0L
                val old=access
                val url=base
                active=false; password="";login="";state=null; access=""; refresh=""; code=""; history=emptyList(); video=false
                status="연결 종료"
                if(old.isNotEmpty()) scope.launch { runCatching { api(http,url,"logout",old) } }
            }){Text("연결 종료 및 로그아웃")}
            OceanPanel{
                Text("최근 알람",style=MaterialTheme.typography.titleLarge)
                if(history.isEmpty())Text("최근 알람 없음")
                history.forEach { Text(it) }
            }
        }
    }
}
