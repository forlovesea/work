package kr.chamber.monitor

import org.junit.Test
import org.junit.Assert.*

class ControlGateTest {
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
