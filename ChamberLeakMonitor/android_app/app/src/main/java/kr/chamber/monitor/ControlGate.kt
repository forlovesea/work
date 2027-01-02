package kr.chamber.monitor

internal fun controlBlock(user:String, enabled:Boolean, video:Boolean, pending:Boolean,
                          reason:String?, fresh:Boolean, output:String):String? = when {
    user.isEmpty() -> "제어 권한을 확인하고 있습니다."
    user!="operator" && user!="guest" -> "조회 전용 계정입니다. 제어하려면 로그아웃 후 Windows에서 operator QR을 새로 발급해 앱으로 등록하세요."
    pending -> "요청 처리 중 · 실제 전원 확인 중입니다."
    !fresh -> "상태 수신 지연 · WSS 연결을 확인하세요."
    output !in listOf("ON","OFF") -> "Windows에서 P110M 조회를 시작하고 전원을 확인하세요."
    !video -> "실시간 영상 보기를 눌러 실제 영상을 확인하세요."
    !enabled -> "Windows에서 원격 직접 제어 허용과 P110M 연결을 확인하세요."
    reason!=null && reason.isBlank() -> "전환 사유를 입력하세요."
    else -> null
}

internal fun sensorLabel(value:String)=when(value){
    "DRY" -> "정상"
    "WET" -> "누수 발생"
    else -> "센서 상태 미확인"
}

internal fun availablePower(output:String,blocked:Boolean):String? = when {
    blocked -> null
    output=="ON" -> "OFF"
    output=="OFF" -> "ON"
    else -> null
}

internal fun oppositePower(now:String,action:String) = availablePower(now,false)==action
