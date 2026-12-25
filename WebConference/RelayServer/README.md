# 모아 · Python 화상회의 중계서버
문서 업데이트: **2026년 10월 19일 · 기능 기준 2392a2d**. Master·참석자·방장·서버 관리자의 세부 절차는 **[통합 상세 매뉴얼](../화상회의_상세매뉴얼.html)** 또는 [역할별 원문](../문서/사용매뉴얼.md)을 참고하세요. 기존 서버의 일상 점검과 업데이트는 [서버 운영 안내](../SERVER_OPERATIONS.md)에 정리했습니다.

Python 중계 서버와 브라우저 클라이언트로 구성됩니다. 서버는 FastAPI + aiortc, 음성 인식은 Vosk 또는 지연을 허용하는 faster-whisper 한국어 모델, 기록 저장은 SQLite를 사용합니다. 클라이언트는 설치 없이 브라우저에서 접속하며 카메라·화면 공유 API와 통신 품질 측정은 JavaScript로 구현합니다.

이 디렉토리(`화상회의/RelayServer`)가 서버의 독립 실행·배포 단위입니다. 영상·음성은 이 Python 서버를 경유하며, HTTPS는 Nginx, NAT 중계는 coturn을 사용합니다. `deploy/native/`의 설치 스크립트와 systemd 서비스로 운영합니다. 방 생성·입장 API, WebRTC 연결 협상, 발표권 제어, 화이트보드 동기화, 음성 인식 및 회의록 저장을 포함합니다.

## 구현 범위

| 기능 | 동작 |
| --- | --- |
| 접속 설정 | 중계 서버 주소, 내 이름, 방 접속 ID, 마이크·스피커·카메라 설정 |
| 장치 기본값 | **마이크·스피커 꺼짐**. 카메라도 꺼짐. 이전 사용 여부를 저장하지 않음 |
| 방 생성 | 방장 이름·연락처로 Master 이메일 승인 후 회의 생성. 방 이름, FREE Talk/회의 모드 선택, 무작위 접속 ID 자동 생성 |
| Master 관리 | 비밀번호 인증 후 이메일 승인 없이 생성, 전체 방 조회·입장, 강제 퇴장, 방 삭제. [키 등록·재설정](../MASTER_ADMIN.md) |
| 초대 | 방장 화면에서 초대 링크 복사. 링크를 열면 서버 주소·접속 ID 자동 입력 후 이름을 확인하고 입장. 기존 주소·ID 복사도 지원 |
| FREE Talk | 모든 참석자가 동시에 말할 수 있고 수신 브라우저가 여러 음성을 동시에 재생 |
| 회의 모드 | 방장이 발표자 지정. 손들기 지원. 서버에서 발표자 외 음성 차단 |
| 자동 회의록 | 회의 모드에서 선택. 서버의 한국어 음성 인식 → 발언자·시간별 전사 → SQLite 저장 |
| 회의록 저장 | Word·PDF·텍스트 중 선택해 전체 대화 저장. ‘회의록 요약 추가’ 체크 시 주제별 대표 발언, 확정 결정, 실행 항목, 메모를 함께 저장 |
| 다중 화면 | 모든 참석자의 영상 타일. 음성은 화면 배치에 관계없이 재생 |
| 발표자 화면 | 발표자 영상 또는 공유 화면을 크게 표시. 전체 화면 버튼 지원 |
| 통신 상태 | 보기 탭 오른쪽에 5단계 색상·막대. 터치하면 지연·손실·지터 표시. 내 브라우저와 서버 사이의 추정 상태 |
| 웹캠 화질 | 기본 자동 360p~720p 조절. 수동 360p·540p·720p·1080p. 화면 공유는 웹캠 제한에서 제외 |
| 저장 대기 안내 | 자동 기록 중 라벤더색, 처리 대기 살구색, 기록 꺼짐·대기 0건은 민트색. 큰 숫자와 부드러운 깜박임 |
| 화이트보드 | 현재 발표자가 그리기·색·두께·지우기 제어. 늦게 들어와도 기존 그림 동기화 |
| 열린 파일 | 화면 공유 버튼에서 파일을 연 창·탭·화면 선택. 파일 업로드나 공동 편집은 아님 |
| 방장 퇴장 | 남은 참석자에게 방장 권한 자동 이전. 마지막 참석자 퇴장 시 방 종료 |

회의 모드는 회의록 옵션이 꺼져 있어도 한 사람씩 발표합니다. 발표권 부여만으로 마이크를 자동으로 켜지 않습니다. 참석자가 직접 마이크를 켜야 합니다. FREE Talk에서도 화면 공유·화이트보드의 발표자는 방장이 지정합니다.

## 현재 Windows PC에서 실행

`화상회의/RelayServer` 디렉토리에서:

