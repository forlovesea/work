package kr.chamber.monitor

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.provider.Settings
import android.view.WindowManager
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import kotlinx.coroutines.delay
import java.time.Instant

internal fun wakeAlarm(kind:String,stamp:String,now:Long):Boolean {
    if(kind=="REMINDER")return true
    if(kind!="LEAK_DETECTED" && kind!="PUSH_TEST")return false
    val ts=runCatching { Instant.parse(stamp).toEpochMilli() }.getOrNull() ?: return false
    return now-ts in -30000L..120000L
}

internal fun Notification.Builder.lockAlarm(context:Context,kind:String,stamp:String="",sensor:String=""):Notification.Builder {
    val manager=context.getSystemService(NotificationManager::class.java)
    if(!wakeAlarm(kind,stamp,System.currentTimeMillis()))return this
    val test=kind=="PUSH_TEST"
    val text=if(test)"푸시 수신 시험" else "누수 경보 · 확인 필요"
    setCategory(Notification.CATEGORY_ALARM)
    setPublicVersion(Notification.Builder(context,if(kind=="REMINDER")"critical_v21" else "leak_test_v1")
        .setSmallIcon(android.R.drawable.ic_dialog_alert).setContentTitle("Chamber").setContentText(text).build())
    if(manager.canUseFullScreenIntent()){
        val intent=Intent(context,LockAlarmActivity::class.java)
            .setData(Uri.parse("chamber://alarm/$kind/$sensor"))
            .putExtra("kind",kind)
        val pending=PendingIntent.getActivity(context,24,intent,PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
        setFullScreenIntent(pending,true)
    }
    return this
}

class LockAlarmActivity:ComponentActivity(){
    private var event by mutableStateOf(Intent())
    override fun onNewIntent(intent:Intent){
        super.onNewIntent(intent)
        event=intent
    }
    override fun onCreate(savedInstanceState:Bundle?){
        super.onCreate(savedInstanceState)
        setShowWhenLocked(true)
        setTurnScreenOn(true)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON or WindowManager.LayoutParams.FLAG_SECURE)
        event=intent
        setContent {
            val current=event
            val test=current.getStringExtra("kind")=="PUSH_TEST"
            LaunchedEffect(current){delay(20000);finishAndRemoveTask()}
            OceanTheme {
                Surface(color=Color(0xFF092F40),modifier=Modifier.fillMaxSize()){
                    Column(Modifier.safeDrawingPadding().padding(28.dp).verticalScroll(rememberScrollState()),
                        verticalArrangement=Arrangement.spacedBy(24.dp,Alignment.CenterVertically),
                        horizontalAlignment=Alignment.CenterHorizontally){
                        Text("CHAMBER  /  누수 감시",color=Color(0xFFBCE9ED),style=MaterialTheme.typography.titleMedium)
                        Surface(color=if(test)Color(0xFFBCE9ED) else Color(0xFFFFC7C7),shape=MaterialTheme.shapes.large){
                            Text(if(test)"푸시 수신 시험" else "모의 누수 경보",Modifier.padding(22.dp),
                                color=Color(0xFF122D37),style=MaterialTheme.typography.headlineMedium,fontWeight=FontWeight.Bold)
                        }
                        Text(if(test)"실제 누수가 아닙니다." else "잠금 해제 후 앱에서 최신 상태를 확인하세요.",
                            color=Color.White,textAlign=TextAlign.Center,style=MaterialTheme.typography.titleLarge)
                        Button(onClick={finishAndRemoveTask()},colors=ButtonDefaults.buttonColors(containerColor=Color(0xFFBCE9ED),contentColor=Color(0xFF123F50))){
                            Text("경보 화면 닫기",Modifier.padding(8.dp))
                        }
                    }
                }
            }
        }
    }
}

