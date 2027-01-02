package kr.chamber.monitor

import android.app.*
import android.content.Intent
import kotlinx.coroutines.*
import kotlinx.coroutines.channels.Channel
import okhttp3.*
import org.json.JSONObject
import java.time.Instant

/** Independent alarm-only connection. Never refreshes or controls the plug. */
class LeakWatch:Service(){
    private val scope=CoroutineScope(SupervisorJob()+Dispatchers.IO)
    private var job:Job?=null
    @Volatile private var current=""
    private val manager by lazy { getSystemService(NotificationManager::class.java) }
    override fun onBind(intent:Intent?)=null
    private fun notice(text:String):Notification {
        val open=PendingIntent.getActivity(this,0,Intent(this,MainActivity::class.java)
            .addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP),PendingIntent.FLAG_IMMUTABLE)
        return Notification.Builder(this,"watch").setContentTitle("챔버 누수 감시")
            .setSmallIcon(android.R.drawable.ic_dialog_info).setContentText(text)
            .setContentIntent(open).setOngoing(true).setOnlyAlertOnce(true).build()
    }
    override fun onStartCommand(intent:Intent?,flags:Int,startId:Int):Int {
        manager.createNotificationChannel(NotificationChannel("watch","감시 연결",NotificationManager.IMPORTANCE_LOW))
        val row=SessionVault(this).registration()
        if(row==null || row.size<5 || row[3].isBlank()){
            stopSelf()
            return START_NOT_STICKY
        }
        if(current==row[3] && job?.isActive==true)return START_STICKY
        startForeground(72,notice("감시 연결 중"))
        current=row[3]
        job?.cancel()
        job=scope.launch {
            var previous=""
            fun show(text:String){
                if(previous!=text && current==row[3]){
                    previous=text
                    manager.notify(72,notice(text))
                }
            }
            var wait=2L
            while(isActive){
                try {
                    val client=privateClient(row[2])
                    fun auth(path:String)=Request.Builder().url(row[0]+path).header("Authorization","Monitor "+row[3]).build()
                    val inbox=Channel<String>(128)
                    val ws=client.newWebSocket(auth("ws/state"),object:WebSocketListener(){
                        override fun onMessage(ws:WebSocket,text:String){if(inbox.trySend(text).isFailure)inbox.close()}
                        override fun onFailure(ws:WebSocket,t:Throwable,response:Response?){inbox.close(t)}
                        override fun onClosing(ws:WebSocket,code:Int,reason:String){inbox.close()}
                    })
                    try {
                        var synced=false
                        while(isActive){
                            val msg=JSONObject(withTimeoutOrNull(25000){inbox.receive()} ?: error("timeout"))
                            if(msg.optString("type")=="state"){
                                show(if(msg.optBoolean("online"))"감시 연결됨" else "현장 오프라인 · 송출 확인 필요")
                            }
                            if(!synced){
                                client.newCall(auth("events")).execute().use { response->
                                    check(response.isSuccessful)
                                    val rows=JSONObject(response.body!!.string()).getJSONArray("items")
                                    for(i in rows.length()-1 downTo 0){
                                        ensureActive()
                                        val e=rows.getJSONObject(i)
                                        val ts=runCatching { Instant.parse(e.getString("ts")).toEpochMilli() }.getOrNull() ?: continue
                                        if(ts>=row[4].toLong())notifyLeak(this@LeakWatch,e)
                                    }
                                }
                                synced=true
                                wait=2L
                            }
                            if(msg.optString("type")=="incident")notifyLeak(this@LeakWatch,msg.getJSONObject("data"))
                        }
                    } finally {ws.cancel();inbox.cancel()}
                } catch(e:CancellationException){throw e}
                catch(_:Exception){
                    ensureActive()
                    val latest=SessionVault(this@LeakWatch).registration()
                    if(latest?.getOrNull(3)!=row[3]){
                        withContext(Dispatchers.Main){
                            if(current==row[3])onStartCommand(null,0,0)
                        }
                        return@launch
                    }
                    show("연결 끊김 · 자동 재시도 중")
                    delay(wait*1000)
                    wait=minOf(30L,wait*2)
                }
            }
        }
        return START_STICKY
    }
    override fun onDestroy(){scope.cancel();super.onDestroy()}
}
