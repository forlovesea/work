# LFP Battery Contact Monitor

release 폴더의 LFP_Battery_Contact_Monitor_로 시작하는 EXE 한 개만 실행합니다. 이전 GUI_Test.cmd와 dist 폴더는 구형 시연용입니다.

## 실제 모듈
1. 장비 매뉴얼에 따라 결선과 입력 사양을 확인한 후 USB-RS485 어댑터를 연결합니다.
2. 시뮬레이션을 끈 상태에서 새로고침을 누르고 COM 포트, 속도, 장치 ID를 확인합니다. 기본 9600 bps, 8N1, ID 1입니다.
3. 연결을 누릅니다. FC02로 주소 0부터 8개 입력만 읽습니다. 송신과 정상 응답 수가 증가하는지 확인합니다.
4. 원시 접점 순서는 1, 2, 3입니다. 각 비트 1을 CLOSE로 해석합니다. 독립적으로 확인한 실제 접점과 반대인 채널만 연결 해제 후 반전을 선택하세요. 정상 논리값은 110입니다. 전체 OPEN은 원인 미확인입니다.
5. 통신 오류 시 미확인으로 표시하며 자동 재연결을 선택하면 3초 뒤 재시도합니다. 연결 해제 시 재시도도 중단합니다.
6. 종료 전에 CSV 저장을 누릅니다. 현재 세션의 REAL 및 SIMULATION 이벤트가 함께 저장됩니다. 자동 저장은 지원하지 않습니다.

## 개발
Python 3.11 이상 권장. python -m pip install -r requirements.txt 후 python application.py 실행.
python -m pytest -q 로 모의 통신과 GUI를 검증합니다. 실장비 시험은 별도로 필요합니다.
Windows에서 python -m pip install pyinstaller 후 python build_release.py 로 release 폴더에 단일 EXE를 생성합니다.
버전은 application.py의 VERSION에서 관리합니다. 아이콘 재생성 시에만 Pillow와 make_icon.py가 필요합니다.

