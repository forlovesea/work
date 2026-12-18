SW version: v1.0.0 (Rectifier / Battery)
CAN protocol: Rev 0.3 / wire version 1.2
Version source: app_version.py

48V CAN Simulator Rev 0.3 - USB2CANFD / SLCAN edition
====================================================
기존 Rev 0.3 CAN 응용 프로토콜 (버전 1.2, Node 1) 유지.
UDP 제거. 첨부 vehicle_can_simulator_commented.py의 SLCAN 방식 사용.
GUI는 기존 Tkinter 유지, 각 프로그램이 독립 COM 포트 1개에서 송수신.

1. 연결 (시험 전용 CAN 버스, 실제 배터리 전력 단자 연결 불필요)
 PC USB -> USB2CANFD #1 (정류기, 예 COM48)
 PC USB -> USB2CANFD #2 (배터리, 예 COM49)
 #1 CAN-H <-> #2 CAN-H, CAN-L <-> CAN-L
 CAN GND 단자가 양쪽에 있고 제조사 결선 지침에 맞으면 GND 연결.
 버스 양 끝 각각 120 ohm 종단. 내장 종단 사용 시 중복 설치 금지.
 전원 끈 상태에서 결선/종단 확인. 48V 전력 단자를 CAN 핀에 연결 금지.

2. Windows / VS Code
 ZIP 전체를 같은 폴더에 풀고 터미널에서:
   py -m pip install -r requirements.txt
   py -m py_compile rectifier_sim.py battery_sim.py slcan_transport.py
 첫 터미널: py rectifier_sim.py
 두번째 터미널: py battery_sim.py
 COM 번호는 장치 관리자에서 확인. 두 프로그램에 동일 포트 사용 금지.
 기존 차량 프로그램 등 COM을 사용 중인 다른 앱 종료.
 양쪽 Serial baud 115200, CAN 250 kbps (Rev 0.3 기본값) 선택.
 첨부 예제는 S6=500 kbps. 양쪽 500 선택도 가능 (규격 외 시험 설정).
 250은 표준 SLCAN S5 명령 사용. 장치 펌웨어 지원 여부는 실제 확인 필요.
 연결 버튼을 양쪽에서 누른 후 배터리 전원 ON 체크.
 채널 설정: C -> S5/S6 -> O; S/O 명령에서 CR 응답 확인, BEL 오류 표시.
 COM 연결 시 약 0.18초 설정 지연, 읽기는 10ms GUI 타이머에서 nonblocking.
 쓰기 제한 50ms, USB 오류 발생 시 포트 닫고 수동 재연결.

3. 시험
 정상: HB 0x101 / HBR 0x111 / 3회 확인 및 필수 상태 수신 후 녹색.
 충전/방전 명령과 상태 조회, 보호/접점, ACK 유실/재전송, 로그 CSV 기존 유지.
 HBR 유실: 주황 -> 1.5초 후 빨강. HB/HBR 복구 후 다시 녹색.
 CAN 송수신 허용 체크 해제: SW 장애 주입이며 실제 물리 단선은 아님.
 케이블 물리 분리 시험은 별도로 수행. CAN 컨트롤러의 자동 재전송/Bus-Off는 펌웨어에 따름.
 배터리 OFF 체크: 마지막 STATE OFF 프레임 송신 시도, 이후 응용 CAN 송신 중지.
 정류기 회색은 COM 미연결 또는 마지막으로 받은 OFF 상태 표시.
 시작부터 배터리 OFF 또는 갑작스런 단선/전원 상실은 CAN 무응답으로 구분 불가.
 OFF 상태에서는 USB 어댑터가 열린 채로 남아 물리 CAN ACK를 할 수 있음.
 정류기 TX 로그는 COM write 성공이며 상대 수신 보장은 HBR/ACK로 확인.
 SLCAN CR/z 응답은 장치 응답, CAN 하드웨어 ACK와 별개.