private fun channelSettings(context:Context,id:String){
    val intent=Intent(Settings.ACTION_CHANNEL_NOTIFICATION_SETTINGS)
        .putExtra(Settings.EXTRA_APP_PACKAGE,context.packageName).putExtra(Settings.EXTRA_CHANNEL_ID,id)
    runCatching { context.startActivity(intent) }.onFailure {
        context.startActivity(Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS,Uri.parse("package:"+context.packageName)))
    }
}

@Composable internal fun LockAlarmSettings(){
    val context=LocalContext.current
    val manager=context.getSystemService(NotificationManager::class.java)
    val lifecycle=LocalLifecycleOwner.current.lifecycle
    var refresh by remember { mutableIntStateOf(0) }
    DisposableEffect(lifecycle){
        manager.createNotificationChannel(NotificationChannel("leak_test_v1","누수 경보",NotificationManager.IMPORTANCE_HIGH))
        manager.createNotificationChannel(NotificationChannel("critical_v21","누수 반복 및 감시 장애",NotificationManager.IMPORTANCE_HIGH).apply {enableVibration(true)})
        val observer=LifecycleEventObserver { _,evt->if(evt==Lifecycle.Event.ON_RESUME)refresh++ }
        lifecycle.addObserver(observer)
        onDispose{lifecycle.removeObserver(observer)}
    }
    val allowed=remember(refresh){manager.canUseFullScreenIntent()}
    val sound=remember(refresh){listOf("leak_test_v1","critical_v21").all {
        manager.getNotificationChannel(it)?.let { c->c.importance>=NotificationManager.IMPORTANCE_HIGH && c.sound!=null }==true
    }}
    var expanded by remember { mutableStateOf(false) }
    var manual by remember { mutableStateOf(false) }
    Column(verticalArrangement=Arrangement.spacedBy(6.dp)){
        Text(if(allowed)"잠금화면 전체 경보 허용됨" else "화면 깨우기 · 전체 화면 알림 허용 필요",
            color=if(allowed)MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.error)
        if(!sound)Text("누수 알림의 소리와 팝업을 확인하세요.",color=MaterialTheme.colorScheme.error)
        Row(horizontalArrangement=Arrangement.spacedBy(8.dp)){
            OutlinedButton(onClick={
                val uri=Uri.parse("package:"+context.packageName)
                runCatching {context.startActivity(Intent(Settings.ACTION_MANAGE_APP_USE_FULL_SCREEN_INTENT,uri))}
                    .onFailure {manual=true}
            }){Text("전체 화면 알림 설정")}
            TextButton(onClick={expanded=!expanded}){Text(if(expanded)"접기" else "경보음 설정")}
        }
        if(manual)Text("설정에서 ‘전체 화면 알림’을 검색해 Chamber를 허용하세요.")
        if(expanded){
            Text("잠금 중에는 경보 종류만 표시합니다. 방해 금지 및 잠금화면 설정에 따라 표시가 제한될 수 있습니다.")
            TextButton(onClick={channelSettings(context,"leak_test_v1")}){Text("누수 발생 및 푸시 시험")}
            TextButton(onClick={channelSettings(context,"critical_v21")}){Text("누수 반복 및 감시 장애")}
        }
    }
}


class AlarmPreferencesActivity:ComponentActivity(){
    override fun onCreate(savedInstanceState:Bundle?){
        super.onCreate(savedInstanceState)
        setContent { OceanTheme {
            Column(Modifier.safeDrawingPadding().padding(20.dp).verticalScroll(rememberScrollState()),
                verticalArrangement=Arrangement.spacedBy(16.dp)){
                Text("Chamber 경보 설정",style=MaterialTheme.typography.headlineMedium)
                LockAlarmSettings()
                Text("누수 발생, 미복구 반복 및 푸시 시험 때 잠금화면에 경보를 표시합니다. 전원 제어와 영상은 잠금 해제 후 확인하세요.")
                Button(onClick={finish()}){Text("닫기")}
            }
        } }
    }
}
