from pathlib import Path
import re,sys
root=Path(__file__).parent
rows=re.findall(r'^\| (TC-\d+) \| (.*?) \| (.*?) \|', (root/'SPEC.md').read_text(encoding='utf8'),re.M)
assert len(rows)==55
report="""# 시험 기록 · 2026-12-30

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
"""
for i,(tc,action,expected) in enumerate(rows,1):
    report+=f'|REQ-{i:02}|{tc}|{action}|{expected}|NOT_RUN|\n'
(root/'TEST_REPORT.md').write_text(report,encoding='utf8')