현재 PC에는 상위 `화상회의/.venv`에 패키지와 이 디렉토리의 `models/`에 한국어 모델이 준비되어 있으므로 **`.\run.cmd`**로 바로 실행할 수 있습니다. 또는 `..\.venv\Scripts\python.exe server.py`를 실행하세요. 새 PC에서는 아래 최초 설치 절차를 따르세요.

```powershell
# 최초 설치: Python 3.12가 필요합니다.
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe scripts/download_model.py

# 실행
.\.venv\Scripts\python.exe server.py
```

브라우저에서 **http://localhost:8000**을 엽니다. `run.cmd`로도 실행할 수 있습니다. PowerShell 실행 정책이 허용하는 환경에서는 `run.ps1`도 가능합니다. 이 작업에서 만들어진 `.venv`가 있으면 최초 설치 단계는 생략할 수 있습니다. 모델 다운로드를 생략하면 화상회의·수동 기록은 가능하고 자동 회의록 옵션은 비활성화됩니다.

1. 내 이름을 입력합니다. **Master 인증** 후 직접 만들거나, **새 회의 만들기 → 이름·연락처 입력 → 이메일 인증**으로 승인을 받습니다. 로컬 Master 키는 `python scripts/set_master_key.py`로 먼저 등록합니다.
2. 회의 이름과 방식을 지정합니다. 필요하면 자동 회의록을 켭니다.
3. 방장이 **참석자** 탭의 **초대 링크 복사**로 링크를 공유합니다.
4. 다른 브라우저/PC는 링크를 열고 이름을 확인한 뒤 **회의 참여하기**를 누릅니다. 다른 PC에서는 접속 가능한 HTTPS 주소가 필요하며 localhost 링크는 사용할 수 없습니다.
5. 각자 스피커를 켜야 상대방 음성이 들립니다. 발언자는 마이크를 직접 켭니다.
6. 회의 모드에서는 참석자가 손을 들고 방장이 **발표 지정**을 누릅니다.
7. **회의록** 탭에서 전사를 보고 방장이 확정 결정·실행 항목을 추가합니다.
8. 방장이 자동 기록을 끄고 Whisper 대기 0건을 확인한 뒤 Word·PDF·TXT와 요약 여부를 선택해 **회의록 저장**을 누릅니다. 화면의 민트색 저장 가능 안내를 확인하세요. 서버에는 퇴장 후에도 완료된 기록이 보관됩니다.

로컬 2개 탭 시험은 가능하지만 실제 음성 시험에는 헤드셋 또는 서로 다른 장치를 권장합니다. 공유 화면에는 시스템 소리가 포함되지 않으며 발표자의 마이크 음성을 사용합니다.

## Ubuntu 20.04 직접 설치

운영 배포는 **Python 3.12 + systemd + Nginx**를 사용합니다. [설치·HTTPS·TURN·업데이트·백업 안내](../UBUNTU_DEPLOY.md)를 따르세요.

```bash
sudo bash deploy/native/build-python.sh
sudo bash deploy/native/install.sh
sudo /opt/moa/current/.venv/bin/python /opt/moa/current/scripts/set_master_key.py
```

설정은 `/etc/moa/moa.env`, 회의록은 `/var/lib/moa/meetings.db`, 모델은 `/var/lib/moa/models`에 저장됩니다. 상태는 `sudo systemctl status moa`, 로그는 `sudo journalctl -u moa -f`로 확인합니다. 단일 worker를 유지하세요. `deploy/native/`에 설치 스크립트, systemd 서비스, Nginx 및 환경 파일 예제가 있습니다.


## 회의록과 데이터

- 음성은 서버에서 디코딩·인식하며 외부 AI API로 전송하지 않습니다. 영상·음성 원본 녹화 파일은 저장하지 않습니다.
- 전사와 수동 기록은 SQLite에 저장됩니다. 직접 설치 서비스는 `/var/lib/moa/meetings.db`에 보관합니다.
- 자동 정리는 **발언자별 묶기와 키워드 기반 후보 추출**입니다. 생성형 AI에 의한 의미 요약·교정은 아직 연결하지 않았습니다. 원문을 보존하고 부정문·미합의 내용을 확정 결정으로 자동 승격하지 않습니다.
- 발언자 이름은 로그인 인증된 실명이 아닌 입장 시 입력한 표시 이름입니다.
- 브라우저 화면에는 최근 200개 기록을 표시하고, 내보내기에는 해당 방의 전체 기록을 포함합니다.
- 참가 토큰은 브라우저 메모리에만 두고 퇴장 시 폐기합니다. 방장은 공유 접속 ID와 별도의 참가 토큰으로 권한을 확인합니다.
- 종료된 방에 재입장하는 기능은 없습니다. 기록은 관리자용 스크립트로 복구할 수 있습니다.

