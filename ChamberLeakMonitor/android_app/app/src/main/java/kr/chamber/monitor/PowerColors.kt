package kr.chamber.monitor

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp

internal data class PowerColors(val fill:Color,val ink:Color,val muted:Color)

internal fun powerColors(output:String)=when(output){
    "ON" -> PowerColors(Color(0xFFBCEACB),Color(0xFF14532D),Color(0xFFE1F3E7))
    "OFF" -> PowerColors(Color(0xFFFFC7C7),Color(0xFF821D2A),Color(0xFFFBE6E6))
    else -> PowerColors(Color(0xFFE5E7EB),Color(0xFF374151),Color(0xFFE5E7EB))
}

@Composable internal fun powerButtonColors(output:String):ButtonColors{
    val p=powerColors(output)
    return ButtonDefaults.buttonColors(containerColor=p.fill,contentColor=p.ink,
        disabledContainerColor=p.muted,disabledContentColor=Color(0xFF667085))
}

@Composable internal fun PowerStatus(output:String,details:String){
    val p=powerColors(output)
    Row(verticalAlignment=Alignment.CenterVertically,horizontalArrangement=Arrangement.spacedBy(12.dp)){
        Surface(color=p.fill,contentColor=p.ink,shape=RoundedCornerShape(10.dp)){
            Text(if(output=="ON" || output=="OFF") "출력 $output" else "출력 미확인",
                modifier=Modifier.padding(horizontal=14.dp,vertical=7.dp),fontWeight=FontWeight.Bold)
        }
        Text(details)
    }
}