4. 제한
 실제 USB2CANFD, Windows 드라이버 및 전기적 CAN 검증은 미수행.
 Linux 가상 디스플레이 + 가짜 serial 장치로 양쪽 GUI 및 응용 계층 시험.
 SLCAN 타이밍 및 어댑터 펌웨어별 동작은 실제 장비 확인 필요.
 본 프로그램은 시험용이며 실배터리 안전 제어 SW가 아님.

[UI 수정] 배터리 우측 상단 전원 ON 하기 / 전원 OFF 하기 버튼을 누르면 전원이 전환됩니다. 기존 체크박스와 연동됩니다. 상태 LED는 별도 표시입니다. COM 연결은 별도로 수행해야 합니다.

[LogFix / 로그 개선]
- CAN 로그 탭에서 스크롤을 위로 올리면 표시 중인 화면(최대 2,000행)을 고정합니다.
  가장 아래로 이동하면 최신 2,000행으로 자동 복귀합니다. 고정 중에도 수신/기록은 계속됩니다.
  수동 일시정지 체크 시에는 스크롤 끝에서도 정지 유지, 체크 해제 또는 최신 로그로 이동 버튼으로 복귀.
- 메모리 최근 10,000행 순환 보관, 화면 최대 2,000행, UI 갱신 100ms 간격.
  CSV 저장 버튼은 최근 10,000행을 수동 저장. 로그 지우기는 메모리/화면만 삭제(저장 파일 유지).
- 실시간 저장 옵션: 폴더 선택 또는 직접 입력, 보관 파일 수 지정(기본 20, 범위 1~100), 체크 ON.
  체크 이후의 신규 로그만 UTF-8 BOM CSV로 저장. Windows Excel에서 열 수 있습니다.
  예: rectifier_20261215_173700_123456_0001.csv, battery_..._0001.csv.
  파일 크기는 헤더/BOM 포함 최대 5,000,000 bytes. 행을 분할하지 않고 다음 파일로 넘깁니다.
  현재 기록 세션에서 보관 파일 수를 넘으면 가장 오래된 파일을 자동 삭제합니다.
  기본값 20개는 세션당/프로그램당 최대 약 100MB. 이전 세션 파일은 삭제하지 않으므로 누적 용량은 직접 관리.
  화면 고정/일시정지와 파일 기록은 독립. COM 해제 이후에도 저장 옵션은 유지됩니다.
  기록 체크 해제/정상 종료 시 큐의 남은 로그를 저장하고 파일 닫기. 일반 기록 flush 약 1초 주기.
  디스크 쓰기 별도 스레드, 최대 4,096행 큐, 큐 초과 누락 카운터 표시. 저장 오류는 옵션 상태에 표시.
  강제 종료 또는 디스크 오류/지연 시 일부 로그가 누락될 수 있습니다. 정상 종료 대기 최대 3초.
- 필수 공통 파일 can_log.py를 기존 slcan_transport.py와 같은 폴더에 두십시오.
- Rev 0.3 CAN ID, 데이터 및 USB2CANFD 연결 규격 변경 없음. PowerFix 버튼 유지.
- 자체 검증: py -m py_compile rectifier_sim.py battery_sim.py slcan_transport.py can_log.py
  test_mock_serial.py, test_log.py (GUI 환경 필요). 실제 Windows/USB2CANFD 환경 시험은 별도 수행 필요.

[UIFix / 화면 개선]
- 상단 상태는 캡처 스타일의 남색 배경 + 컬러 문자/점으로 통일. 정상 민트, 오류 주황, 장애 빨강, OFF 회색.
- 두 프로그램 모두 우측 상단의 둥근 파스텔 전원 버튼으로 응용 전원 ON/OFF. 기본 OFF.
  COM 연결은 별도이며 정류기 OFF 시 HB/CMD/REQ 송신 및 수신 처리 중단, 보류 요청 취소, 상태 무효화.
  배터리의 기존 전원 체크박스와 상단 버튼은 동기화. USB 어댑터 자체 전원은 유지됩니다.
