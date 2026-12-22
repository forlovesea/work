48V Battery / Rectifier Virtual CAN Simulator — Rev 0.3
======================================================
Python 3.10+ / Tkinter / 표준 라이브러리만 사용. Windows VS Code에서 ZIP을 풀고
서로 다른 두 터미널에서 다음 명령 실행:
  python -m tkinter
  python -m py_compile rectifier_sim.py battery_sim.py
  python rectifier_sim.py
  python battery_sim.py
배터리 전원 ON 후 약 2~3초 동안 초기화 및 왕복 검증이 진행됩니다.

UDP: localhost 127.0.0.1, 정류기 39001 / BMS 39002. Node 1 고정.
가상 프레임은 CAN ID big endian 2바이트 + CAN payload 8바이트입니다.
실제 CAN 물리 계층/속도/CRC/Arbitration/Bus-off는 구현하지 않습니다.

Rev 0.3 변경점 (프로토콜 1.2)
- 기존 10개 CAN ID 유지, HBR 0x110+Node (Node 1: 0x111) 추가.
- HB 0x101: [Major=1, Counter, Rectifier state, 왕복 확인 0/1, 0, 0, 0, 0].
- HBR 0x111: [Echo Counter, Result=0, Major=1, Minor=2, BMS State, Alive, 0, 0].
- 500ms마다 HB, 100ms 이내 HBR. Echo/Alive/버전/예약 검증, 별도 HB 재전송 없음.
- 정류기: 유효 HBR 연속 3회 + 필수 프레임(STATE/STAT/LIM/ALM) 유효 → 다음 HB B3=1.
- BMS: 유효 HB 연속 3회 + B3=1 → STATE bit4=1. 이후 정류기 신규 CMD 허용.
- 응답 누락/오류 시 B3=0, BMS에서 이전 CAN 허가 및 캐시 초기화. HB 자체 단절 시 1.5초 만료.
- 정류기 LED: 정상 녹색, 응답 오류/초기화 주황, HBR 1.5초 초과/필수 상태 만료 빨강,
  OFF 확인 회색(별도 UDP !POWER 신호, 실제 CAN 규격 아님).
- 배터리 장애 주입 탭: HB 요청 무시, HBR 응답 유실, Echo 오류, Minor 0/1/2 선택.
- 기존 ACK 유실, 접점/만충/보호 상태 및 CSV 로그 유지.

간단 시험: 정상 연결 → 충전 허가 → HBR 유실 ON → 주황/빨강 및 BMS 허가 만료 확인
→ 유실 OFF → 왕복 확인 후 녹색 → 신규 허가 → HB 무시/Echo 오류/구버전 등 시험.

검증: Linux Xvfb에서 두 GUI 객체와 별도 UDP 소켓을 이용하여 정상 연결, 충전 명령,
HBR 유실/허가 만료, 복구, Echo 오류, HB 단방향 장애, 버전 불일치, 전원 OFF 검증.
Windows 실행 및 실제 CAN 하드웨어 검증은 미수행. 시험성적서 103건은 미시험 상태 유지.
기존 48V/10A 세부 정격 및 보호 기준은 확정 전이며 화면 기본값은 시험용.
실제 충전기 출력 제어, 안전 임계값, 접점 피드백, 중요부하 정책은 제조사 합의 필요.
Rev 0.2와 Rev 0.3 혼용 시 자동 제어를 허용하지 않습니다.
