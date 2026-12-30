package kr.chamber.monitor

fun canStart(first:String, second:String) = first=="DRY" && second=="DRY"
fun wattsText(quality:String,last:String):String {
    val value=last.toDoubleOrNull()
    return if (quality=="VALID" && value!=null && value.isFinite() && value>=0) "$last W" else "-- W"
}
