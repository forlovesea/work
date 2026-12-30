# 장비 진단
프로젝트 루트에서 $p=".\.venv\Scripts\python.exe"로 지정한다.
- & $p windows_client/probe.py 로 모의 시험한다.
- & $p windows_client/probe.py --host 장치IP 로 읽기 전용 상태를 확인한다. 로컬 터미널에서만 계정과 암호를 입력한다. 장치 라벨과 IP를 대조한다.
- 실제 전환은 펌프를 분리한 시험부하 승인 후 같은 명령 뒤에 --test-load ON 또는 --test-load OFF를 붙이고 화면의 확인 문구를 입력한다. 한 번에 한 방향만 실행하며 자동 원복하지 않는다. 현장 차단 수단을 준비하고 종료 후 OFF를 직접 확인한다. 오류 시 재시도 전에 실제 출력을 확인한다.
- HW/FW, 출력 재조회, 2초 간격 W, Tapo 앱과 기준계, 측정 시각을 기록한다. python-kasa의 current_consumption은 W 단위다.
- & $p -m windows_client.diagnostics 로 COM 목록, --port COM번호 로 USB 프레임을 확인한다. 연결 시 MCU 리셋 가능.
- & $p -m windows_client.diagnostics --camera 장치IP --channel 2 로 LAN RTSP 진단을 실행한다. 녹화하지 않는다.
- & $p -m PyInstaller --noconfirm ChamberSimulator.spec 로 모의 실행 파일을 다시 빌드한다.

실물 어댑터는 대시보드와 분리되어 있다. outbox는 단일 소유 스레드에서 사용하고 MQTT 콜백 데이터는 큐로 넘긴다. 현재 자동 broker 연결은 없다.
