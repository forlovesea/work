# 챔버 누수 감시 · Rev.2.2 개발판

현재 Windows 모의 운전용이다. 실제 펌프를 연결하거나 공인 서버로 열지 않는다.
Windows에서 dist/ChamberSimulator 폴더 전체를 유지하고 ChamberSimulator.exe를 실행한다.
쓰기 가능한 위치에서 시작한다. 모의 이력은 실행 디렉터리의 simulation.db에 저장된다.

## PowerShell
프로젝트 폴더에서 실행한다. 기존 .venv가 있다면 생성과 설치를 생략한다.

```powershell
python -c "import sys; assert sys.version_info[:2]==(3,10)"
python -m venv .venv
$p = ".\.venv\Scripts\python.exe"
& $p -m pip install -r requirements.lock.txt
& $p -m pip check
& $p windows_client/probe.py
& $p protocol/generate.py
& $p -m pytest -q --basetemp=.test-tmp
& $p -m windows_client.main
```

모의 화면에서 두 센서를 DRY로 설정하고 ON을 확인한다. S2를 WET로 바꾸고 알람 확인 후에도 경보가 남는지 확인한다. 설정에서 45.2, 0.0, 수신 중지 순으로 선택하고 10초 후 현재값과 마지막 유효값을 비교한다. 모의 계측과 출력은 독립이다. 영상 탭은 시각 표시만 제공한다.

별도 터미널에서 로컬 Relay를 먼저 실행한다. GUI 실행 명령 끝에 --relay 를 붙이면 모의 센서와 전력만 Relay로 전송한다. 제어와 경보 확인은 각 프로그램에서 독립적이다. Android 모의 앱은 자체 상태를 사용한다.
```powershell
.\.venv\Scripts\python.exe -m uvicorn ubuntu_server.mock:app --host 127.0.0.1 --port 8765
```
[로컬 API 시험](http://127.0.0.1:8765/docs) · [시험 기록](docs/TEST_REPORT.md) · [사양서](docs/SPEC.md) · [장비 시험](windows_client/README.md)
