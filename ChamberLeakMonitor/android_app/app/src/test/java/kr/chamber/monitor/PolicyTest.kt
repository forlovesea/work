package kr.chamber.monitor

import org.junit.Test
import org.junit.Assert.*

class PolicyTest {
    @Test fun power() {
        assertEquals("0.0 W",wattsText("VALID","0.0"))
        assertEquals("45.2 W",wattsText("VALID","45.2"))
        for(q in listOf("STALE","UNKNOWN","UNAVAILABLE","UNSUPPORTED"))
            assertEquals("-- W",wattsText(q,"45.2"))
        assertEquals("-- W",wattsText("VALID","NaN"))
    }
    @Test fun interlock() {
        assertTrue(canStart("DRY","DRY"))
        assertFalse(canStart("DRY","WET"))
        assertFalse(canStart("UNKNOWN","DRY"))
    }
}
