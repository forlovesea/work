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

internal fun leakLabel(type:String)=when(type){
    "PUSH_TEST" -> "푸시 수신 시험 · 실제 누수 아님"
    "LEAK_DETECTED" -> "모의 누수 발생"
    "LEAK_CLEARED" -> "모의 누수 해제"
    else -> type
}

@Synchronized fun notifyLeak(context: Context,event:JSONObject){
    if(event.optBoolean("ack") || event.optString("type") !in setOf("LEAK_DETECTED","LEAK_CLEARED","PUSH_TEST")) return
    val nm=context.getSystemService(NotificationManager::class.java)
    if(!nm.areNotificationsEnabled()) return
    val id=event.optString("event_id")
    val prefs=context.getSharedPreferences("received",Context.MODE_PRIVATE)
    val seen=prefs.getString("ids","").orEmpty().split(',')
    if(id.isEmpty() || id in seen)return
    val channel="leak_test_v1"
    nm.createNotificationChannel(NotificationChannel(channel,"누수 경보",NotificationManager.IMPORTANCE_HIGH))
    val n=Notification.Builder(context,channel).setSmallIcon(android.R.drawable.ic_dialog_alert)
        .setContentIntent(android.app.PendingIntent.getActivity(context,0,android.content.Intent(context,MainActivity::class.java)
            .addFlags(android.content.Intent.FLAG_ACTIVITY_SINGLE_TOP),android.app.PendingIntent.FLAG_IMMUTABLE))
        .setContentTitle(leakLabel(event.optString("type"))+" · "+event.optString("sensor_id"))
        .setContentText(event.optString("ts")+" UTC").setAutoCancel(true).setOnlyAlertOnce(true)
        .setVisibility(Notification.VISIBILITY_PRIVATE)
        .lockAlarm(context,event.optString("type"),event.optString("ts"),event.optString("sensor_id")).build()
    nm.notify(id,31,n)
    prefs.edit().putString("ids",(seen.takeLast(255)+id).joinToString(",")).apply()
}

