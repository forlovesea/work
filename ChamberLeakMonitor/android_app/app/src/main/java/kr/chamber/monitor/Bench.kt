package kr.chamber.monitor

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.content.Context
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.*
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONObject
import java.util.UUID

fun notifyLeak(context: Context,event:JSONObject){
    if(event.optBoolean("ack") || event.optString("type")!="LEAK_DETECTED") return
    val nm=context.getSystemService(NotificationManager::class.java)
    if(!nm.areNotificationsEnabled()) return
    val channel="leak_test_v1"
    nm.createNotificationChannel(NotificationChannel(channel,"누수 시험 경보",NotificationManager.IMPORTANCE_HIGH))
    val n=Notification.Builder(context,channel).setSmallIcon(android.R.drawable.ic_dialog_alert)
        .setContentTitle("모의 누수 경보 · "+event.optString("sensor_id"))
        .setContentText(event.optString("ts")).setAutoCancel(true).setOnlyAlertOnce(true)
        .setVisibility(Notification.VISIBILITY_PRIVATE).build()
    nm.notify(event.optString("event_id"),31,n)
}

@Composable fun Bench(http:okhttp3.OkHttpClient,base:String,key:String,data:JSONObject?,videoReady:Boolean,fresh:Boolean){
    val session=data?.optString("session_id").orEmpty()
    var error by remember(key,session){mutableStateOf("제어 권한 조회 중") }
    var info by remember(key,session){ mutableStateOf<JSONObject?>(null) }
    var reason by remember(session){mutableStateOf("")}
    var target by remember(session){mutableStateOf("")}
    var feedback by remember(session){mutableStateOf("")}
    var sending by remember(session){mutableStateOf(false)}
    val scope=rememberCoroutineScope()
    LaunchedEffect(key,session){
        if(session.isEmpty() || key.isEmpty()) return@LaunchedEffect
        while(isActive){
            error="제어 서버 응답 지연 · 자동 재시도 중"
            info=try{
                withTimeoutOrNull(4000){withContext(Dispatchers.IO){
                    http.newCall(request(base+"bench",key).build()).execute().use {
                        if(it.isSuccessful) JSONObject(it.body!!.string()) else {
                            error=when(it.code){
                                401,403 -> "인증 확인 필요 · 로그아웃 후 새 QR로 등록하세요."
                                404 -> "제어 API 없음 · Windows v0.0.6 이상에서 TLS로 연결하세요."
                                else -> "제어 조회 오류 HTTP "+it.code
                            }
                            null
                        }
                    }
                }}
            }catch(e:CancellationException){throw e}catch(e:Exception){null}
            delay(1000)
        }
    }
    val snapshot=info
    val user=snapshot?.optString("user").orEmpty()
    HorizontalDivider()
    Text("P110M 전원 제어 · 시험 부하",style=MaterialTheme.typography.titleLarge)
    Text("등록 권한   "+user.ifEmpty { "미확인" })
    val last=snapshot?.optJSONObject("last")
    val state=last?.optString("state")
    if(last!=null) Text("최근 시험 요청  "+last.optString("desired")+" · "+state)
    val gates=snapshot?.optJSONObject("blocks")
    val common=gates?.optString("common").orEmpty()
    val onLock=gates?.optString("on").orEmpty()
    val sameSession=snapshot?.optString("session_id",session)==session
    val block=when{
        session.isEmpty() -> "현장 장치 오프라인 · Windows TLS 시작 및 WSS 상태를 확인하세요."
        snapshot==null || user.isEmpty() -> error
        !sameSession -> "현장 세션 갱신 중"
        user=="operator" && common.isNotBlank() -> "Windows 확인 · "+common
        else -> controlBlock(user,snapshot.optBoolean("can_off",snapshot.optBoolean("enabled")),videoReady,
            sending || state=="PENDING" || state=="SENT",null,fresh,
            data?.optJSONObject("power")?.optString("output").orEmpty())
    }
    val ready=block==null
    val dry=listOf("S1","S2").all { data?.optJSONObject("sensors")?.optJSONObject(it)?.optString("state")=="DRY" }
    val onReady=dry && onLock.isBlank() && (snapshot?.optBoolean("can_on",true)==true)
    Text(block ?: "버튼을 눌러 사유 입력 후 요청 · Windows에서 10초 안에 승인")
    if(user=="operator" && !videoReady) Text("시험 영상 보기를 눌러 실제 영상을 확인하세요.")
    if(user=="operator" && onLock.isNotBlank()) Text("ON 잠금 · "+onLock)
    if(user=="operator" && !dry && onLock.isBlank()) Text("ON 잠금 · S1과 S2 모두 DRY여야 합니다.")

    Row(horizontalArrangement=Arrangement.spacedBy(10.dp)){
        for(action in listOf("OFF","ON")){
            Button(enabled=ready && (action=="OFF" || onReady),onClick={reason="";target=action}){Text("시험 $action 요청")}
        }
    }
    if(feedback.isNotEmpty()) Text(feedback)
    if(target!="" && ready){
        AlertDialog(onDismissRequest={target=""},title={Text("실제 P110M $target 요청")},
            text={Column{
                Text("펌프가 분리된 시험 부하만 허용합니다. Windows에서 10초 안에 승인해야 합니다.")
                OutlinedTextField(reason,{reason=it.take(100)},singleLine=true,label={Text("전환 사유 (필수)")})
            }},
            dismissButton={TextButton(onClick={target=""}){Text("취소")}},
            confirmButton={TextButton(enabled=ready && reason.isNotBlank() && (target=="OFF" || onReady),onClick={
                val desired=target
                val body=JSONObject().put("desired",desired).put("session_id",session)
                    .put("confirmed",true).put("reason",reason.trim()).toString()
                target="";sending=true;feedback="전송 중"
                scope.launch {
                    try {
                        feedback=withContext(Dispatchers.IO){
                            val req=request(base+"bench",key).header("Idempotency-Key",UUID.randomUUID().toString())
                                .post(body.toRequestBody("application/json".toMediaType())).build()
                            http.newBuilder().retryOnConnectionFailure(false).build().newCall(req).execute().use {
                                if(it.code==202) "접수됨 · 최근 시험 요청 결과를 확인하세요" else "접수 실패 HTTP ${it.code}"
                            }
                        }
                    }catch(e:Exception){feedback="결과 미확인 · 현장에서 출력을 확인하세요"}
                    finally{sending=false}
                }
            }){Text("요청 확인")}})
    }
    HorizontalDivider()
    if(!ready && target.isNotEmpty()) LaunchedEffect(target){target=""}
    PowerHistory(snapshot)
}

@Composable private fun PowerHistory(snapshot:JSONObject?){
    val rows=snapshot?.optJSONArray("samples") ?: return
    val points=(0 until rows.length()).map { i->rows.getJSONArray(i).optDouble(2).takeIf{it.isFinite()} }
    val peak=maxOf(1.0,points.filterNotNull().maxOrNull()?:1.0)
    Text("전력 이력 · 최근 ${points.size}건 · 최대 눈금 ${"%.1f".format(peak)} W")
    Canvas(Modifier.fillMaxWidth().height(105.dp)){
        drawRect(Color(0xff102337))
        var prev:Offset?=null
        points.forEachIndexed { i,v->
            val p=v?.let { Offset(size.width*i/maxOf(1,points.size-1),size.height-5f-((size.height-10)*it/peak).toFloat()) }
            if(p!=null) {
                prev?.let { drawLine(Color(0xff67e6ca),it,p,3f) }
                drawCircle(Color(0xff67e6ca),2f,p)
            }
            prev=p
        }
    }
}
