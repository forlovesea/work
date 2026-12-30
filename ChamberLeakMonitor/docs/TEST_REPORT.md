# 시험 기록 · 2026-12-30

Windows Python 3.10.11, 전용 .venv, python-kasa 0.7.7 (Requires-Python >=3.9,<4.0). pip check PASS. Windows 의존성 목록은 requirements.lock.txt 참조.
probe.py 모의 시험 PASS 후 GUI 구현. PyInstaller EXE 오프스크린 --smoke 종료 코드 0.
pytest 실행 결과는 [테스트 로그](pytest.txt) 참조. FastAPI와 Starlette 의존성 사용 중 deprecation 경고 2건. 별도 Ubuntu 재현은 NOT_RUN.

|자동 시험|환경|결과|연관 인수시험|
|---|---|---|---|
|PolicyTest 2건|JDK 17 / mockDebug|PASS|TC-20/49|
|test_wire, test_chunks|Simulator|PASS|TC-02/08/09|
|test_contracts, test_readback|Simulator|PASS|TC-19/49/52/53|
|test_command|Simulator|PASS|TC-19/20/21/23|
|test_dashboard|Simulator|PASS|TC-49/52|
|test_relay|Windows TestClient|PASS|TC-20/22/49/51|
|test_ack|SQLite와 모의 publisher|PASS|TC-14/15|
|test_bridge|Windows 모의 센서 → TestClient|PASS|TC-14/49/51|

아래 표는 사양서 전체 조건 기준이다. 부분 시험만 수행한 행은 NOT_RUN으로 유지한다. 모의 시험이 실물 및 운영 승인으로 이어지지 않는다.

