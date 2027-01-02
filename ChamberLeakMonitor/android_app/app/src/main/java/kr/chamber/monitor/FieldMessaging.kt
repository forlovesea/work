package kr.chamber.monitor

import android.app.Application
import android.content.Context
import com.google.firebase.FirebaseApp
import com.google.firebase.FirebaseOptions
import com.google.firebase.messaging.FirebaseMessaging
import com.google.firebase.messaging.FirebaseMessagingService
import com.google.firebase.messaging.RemoteMessage
import kotlinx.coroutines.*
import kotlinx.coroutines.flow.MutableStateFlow
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONObject

class ChamberApp:Application(){
    override fun onCreate(){
        super.onCreate()
        if(!packageName.endsWith(".mock")) PushLink.connect(this)
    }
}

internal object PushLink {
    val status=MutableStateFlow("푸시 설정 대기")
    private val scope=CoroutineScope(SupervisorJob()+Dispatchers.IO)
    private var job:Job?=null
    @Synchronized fun connect(context:Context){
        val row=SessionVault(context).registration()
        val raw=row?.getOrNull(5).orEmpty()
        if(raw.isEmpty()){
            job?.cancel()
            status.value="푸시 미설정 · 개인 Relay 등록 및 서버 설정 필요"
            return
        }
        runCatching {
            val cfg=JSONObject(raw)
            val options=FirebaseOptions.Builder().setProjectId(cfg.getString("project"))
                .setGcmSenderId(cfg.getString("sender")).setApiKey(cfg.getString("key"))
                .setApplicationId(cfg.getString("app")).build()
            val app=FirebaseApp.getApps(context).firstOrNull { it.name==FirebaseApp.DEFAULT_APP_NAME }
                ?: FirebaseApp.initializeApp(context,options)
            check(app.options.applicationId==options.applicationId)
            status.value="푸시 등록 중"
            FirebaseMessaging.getInstance().isAutoInitEnabled=true
            FirebaseMessaging.getInstance().token.addOnCompleteListener { t->
                if(t.isSuccessful)register(context.applicationContext,t.result)
                else status.value="푸시 토큰 오류 · Google Play 서비스 확인"
            }
        }.onFailure { status.value="푸시 초기화 실패 · 설정 확인 후 앱 재시작" }
    }
    @Synchronized fun register(context:Context,token:String){
        val row=SessionVault(context).registration() ?: return
        if(row.getOrNull(5).isNullOrEmpty() || row[2].isNotEmpty())return
        if(FirebaseApp.getInstance().options.applicationId!=JSONObject(row[5]).optString("app"))return
        job?.cancel()
        job=scope.launch {
            var wait=2L
            while(isActive && SessionVault(context).registration()?.getOrNull(1)==row[1]){
                val result=runCatching {
                    val req=request(row[0]+"refresh?push=true",row[1]).header("X-Chamber-FCM",token)
                        .post(ByteArray(0).toRequestBody()).build()
                    http.newCall(req).execute().use { it.isSuccessful && JSONObject(it.body!!.string()).optBoolean("ok") }
                }.getOrDefault(false)
                ensureActive()
                if(result){status.value="푸시 등록 완료 · WSS 병행";return@launch}
                status.value="푸시 등록 재시도 중"
                delay(wait*1000)
                wait=minOf(60L,wait*2)
            }
        }
    }
}

class FieldMessaging:FirebaseMessagingService(){
    override fun onNewToken(token:String){PushLink.register(applicationContext,token)}
    override fun onMessageReceived(message:RemoteMessage){
        val row=SessionVault(this).registration() ?: return
        val cfg=row.getOrNull(5)?.takeIf{it.isNotBlank()}?.let{JSONObject(it)} ?: return
        val data=message.data
        if(message.from!=cfg.getString("sender") || data["binding"]!=cfg.getString("binding"))return
        if(data["sensor_id"] !in setOf("S1","S2") || data["event_id"].isNullOrBlank())return
        notifyLeak(this,JSONObject(data))
    }
}
