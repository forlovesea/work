package kr.chamber.monitor

import org.junit.Test
import org.junit.Assert.*

class ControlGateTest {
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
