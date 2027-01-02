package kr.chamber.monitor

import androidx.compose.ui.graphics.toArgb
import org.junit.Assert.*
import org.junit.Test

class PowerColorsTest {
    @Test fun onlyOffNeedsSecondStep(){
        assertTrue(needsOffCheck("OFF",false))
        assertFalse(needsOffCheck("OFF",true))
        assertFalse(needsOffCheck("ON",false))
    }
    @Test fun leakTransitions(){
        assertEquals("모의 누수 발생",leakLabel("LEAK_DETECTED"))
        assertEquals("모의 누수 해제",leakLabel("LEAK_CLEARED"))
    }
    @Test fun powerPalette(){
        for((state,color) in mapOf("ON" to 0xFFBCEACB,"OFF" to 0xFFFFC7C7,"UNKNOWN" to 0xFFE5E7EB)){
            assertEquals(color.toInt(),powerColors(state).fill.toArgb())
        }
        assertEquals(powerColors("UNKNOWN"),powerColors(""))
        assertNotEquals(powerColors("ON").muted,powerColors("ON").fill)
        assertNotEquals(powerColors("OFF").muted,powerColors("OFF").fill)
    }
}