- 운전 상태/접점은 색상별 카드로 표시. 각 탭 우측 상단 및 연결 설정 우측의 내용 설명 버튼은 스크롤 가능한 별도 창을 엽니다.
- 기존 LogFix 기능 및 Rev 0.3 CAN 데이터맵 유지. 공통 ui_common.py 추가.
- 실행: 기존과 동일. 두 프로그램 COM 연결 후 각각 전원 ON 버튼을 눌러야 합니다.
- 검증: Linux Xvfb + mock serial GUI/통신 및 로그 시험. Windows 실장비/폰트 렌더링은 미시험.

[UI Polish]
- 전원 버튼: 4x4 서브픽셀 안티앨리어싱, 둥근 모서리, 기존 파스텔 색상 유지. 추가 라이브러리 불필요.
- 운전 상태 / 접점: 양쪽 동일 4행 (운전 모드 / 충전·방전 허가 / HB 연속 수신·CAN 제어 / 접점 1·2·3), 각 행 균등 배치, 한 줄 카드.
- Rev 0.3 CAN 규격 및 기존 로그 기능 유지.

[UI PopupFix]
정류기 제어 5개 버튼 및 즉시 조회: 클릭 알림(1초 자동 닫힘, 확인 버튼 즉시 닫힘). 비모달이며 ACK 결과와 별개.
공통 운전 모드 카드: 2열 중 첫 번째 열에 항목명과 상태값, 두 번째 열은 공백.

GridFix: 모든 상태 카드 행에 공통 3열 그리드 적용. 기존 PopupFix 기능 유지.

[TabFix] 선택된 메뉴 탭: 파스텔 민트 #BCEBD0, 글자 #18583C. 비선택 및 비활성 색상 유지.

[RowColorFix]
운전 상태 / 접점: 정상·정보 상태의 1~4행은 파스텔 파랑 / 민트 / 연보라 / 청록. 경고, 이상, 미확인은 기존 주황 / 빨강 / 회색 우선. CAN 규격 및 로직 변경 없음.

[IconFix]
정류기/배터리 타이틀바 아이콘 변경. icons 폴더를 소스와 함께 유지하십시오. Windows에서는 다중 해상도 ICO, 그 외 환경에서는 PNG를 사용합니다. 추가 런타임 라이브러리는 필요하지 않습니다.

[ControlLayoutFix]
정류기 CAN 제어 3행 색상 구분 및 공통 열 정렬. INFO 자동 조회 로직은 변경하지 않음.

v1.0.2: 모든 내용 설명 팝업에 약어 영문 원문 및 한글 설명, 약어 사전 목차를 추가했습니다. 배터리 운전 / 상태 가이드도 확장했습니다.


v1.0.3: Rectifier Operation / Contact cards retain fixed category background colors in all states; right-hand status values preserve warning, fault and unavailable colors. Battery layout and CAN logic unchanged.

[v1.0.4]
배터리 운전 상태 / 접점에도 정류기와 동일한 고정 행 색상 및 상태값 색상을 적용.
정류기와 배터리 각각 중복 실행 방지 (Windows 세션별 named mutex, Linux 사용자별 flock). 서로 다른 프로그램은 동시 실행 가능. 정상 종료 및 강제 종료 시 OS가 잠금 해제. CAN 프로토콜 변경 없음.

[v1.0.5] 공통 약어 사전 HB 영문 표기를 Heartbeat로 통일. 중복 괄호 제거. CAN 통신 및 제어 로직 변경 없음.

[v1.0.6] 정류기 통신 진단 / 배터리 접점·장애 주입 다음에 실시간 CAN 통신 상황 탭 추가. 기존 TX/RX 카운터 기반 초당 패킷 수, 1초 갱신, 최근 60초, 탭 이탈 시 타이머 중지, 저장 없음. 기존 프로토콜 및 INFO 조회 정책 변경 없음.