@Composable fun Bench(http:okhttp3.OkHttpClient,base:String,key:String,data:JSONObject?,videoReady:Boolean,fresh:Boolean){
    val session=data?.optString("session_id").orEmpty()
    var error by remember(key,session){mutableStateOf("제어 권한 조회 중") }
    var info by remember(key,session){ mutableStateOf<JSONObject?>(null) }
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
    Text("P110M 전원 제어",style=MaterialTheme.typography.titleLarge)
    Text("등록 권한   "+if(user=="guest") "공용 · 조회 및 제어" else user.ifEmpty { "미확인" })
    val controller=user=="operator" || user=="guest"
    val last=snapshot?.optJSONObject("last")
    val state=last?.optString("state")
    if(last!=null) Text("최근 전원 요청  "+last.optString("desired")+" · "+state)
    val gates=snapshot?.optJSONObject("blocks")
    val common=gates?.optString("common").orEmpty()
    val manual=snapshot?.optBoolean("manual")==true
    var desired by remember(session){mutableStateOf("")}
    var reason by remember(session){mutableStateOf("")}
    var author by remember(base){mutableStateOf("")}
    val sameSession=snapshot?.optString("session_id",session)==session
    val block=when{
        session.isEmpty() -> "현장 장치 오프라인 · Windows TLS 시작 및 WSS 상태를 확인하세요."
        snapshot==null || user.isEmpty() -> error
        !sameSession -> "현장 세션 갱신 중"
        controller && !manual -> "Windows v0.0.15 이상으로 업데이트하세요."
        controller && common.isNotBlank() -> "Windows 확인 · "+common
        else -> controlBlock(user,snapshot.optBoolean(if(data?.optJSONObject("power")?.optString("output")=="OFF") "can_on" else "can_off",snapshot.optBoolean("enabled")),videoReady || manual,
            sending || state=="PENDING" || state=="SENT",null,fresh,
            data?.optJSONObject("power")?.optString("output").orEmpty())
    }
    val outputNow=data?.optJSONObject("power")?.optString("output").orEmpty()
    val available=availablePower(outputNow,block!=null || sending)
    fun permitted(action:String)=available==action
    val ready=permitted(desired)
    Text(block ?: available?.let { "전원 $it 가능 · 누수 경보와 별개로 실제 전원이 전환됩니다" } ?: "전원 확인 중")
    if(controller && user=="guest"){
        OutlinedTextField(author,{author=it.take(32)},label={Text("공용 사용자 이름 (필수)")},singleLine=true)
    }
    Row(horizontalArrangement=Arrangement.spacedBy(10.dp)){
        for(action in listOf("OFF","ON")){
            Button(colors=powerButtonColors(action),enabled=permitted(action),onClick={desired=action;reason=""}){Text("전원 $action")}
        }
    }
    var reviewing by remember(desired){mutableStateOf(false)}
    if(desired.isNotEmpty())key(reviewing){
        AlertDialog(onDismissRequest={desired=""},title={Text(if(reviewing)"전원을 끄시겠습니까?" else "P110M 실제 전원 $desired")},
            text={if(reviewing) Column{
                Text("P110M에 연결된 장치의 전원이 즉시 차단됩니다.")
                Text("사유  "+reason.trim())
                if(!ready)Text(block ?: "전원 상태 변경 · 취소 후 다시 확인하세요.")
            } else Column{
                if(user=="guest") OutlinedTextField(author,{author=it.take(32)},label={Text("사용자 이름")},singleLine=true)
                OutlinedTextField(reason,{reason=it.take(100)},label={Text("제어 사유 (필수)")},singleLine=true)
                TextButton(onClick={reason="긴급 조치"}){Text("긴급 조치 · 사유는 추후 수정")}
                if(!ready)Text(block ?: "전원 상태 변경 · 취소 후 다시 확인하세요.")
            }},
            dismissButton={TextButton(onClick={desired=""}){Text("취소")}},
            confirmButton={Button(colors=powerButtonColors(desired),enabled=ready && !sending && reason.isNotBlank() && (user!="guest" || author.isNotBlank()),onClick={
                if(sending || !ready || desired.isEmpty())return@Button
                if(needsOffCheck(desired,reviewing)){reviewing=true;return@Button}
                val body=JSONObject().put("desired",desired).put("session_id",session)
                    .put("confirmed",true).put("reason",reason.trim()).put("author",author.trim()).put("manual",true).toString()
                desired="";reason=""
                sending=true;feedback="전송 중"
                scope.launch {
                    try {
                        feedback=withContext(Dispatchers.IO){
                            val req=request(base+"bench",key).header("Idempotency-Key",UUID.randomUUID().toString())
                                .post(body.toRequestBody("application/json".toMediaType())).build()
                            http.newBuilder().retryOnConnectionFailure(false).build().newCall(req).execute().use {
                                if(it.code==202) "접수됨 · 최근 전원 요청 결과를 확인하세요" else "접수 실패 HTTP ${it.code}"
                            }
                        }
                    }catch(e:Exception){feedback="결과 미확인 · 현장에서 전원을 확인하세요"}
                    finally{sending=false}
                }
            }){Text(if(reviewing)"전원 끄기" else if(desired=="OFF")"다음" else "ON 실행")}})
    }
    if(feedback.isNotEmpty()) Text(feedback)
    HorizontalDivider()
    if(controller && manual) ControlJournal(http,base,key,author,user)
    PowerHistory(snapshot)
}

@Composable private fun PowerHistory(snapshot:JSONObject?){
    val rows=snapshot?.optJSONArray("samples") ?: return
    val points=(0 until rows.length()).map { i->rows.getJSONArray(i).optDouble(2).takeIf{it.isFinite()} }
    val peak=maxOf(1.0,points.filterNotNull().maxOrNull()?:1.0)
    Text("전력 이력 · 최근 ${points.size}건 · 최대 눈금 ${"%.1f".format(peak)} W")
    Canvas(Modifier.fillMaxWidth().height(105.dp)){
        drawRect(Color(0xffD9EFF2))
        var prev:Offset?=null
        points.forEachIndexed { i,v->
            val p=v?.let { Offset(size.width*i/maxOf(1,points.size-1),size.height-5f-((size.height-10)*it/peak).toFloat()) }
            if(p!=null) {
                prev?.let { drawLine(Color(0xff16788A),it,p,3f) }
                drawCircle(Color(0xff16788A),2f,p)
            }
            prev=p
        }
    }
}
