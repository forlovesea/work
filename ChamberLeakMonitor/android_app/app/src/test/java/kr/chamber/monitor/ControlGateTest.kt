package kr.chamber.monitor

import org.junit.Test
import org.junit.Assert.*

class ControlGateTest {
    @org.junit.Test fun cameraRate(){
        val link=Speed()
        repeat(6){link.sample(220,120000)}
        assertEquals(3,link.level)
        repeat(5){link.sample(1800,120000)}
        assertEquals(0,link.level)
    }
    @org.junit.Test fun labelsAndActions(){
        assertEquals("정상",sensorLabel("DRY"))
        assertEquals("누수 발생",sensorLabel("WET"))
        assertEquals("센서 상태 미확인",sensorLabel("UNKNOWN"))
        for(now in listOf("ON","OFF","UNKNOWN","")) {
            assertEquals(null,availablePower(now,true))
            assertEquals(mapOf("ON" to "OFF","OFF" to "ON")[now],availablePower(now,false))
        }
    }
    @Test fun lockAlarmOnlyForCurrentEvents(){
        val t="2027-01-02T15:00:00.123456Z"
        val now=java.time.Instant.parse(t).toEpochMilli()
        for(kind in listOf("LEAK_DETECTED","PUSH_TEST")){
            assertTrue(wakeAlarm(kind,t,now+1000))
            assertFalse(wakeAlarm(kind,t,now+120001))
            assertFalse(wakeAlarm(kind,"",now))
        }
        assertTrue(wakeAlarm("REMINDER","",now))
        for(kind in listOf("LEAK_CLEARED","LOSS","heartbeat"))assertFalse(wakeAlarm(kind,t,now))
    }
    @Test fun pushTestIsDistinct(){
        assertTrue(leakLabel("PUSH_TEST").contains("실제 누수 아님"))
        assertNotEquals(leakLabel("PUSH_TEST"),leakLabel("LEAK_DETECTED"))
    }
    @Test fun outageAndWet(){
        val p=WatchPolicy(0)
        assertTrue(p.warnings(29999).isEmpty())
        assertEquals(listOf("LOSS"),p.warnings(30000))
        assertTrue(p.warnings(329999).isEmpty())
        assertEquals(listOf("LOSS"),p.warnings(330000))
        val wet=mapOf("S1" to "WET","S2" to "DRY")
        p.state(331000,true,wet)
        p.state(390000,true,wet)
        assertEquals(listOf("S1"),p.warnings(391000))
        p.state(392000,false,mapOf("S1" to "DRY"))
        assertEquals(listOf("LOSS","S1"),p.warnings(451000))
        p.state(452000,true,wet+("S1" to "DRY"))
        assertTrue(p.wet.isEmpty())
        assertFalse(p.lost(452000))
    }
    @Test fun relayPairAndDirection(){
        val code="A".repeat(32)
        val line="CLMR1|example.org:11443|$code|guest"
        assertEquals(Pairing("example.org:11443",code,"",""),parsePair(line))
        for(bad in listOf("a@b","host:65536","host/path","host:0"))
            assertTrue(runCatching{parsePair(line.replace("example.org:11443",bad))}.isFailure)
        for(now in listOf("ON","OFF","UNKNOWN")) for(action in listOf("ON","OFF"))
            assertEquals(now!="UNKNOWN" && now!=action,oppositePower(now,action))
    }
    @Test fun blockedWhenNotOperator(){
        for(user in listOf("","viewer2","viewer3","viewer4","viewer5"))
            assertNotNull(controlBlock(user,true,true,false,"test",true,"ON"))
    }
    @Test fun openDialogBeforeReason(){
        assertNull(controlBlock("operator",true,true,false,null,true,"OFF"))
        assertNotNull(controlBlock("operator",true,true,false," ",true,"OFF"))
        assertNotNull(controlBlock("operator",false,true,false,null,true,"OFF"))
    }
    @Test fun operatorRequiresAllConditions(){
        for(role in listOf("operator","guest")) for(bits in 0..63){
            fun flag(i:Int) = (bits and (1 shl i))!=0
            val block=controlBlock(role,flag(0),flag(1),!flag(2),
                if(flag(3)) "test" else " ",flag(4),if(flag(5)) "OFF" else "UNKNOWN")
            assertEquals(bits==63,block==null)
        }
    }
}
