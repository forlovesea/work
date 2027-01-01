package kr.chamber.monitor

import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import kotlinx.coroutines.*
import okhttp3.OkHttpClient
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONObject
import java.time.Instant
import java.time.ZoneId
import java.time.format.DateTimeFormatter

@Composable internal fun ControlJournal(http:OkHttpClient,base:String,key:String,author:String,user:String){
    var open by remember { mutableStateOf(false) }
    var page by remember { mutableIntStateOf(0) }
    var revision by remember { mutableIntStateOf(0) }
    var items by remember(key){mutableStateOf(listOf<JSONObject>())}
    var selected by remember(key){mutableStateOf<JSONObject?>(null)}
    var reason by remember {mutableStateOf("")}
    var note by remember {mutableStateOf("")}
    var saving by remember {mutableStateOf(false)}
    val scope=rememberCoroutineScope()
    OutlinedButton(onClick={open=!open;page=0}){Text(if(open)"제어 로그 닫기" else "제어 로그 · 사유 수정")}
    if(!open)return
    LaunchedEffect(page,revision,key){
        items=emptyList()
        try{
            val rows=withContext(Dispatchers.IO){
                http.newCall(request(base+"journal?offset="+page*10,key).build()).execute().use {
                    check(it.isSuccessful)
                    JSONObject(it.body!!.string()).getJSONArray("items")
                }
            }
            items=(0 until rows.length()).map { rows.getJSONObject(it) }
            note=if(items.isEmpty())"기록 없음" else "휴대전화 현지 시각 · 최신순"
        }catch(e:CancellationException){throw e}catch(e:Exception){note="로그 조회 실패"}
    }
    Row{
        TextButton(onClick={page--},enabled=page>0){Text("이전")}
        TextButton(onClick={page=0;revision++}){Text("새로고침")}
        TextButton(onClick={page++},enabled=items.size==10){Text("다음")}
    }
    Text(note)
    for(row in items){
        val time=Instant.parse(row.getString("ts")).atZone(ZoneId.systemDefault()).format(DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm:ss"))
        HorizontalDivider()
        Text(time+" · "+row.getString("event")+" · "+row.getString("desired")+" · "+row.getString("result"))
        Text(row.getString("actor")+" · "+row.getString("context"))
        Text("사유  "+row.getString("reason"))
        Text("명령 ID  "+row.getString("id"))
        if(row.optBoolean("editable")) TextButton(onClick={selected=row;reason=row.getString("reason")}){Text("사유 수정")}
    }
    selected?.let { row->
        AlertDialog(onDismissRequest={if(!saving)selected=null},title={Text("사유 수정 · 전원 전환 없음")},
            text={Column{
                OutlinedTextField(reason,{reason=it.take(100)},singleLine=true,label={Text("새 사유")})
                if(user=="guest" && author.isBlank())Text("취소 후 공용 사용자 이름을 입력하세요.")
            }},
            dismissButton={TextButton(enabled=!saving,onClick={selected=null}){Text("취소")}},
            confirmButton={Button(enabled=!saving && reason.isNotBlank() && (user!="guest" || author.isNotBlank()),onClick={
                val payload=JSONObject().put("id",row.getString("id")).put("revision",row.getInt("revision"))
                    .put("reason",reason.trim()).put("author",author.trim()).toString()
                saving=true
                scope.launch{
                    try{
                        withContext(Dispatchers.IO){
                            val req=request(base+"journal",key).post(payload.toRequestBody("application/json".toMediaType())).build()
                            http.newCall(req).execute().use{check(it.isSuccessful)}
                        }
                        page=0;revision++
                    }catch(e:CancellationException){throw e}catch(e:Exception){note="수정 실패 · 새로고침 후 확인하세요."}
                    finally{saving=false;selected=null}
                }
            }){Text("이력 추가")}})
    }
}
