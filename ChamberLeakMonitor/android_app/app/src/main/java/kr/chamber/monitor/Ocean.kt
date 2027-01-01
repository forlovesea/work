package kr.chamber.monitor

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp

private val sea=lightColorScheme(
    primary=Color(0xFF12687A),onPrimary=Color.White,
    primaryContainer=Color(0xFFBCE9ED),onPrimaryContainer=Color(0xFF104658),
    secondary=Color(0xFF236B67),secondaryContainer=Color(0xFFC9F1E8),
    onSecondaryContainer=Color(0xFF104E4A),tertiary=Color(0xFF456684),
    background=Color(0xFFEBF8FA),onBackground=Color(0xFF153F50),
    surface=Color(0xFFF9FEFF),onSurface=Color(0xFF153F50),
    surfaceVariant=Color(0xFFD9EFF2),onSurfaceVariant=Color(0xFF365F6B),
    surfaceContainer=Color(0xFFE1F4F6),surfaceContainerHigh=Color(0xFFF4FCFD),
    surfaceContainerHighest=Color(0xFFD1ECEF),outline=Color(0xFF59848F),
    outlineVariant=Color(0xFFB1D9DF),error=Color(0xFFA02D3B)
)

@Composable internal fun OceanTheme(content:@Composable ()->Unit){
    MaterialTheme(colorScheme=sea,shapes=Shapes(small=RoundedCornerShape(12.dp),medium=RoundedCornerShape(18.dp))){
        Surface(Modifier.fillMaxSize(),color=sea.background,contentColor=sea.onBackground,content=content)
    }
}

@Composable internal fun OceanPanel(tint:Color=sea.surface,content:@Composable ColumnScope.()->Unit){
    Surface(Modifier.fillMaxWidth(),shape=RoundedCornerShape(20.dp),color=tint,contentColor=sea.onSurface){
        Column(Modifier.padding(16.dp),verticalArrangement=Arrangement.spacedBy(10.dp),content=content)
    }
}

internal fun needsOffCheck(target:String,reviewing:Boolean)=target=="OFF" && !reviewing
