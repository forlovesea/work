package kr.chamber.monitor

import android.os.Bundle
import android.os.SystemClock
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.delay

class MainActivity : ComponentActivity() {
    override fun onResume() {
        super.onResume()
        if(!packageName.endsWith(".mock") && !SessionVault(this).registration()?.getOrNull(3).isNullOrBlank()){
            runCatching { startForegroundService(android.content.Intent(this,LeakWatch::class.java)) }
        }
    }
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        setContent { OceanTheme { if (packageName.endsWith(".mock")) Dashboard() else LiveDashboard() } }
    }
}

@Composable fun Dashboard() {
    var s1 by rememberSaveable { mutableStateOf("UNKNOWN") }
    var s2 by rememberSaveable { mutableStateOf("UNKNOWN") }
    var ack by rememberSaveable { mutableStateOf(false) }
    var output by rememberSaveable { mutableStateOf("OFF") }
    var meter by rememberSaveable { mutableStateOf("UNKNOWN") }
    var last by rememberSaveable { mutableStateOf("--") }
    var observed by rememberSaveable { mutableLongStateOf(0L) }
    var requested by rememberSaveable { mutableStateOf("") }
    var reason by rememberSaveable { mutableStateOf("") }
    var history by rememberSaveable { mutableStateOf("") }
    val dry = canStart(s1,s2)
    LaunchedEffect(observed) {
        if (observed>0) {
            delay((10000L-SystemClock.elapsedRealtime()+observed).coerceAtLeast(0))
            if (meter=="VALID") meter="STALE"
        }
    }
    Column(Modifier.fillMaxSize().safeDrawingPadding().verticalScroll(rememberScrollState()).padding(20.dp),
        verticalArrangement=Arrangement.spacedBy(12.dp)) {
        Text("CHAMBER 01   /   SIMULATION",style=MaterialTheme.typography.titleMedium)
        PowerStatus(output,wattsText(meter,last))
        Text("$meter   ·   마지막 유효값 $last W")
        if (s1=="WET" || s2=="WET") {
            Text(if(ack) "누수 지속 · 확인됨" else "긴급 누수 경보",color=Color.Red)
            Button(onClick={ack=true}) { Text("경보 확인") }
        }
        for(i in 1..2) {
            Text("S$i   "+if(i==1) s1 else s2)
            Row {
                for(v in listOf("DRY","WET","UNKNOWN")) TextButton(onClick={
                    if(i==1) s1=v else s2=v
                    ack=false
                    history="S$i $v\n"+history.take(1000)
                }) { Text(v) }
            }
        }
        Text("계측 전원")
        for(v in listOf("45.2","0.0","UNAVAILABLE","UNSUPPORTED")) {
            OutlinedButton(onClick={
                if(v.toDoubleOrNull()!=null) {
                    last=v
                    observed=SystemClock.elapsedRealtime()
                    meter="VALID"
                } else meter=v
            }) { Text(v) }
        }
        Row {
            for(v in listOf("ON","OFF")) Button(colors=powerButtonColors(v),enabled=v=="OFF" || dry,onClick={requested=v}) { Text(v) }
        }
        Text("모의 이력\n$history")
    }
    var reviewing by remember(requested){mutableStateOf(false)}
    if(requested!="") AlertDialog(onDismissRequest={requested=""},title={Text("모의 전원 $requested")},
        text={if(reviewing) Text("모의 전원을 끄시겠습니까?") else OutlinedTextField(value=reason,onValueChange={reason=it},label={Text("제어 사유")})},
        confirmButton={Button(colors=powerButtonColors(requested),enabled=reason.isNotBlank() && (requested=="OFF" || dry),onClick={
            if(needsOffCheck(requested,reviewing)){reviewing=true;return@Button}
            output=requested
            history="모의 $output · $reason\n"+history.take(1000)
            requested=""
            reason=""
        }) {Text(if(reviewing)"전원 끄기" else "확인")}},
        dismissButton={TextButton(onClick={requested=""}) {Text("취소")}})
}