```bash
python scripts/export_minutes.py --db data/meetings.db --list
python scripts/export_minutes.py --db data/meetings.db --room-id ROOM_ID --output minutes.md
```

서버 재시작 시 진행 중인 방은 종료되며, 화이트보드는 메모리에만 있습니다. 새 방을 만들면 새 접속 ID가 발급됩니다. 회의록 DB의 백업·보관 기간·삭제 정책은 운영 단계에서 정해야 합니다.

## 구조

```text
app/main.py           HTTP / WebSocket / 방과 WebRTC 연결 관리
server.py             실행 진입점 (수신 주소, 포트, 환경 파일 설정)
app/domain.py         방장·발표권 규칙, SQLite, 회의록 정리
app/media.py          서버 음성 차단, Vosk 실시간 전사
static/               한국어 브라우저 UI (HTML/CSS/JavaScript)
static/media-quality.js 통신 통계 평가와 자동 화질 전환 규칙
scripts/              한국어 모델 설치, 기록 내보내기, 브라우저 검증
tests/                권한·방·기록·실제 WebRTC 미디어 테스트
deploy/native/        Ubuntu 직접 설치, systemd, Nginx 예제
```

각 클라이언트는 서버로 오디오 1개와 영상 1개를 전송하고, 다른 참석자별 수신 연결을 만듭니다. 화면 공유는 카메라 영상 트랙을 교체합니다. Python 서버가 미디어를 실제 중계하므로 클라이언트 간 직접 연결에 의존하지 않습니다. aiortc는 수신 영상을 다시 인코딩하므로 인원이 증가하면 CPU·네트워크 비용이 빠르게 늘어납니다. 대규모 사용은 SFU 전환을 검토해야 합니다.

## 검증

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
# 실제 메일 없이 승인 과정을 검증 (시스템 Chrome 필요):
python scripts/browser_approval_smoke.py
python scripts/browser_master_smoke.py
python scripts/browser_quality_smoke.py
# 아래 명령은 개발용 승인 생략 서버에서만 실행:
# python -c "import uvicorn; from app.main import create_app; uvicorn.run(create_app(db_path='test-results/browser.db', approval_required=False), host='127.0.0.1', port=8000)"
python scripts/browser_smoke.py
```

현재 Windows PC의 기존 환경으로 검증하려면 이 디렉토리에서 `..\.venv\Scripts\python.exe -m pytest -q`를 사용합니다.

자동 테스트는 기본 음소거, 권한 검증, 단일 발표권/자유 발언, 방장 이전, 화이트보드 동기화·검증, 회의록 접근 제한과 저장, 실제 WebRTC 영상/음성 수신 및 발표권 전환 후 음성 차단을 확인합니다. 실제 카메라·마이크 품질, 화면 선택 창과 파일 공유, NAT/TURN 및 Ubuntu 직접 설치 실행은 배포 환경에서 별도 확인해야 합니다.

참고한 공식 문서: [aiortc MediaRelay](https://aiortc.readthedocs.io/en/latest/helpers.html), [FastAPI WebSocket](https://fastapi.tiangolo.com/advanced/websockets/), [Vosk 한국어 모델](https://alphacephei.com/vosk/models).

## 30명 회의와 음성 우선 전송

방장과 관리자를 포함해 최대 30명입니다. 기존 배포 환경에 MAX_PARTICIPANTS=8이 남아 있다면 30으로 바꾸고 서버를 재시작하세요. 브라우저도 새로 고침하세요.

- 수신 영상은 공유 화면, 발표자, 발언 가능한 마이크 사용자 순으로 최대 4개입니다. 나머지 참가자는 이름과 음성 상태로 표시됩니다. 9명부터 카메라 목표는 360p로 제한됩니다.
- 약 3초마다 통신 상태를 확인합니다. 4명 이하는 자동 720p로 시작하며 매우 좋은 상태와 송신 여유 4Mbps 이상이 약 15초 유지되면 1080p를 목표로 합니다. 보통이면 4명 이하는 송신 여유가 충분할 때 모든 영상을 유지하고, 5명 이상은 영상 1개로 줄입니다. 불안정이 2회 지속되거나 매우 불안정하면 카메라와 화면 공유 송수신을 일시 중지합니다. 좋음 이상이 5회 지속될 때마다 1개, 4개 순서로 복구합니다. 영상 중단 중에도 로컬 미리보기와 캡처는 유지됩니다.
- 서버는 상대마다 별도 WebRTC 연결을 사용합니다. 30명일 때 방 하나에 송신 연결 30개와 구독 연결 최대 870개가 필요합니다. 운영 전 실제 서버에서 30명 동시 접속, 발표자 전환, 자유 발언, 망 혼잡과 복구를 시험하고 CPU, 메모리, UDP 포트, 음성 손실률을 확인하세요.
