package kr.chamber.monitor

internal class WatchPolicy(start:Long){
    private var lastGood=start
    private var nextFault=start+30000
    private val due=mutableMapOf<String,Long>()
    val wet get()=due.keys.toSet()
    fun state(now:Long,online:Boolean,sensors:Map<String,String>){
        if(!online)return
        for(id in listOf("S1","S2")){
            when(sensors[id]){
                "WET" -> due.putIfAbsent(id,now+60000)
                "DRY" -> due.remove(id)
            }
        }
        if(listOf("S1","S2").all { sensors[it]=="DRY" || sensors[it]=="WET" }){
            lastGood=now
            nextFault=now+30000
        }
    }
    fun lost(now:Long)=now-lastGood>=30000
    fun warnings(now:Long):List<String>{
        val result=mutableListOf<String>()
        if(now>=nextFault){
            result.add("LOSS")
            nextFault=now+300000
        }
        for(id in wet)if(now>=due.getValue(id)){
            result.add(id)
            due[id]=now+60000
        }
        return result
    }
}
