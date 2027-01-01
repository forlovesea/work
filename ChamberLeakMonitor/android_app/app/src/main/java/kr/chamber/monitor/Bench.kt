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

@Composable fun Bench(http:okhttp3.OkHttpClient,base:String,key:String,data:JSONObject,videoReady:Boolean){
    val session=data.getString("session_id")
    var info by remember(key,session){ mutableStateOf<JSONObject?>(null) }
    var reason by remember(session){mutableStateOf("")}
    var target by remember(session){mutableStateOf("")}
    var feedback by remember(session){mutableStateOf("")}
    var sending by remember(session){mutableStateOf(false)}
    val scope=rememberCoroutineScope()
    LaunchedEffect(key,session){
        while(isActive){
            info=try{
                withTimeoutOrNull(4000){withContext(Dispatchers.IO){
                    http.newCall(request(base+"bench",key).build()).execute().use {
                        if(it.isSuccessful) JSONObject(it.body!!.string()) else null
                    }
                }}
            }catch(e:CancellationException){throw e}catch(e:Exception){null}
            delay(2500)
        }
    }
    val snapshot=info ?: return
    val rows=snapshot.getJSONArray("samples")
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
    if(snapshot.optString("user")!="operator"){Text("조회 전용");return}
    val last=snapshot.optJSONObject("last")
    val state=last?.optString("state")
    if(last!=null) Text("최근 시험 요청  "+last.optString("desired")+" · "+state)
    val ready=videoReady && snapshot.optBoolean("enabled") && !sending && state!="PENDING" && state!="SENT"
    val dry=listOf("S1","S2").all { data.getJSONObject("sensors").getJSONObject(it).getString("state")=="DRY" }
    Text("시험 부하 전용 · 영상 확인과 Windows 현장 승인 필요")
    OutlinedTextField(reason,{reason=it.take(100)},singleLine=true,label={Text("전환 사유")})
    Row(horizontalArrangement=Arrangement.spacedBy(10.dp)){
        for(action in listOf("OFF","ON")){
            Button(enabled=ready && reason.isNotBlank() && (action=="OFF" || dry),onClick={target=action}){Text("시험 $action 요청")}
        }
    }
    Text(feedback)
    if(target!=""){
        AlertDialog(onDismissRequest={target=""},title={Text("실제 P110M $target 요청")},
            text={Text("펌프가 분리된 시험 부하만 허용합니다. Windows에서 10초 안에 승인해야 합니다.")},
            dismissButton={TextButton(onClick={target=""}){Text("취소")}},
            confirmButton={TextButton(enabled=ready && (target=="OFF" || dry),onClick={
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
}