|요구사항 추적 번호|시험|조건|판정 기준|전체 시험|
|---|---|---|---|---|
|REQ-01|TC-01|센서 미연결 상태에서 ST-LINK USB 연결, CubeProgrammer MCU 연결, GPIO LED 테스트|MCU 식별, build/download 정상, 가상 COM 확인|NOT_RUN|
|REQ-02|TC-02|COM 연결 115200 8N1, STATUS 캡처|CRC 정상, 1초 주기, version/seq/uptime 수신|NOT_RUN|
|REQ-03|TC-03|S1 실제 배출수 접촉/제거 20회|S1만 WET 검출, DRY 복귀, 위치 일치, 누락 0 목표|NOT_RUN|
|REQ-04|TC-04|S2 동일 시험 20회|S2만 감지, S1 정상 유지|NOT_RUN|
|REQ-05|TC-05|S1/S2 동시 물 접촉|두 지점 독립 incident 및 각각 복구|NOT_RUN|
|REQ-06|TC-06|짧은 접촉/결로/노이즈 검증|300ms 미만 단속 WET 조건은 debounce 필터, 실제 연속 감지 시험 결과 기록|NOT_RUN|
|REQ-07|TC-07|실제 배출수 종류별 감지, 바닥 경사/검출 높이 확인|목표 누수량에서 반복 검출; 정제수 미검출 시 센서 변경|NOT_RUN|
|REQ-08|TC-08|USB 분리 후 10초 대기 및 재연결|5초 내 UNKNOWN/COMM_LOST 표시, 기존 WET incident 유지, 자동 재연결|NOT_RUN|
|REQ-09|TC-09|CRC 오류/일부분 프레임/512B 초과/seq 중복 fixture 주입|무효 프레임 무시, 오류 로그, 다음 정상 프레임 재동기화|NOT_RUN|
|REQ-10|TC-10|Windows 정상 상태/누수/ACK/복구 화면|색상+텍스트 정확, ACK가 센서 상태를 바꾸지 않음|NOT_RUN|
|REQ-11|TC-11|C320WS 전원 또는 Wi-Fi 분리/재연결|stale/offline 표시, 자동 복구, 센서 처리 지연 없음|NOT_RUN|
|REQ-12|TC-12|정상망에서 누수 20회 → Ubuntu Event/FCM|timestamp 기록, 5초 이내 목표 충족률 보고, 중복 incident 없음|NOT_RUN|
|REQ-13|TC-13|Android foreground/background/잠금/Doze/알림 권한 거부/강제 종료|허용 상태에서 시스템 알림, 제한 상태의 안내/미수신 위험 확인|NOT_RUN|
|REQ-14|TC-14|이벤트 ACK 및 재알림|ACK 이전 일정 재통보, ACK 이후 종료, 누수 표시 유지, 중복 푸시 방지|NOT_RUN|
|REQ-15|TC-15|인터넷 분리 후 누수/복구, 재접속|로컬 감시/선택 녹화 지속, outbox event 재전송·ACK, 최신 상태 역전 없음|NOT_RUN|
|REQ-16|TC-16|관리자 앱에서 실시간 영상 보기(외부 LTE/5G 포함)|인증된 프레임/시각, 3~5fps 목표, 지연 기록, 종료 시 전송 중지|NOT_RUN|
|REQ-17|TC-17|이벤트 전후 영상 (저장 옵션 ON 시험)|이전 10초/이후 60초 목표, MP4 앱 재생, 시간/센서 표시, partial 처리|NOT_RUN|
|REQ-18|TC-18|안전한 시험 부하로 ON/OFF 20회|실제 readback 일치, 제어 결과와 감사 기록 일치, 중복 0|NOT_RUN|
|REQ-19|TC-19|plug API timeout/readback mismatch 주입|UNKNOWN 또는 FAILED, 성공 표시 금지, 자동 ON/재시도 없음|NOT_RUN|
|REQ-20|TC-20|WET/UNKNOWN 상태에서 ON 명령|Windows/API 모두 거부, 실제 출력 불변|NOT_RUN|
|REQ-21|TC-21|만료/중복/잘못된 session_id cmd 전달|출력 변경 없음, 결과 EXPIRED/REJECTED/기존 ACK|NOT_RUN|
|REQ-22|TC-22|Viewer/타 장치 접근 권한 테스트|제어 차단, 영상/이력 무단 접근 불가|NOT_RUN|
|REQ-23|TC-23|서버/PC 재시작 또는 제어 중 프로세스 kill|이전 명령 재실행 금지, readback 재동기화, UNKNOWN 이력|NOT_RUN|
|REQ-24|TC-24|디스크 용량 한도, 로그 5MiB 초과|회전/정리, 오류 명시, metadata 보존 우선|NOT_RUN|
|REQ-25|TC-25|Windows 부팅/로그인, 중복 실행|자동 시작 및 복구, 단일 instance|NOT_RUN|
|REQ-26|TC-26|72시간 Aging(센서/영상/서버/앱)|감시 중단 없음 목표, 메모리/CPU/디스크 추이 기록|NOT_RUN|
|REQ-27|TC-27|4주 Aging(현장 권장)|검출 성능·부식·결로·연결 장애·로그 점검, 불량 조치 기록|NOT_RUN|
|REQ-28|TC-28|복전 정책 검증(승인된 시험 부하)|콘센트 전원 복귀 상태 기록·안전 승인, SW 자동 변경 없음|NOT_RUN|
|REQ-29|TC-29|실제 펌프 연결 전 안전 점검|정격/기동전류/접지/누전차단/건조 설치 및 현장 승인 완료|NOT_RUN|
|REQ-30|TC-30|실제 펌프 수동 제어(승인 후)|배수 중단 위험 검토, 실제 ON/OFF readback, 물 유입·배수 상태 확인|NOT_RUN|
|REQ-31|TC-31|12V 2A 어댑터 및 SEN0454 각 채널 접점 검증|극성/전압 적합, 색상 실제 기록, 전원 회로와 접점 분리, GPIO 0/3.3V 확인|NOT_RUN|
|REQ-32|TC-32|N604SR WAN/LAN 및 DHCP 예약, C320WS/P110M Wi-Fi 재연결|IP 충돌 없음, PC에서 서비스 접근 가능, 포트포워딩 불필요|NOT_RUN|
|REQ-33|TC-33|C320WS stream1/2 VLC 및 Program RTSP 10분 이상|유효한 실제 해상도/fps/인증 확인, RTSP credential 미노출, 프레임 stale 검증|NOT_RUN|
|REQ-34|TC-34|microSD 미삽입, event_recording_enabled=false|실시간 PC/앱 영상 정상, 사건 메타데이터 저장, 영상 파일/업로드 없음|NOT_RUN|
|REQ-35|TC-35|P110M 로컬 제어 시험(승인된 시험부하, WAN 분리)|실제 인증 및 readback 결과, WAN 장애 시 로컬 기능 범위 기록, 실패 시 Mock 유지|NOT_RUN|
|REQ-36|TC-36|공유기·카메라 전원 차단 및 복구 / Wi-Fi 신호 저하|장치별 장애 명시, 센서 USB 감시는 유지, 자동 재연결, LAN 대안 시험|NOT_RUN|
|REQ-37|TC-37|P110M OFF 상태에서 나머지 장치 확인 (시험부하)|NUCLEO/센서/카메라/N604SR/노트북 전원 및 감시 유지|NOT_RUN|
|REQ-38|TC-38|실제 배출수, 센서 전원 OFF/접점 단선/장시간 방치|미검출 한계 기록, 무전압 저전류 접점 반복 검증, 독립 안전대책 확인|NOT_RUN|
|REQ-39|TC-39|Ubuntu 20.04 preflight 및 보안/기존 서비스 점검|ESM 및 승인된 runtime/DB/broker 패치 확인, 충돌 미발생, 미충족 시 배포 중단|NOT_RUN|
|REQ-40|TC-40|Relay API/worker systemd 재기동 및 서버 재부팅|자동 시작, health 정상, DB 이벤트/FCM outbox 보존, 명령 재실행 없음|NOT_RUN|
|REQ-41|TC-41|외부망 443/8883 TLS 및 포트 점검|인증서 검증 성공, DB/API 내부 포트 외부 접근 차단, 장치 ACL 정상|NOT_RUN|
|REQ-42|TC-42|Galaxy S25 실기기 APK 설치, 실행, 화면 회전 및 큰 글꼴|API 35+ 정상, 시스템 bar/IME 중첩 없음, 화면 UI 정상|NOT_RUN|
|REQ-43|TC-43|Android 15/API35 및 Android16/API36 emulator 빌드/시험|로그인·상태·영상·제어 Mock 정상 실행, API 34 설치 불가 의도 확인|NOT_RUN|
|REQ-44|TC-44|Galaxy Wi-Fi/5G 전환 및 잠금/Doze/절전/알림권한 거부|조건별 알림 및 재접속 검증, 제약 표시, 지연/실패 기록|NOT_RUN|
|REQ-45|TC-45|Galaxy → Ubuntu → Windows → P110M 모의 또는 승인 시험부하|command_id와 readback 일치, 중복/만료 차단, 실제 성공/UNKNOWN 구분|NOT_RUN|
|REQ-46|TC-46|Windows가 서버 장애 중 WET/DRY 이벤트 저장 후 복구|outbox 이력 동기화, 최신 상태 보존, 이전 제어 재실행 없음|NOT_RUN|
|REQ-47|TC-47|앱 release 빌드/서명/재설치·업데이트|서명 검증, 비밀 미포함, 토큰 및 알림 권한 재확인, 실제 배포 APK 기록|NOT_RUN|
|REQ-48|TC-48|Windows 로그인/로그오프·절전·재부팅 및 자동 복구|운영 모드에서 무인 감시 요구 충족 여부 확인, 불충족 시 제약/서비스 분리|NOT_RUN|
|REQ-49|TC-49|Mock W fixture(45.2, 0.0, null, 잘못된 단위/NaN/음수)|유효 0W 보존, 변환 정확, 오류값 무효, 출력/계측 품질 독립|NOT_RUN|
|REQ-50|TC-50|P110M 실제 에너지 API 및 Tapo 앱/기준 전력계 비교(승인 시험부하)|Python 3.10 호환 lock, 실측 W 성공, 조회시점/오차/버전 기록|NOT_RUN|
|REQ-51|TC-51|Windows → MQTT → DB → REST/WS → Android 전력 변경|같은 W·품질·시각 전달, 정상망 최대 5초 송신 주기 목표|NOT_RUN|
|REQ-52|TC-52|에너지 API timeout, 계측 갱신 중단 및 WAN/WS 끊김/복구|-- W/STALE/UNAVAILABLE, 마지막값 별도, 0W 오표시/역전 없음|NOT_RUN|
|REQ-53|TC-53|P110M OFF readback 성공·전력 미확인 및 ON+0W|제어 성공은 readback, 추정 운전과 실제 출력·전력 분리|NOT_RUN|
|REQ-54|TC-54|선택 kWh/V/A capability 유무 및 기간|지원 확인 필드만 표시, 단위·기간 정확|NOT_RUN|
|REQ-55|TC-55|Windows/Relay Python 3.10 새 venv 재현|interpreter/lock 설치, pip check/pytest 성공, 공인 운영 보안 승인 별도|NOT_RUN|
