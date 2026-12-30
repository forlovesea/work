# PCRemoteControl v0.4.8

## 버전별 업데이트 (문서 갱신: 2026-12-27)

클립보드 공유를 사용하려면 **Relay를 먼저 업데이트**하고 HOST와 TARGET 서비스를 모두 v0.4.8로 교체하세요. 구버전과 연결하면 공유가 비활성화됩니다.

원격접속 후 어느 쪽에서든 텍스트를 복사하거나 Win+Shift+S로 캡처한 뒤 반대쪽 앱에서 Ctrl+V를 누르세요. TARGET의 일반 데스크톱에서만 동기화됩니다. 접속 전 내용은 보내지 않습니다. 접속 중 복사한 비밀번호 등 민감한 내용도 붙여넣기 전에 자동 전송되므로 주의하세요.

일반 텍스트는 UTF-8 기준 최대 5 MiB까지 지원합니다. PNG가 5 MiB를 넘으면 가로와 세로를 절반씩 줄여 전송합니다. 파일은 파일 전송 창을 사용하세요.

| 버전 | 주요 업데이트 |
| --- | --- |
| v0.4.8 | HOST와 TARGET 간 텍스트 및 캡처 이미지 자동 동기화 |
| v0.4.7 | HOST 파일 전송 창에서 폴더를 황금색으로 표시 |
| v0.4.6 | HOST 전체화면에서 F12로 TARGET 모니터 선택 (숫자 키 또는 클릭) |
| v0.4.5 | 서비스 비정상 종료 자동 복구 및 작업 루프 응답 감시 추가 |
| v0.4.4 | HOST와 서비스 TARGET 분리, 일반 TARGET 및 Watchdog 제거 |
| v0.4.3 | TLS Relay 화면 원본 해상도 및 JPEG 품질 95 기본 적용, 큰 프레임의 크기 제한 대응 |
| v0.4.2 | TARGET 서비스에 내부망 접속 IP 설정 추가, 기존 기기 키 유지 |
| v0.4.1 | 일반 HOST/TARGET에 내부망 접속 IP 옵션 추가, 기존 Relay 주소로 TLS 인증서 검증 유지 |
| v0.4.0 | 주요 동작 버튼 강조 스타일, 원격 창 크기 조절 커서 표시, HOST·TARGET 관리 창·Watchdog 중복 실행 방지, 서버 연결 중지 후 HOST 종료 처리 보완 |
| v0.3.9 | TARGET 공유 폴더 직접 선택, 서버 등록 정보 복사 후 Relay 등록 안내 |
| v0.3.8 | 화면 감추기 옵션과 구현 제거, 기존 설정 호환, 서비스 TARGET의 잠금/UAC 제어 제한 제거 |
| v0.3.7 | HOST 클립보드로 현재 TARGET 화면 복사, 캡처 키 대상 안내, 파일 전송 비활성화 원인 표시 및 사용 안내 |
| v0.3.6 | HOST ↔ TARGET 전용 공유 폴더 양방향 파일 전송 |
| v0.3.3 | 클라이언트와 TARGET 서비스 관리 창의 트레이 최소화, 화면 수신 상태 표시, 전체화면 안내, 비밀번호 표시 전환, 공통 다크 테마 |
| v0.3.2 | 해당 배포 문서 기준 원본 해상도·JPEG 품질 95 전송, 큰 프레임의 품질·크기 조절 |
| v0.3.1 | 단일 TARGET EXE에서 서비스 설치·설정 저장·시작·중지·제거 및 서버 등록 정보 복사 |
| v0.3.0 | 로그인·잠금 화면용 TARGET 서비스, 기기 키 인증, HOST Ctrl+Alt+Del 전송 |
| v0.2.3 | TLS Relay JPEG 기본 전송, WebRTC 선택 옵션, 연결 단계 진단 |
| v0.2.2 | 모니터 전환 경쟁 조건 수정, WebRTC 캡처·미디어 오류 전달 |


## 실행 및 업데이트

1. 제어받을 PC에서 `release/v0.4.8/PCRemoteControl.Target-v0.4.8.exe`를 관리자 권한으로 실행하고 **설치 / 설정 저장 후 시작**을 누릅니다. 처음 설치하면 [서비스 안내](Service/README.md)에 따라 Relay에 기기를 등록합니다. 기존 서비스 업데이트 시 기기 ID와 키는 유지됩니다.
2. 제어할 PC에서 `release/v0.4.8/PCRemoteControl.Host-v0.4.8.exe`를 실행합니다. **서버 연결**과 이메일 인증 후 목록에서 TARGET을 선택하고 **원격접속**을 누릅니다.
3. 기존 일반 TARGET을 사용했다면 해당 앱과 Watchdog을 종료하고 등록해 둔 자동 실행 항목을 해제하세요. 서비스는 별도의 기기 ID와 공유 폴더를 사용합니다. 기존 서비스 사용자는 이번 분리를 위해 Relay를 변경할 필요가 없습니다.

HOST에는 역할 선택과 `--target` 실행 경로가 없습니다. 서비스에서 지원하는 TLS Relay JPEG를 사용하며 WebRTC 옵션과 FFmpeg 패키지를 제거했습니다. HOST 설정과 로그는 각각 `%LOCALAPPDATA%\PCRemoteControl\settings.json`, `%LOCALAPPDATA%\PCRemoteControl\client.log`에 저장됩니다.

## TARGET 자동 복구

v0.4.8 TARGET 관리 창에서 **설치 / 설정 저장 후 시작**을 눌러 기존 서비스를 업데이트하세요. 관리 창을 닫아도 서비스는 계속 실행됩니다. Windows가 서비스 장애 시 재시작하고 내장 Watchdog이 작업 루프의 응답을 확인합니다. 별도 Watchdog 설치는 필요 없습니다. 정상 중지는 관리 창의 서비스 중지 버튼을 사용하세요.

## 주요 기능

- HOST 왼쪽의 **TARGET 모니터** 목록에서 모니터 1·2·3 등을 선택할 수 있습니다. 처음에는 TARGET의 주 모니터를 표시하며, 선택한 화면을 기준으로 마우스를 제어합니다. 모니터 번호는 Windows 장치 이름의 DISPLAY 번호이며 해상도와 주 화면 여부를 함께 표시합니다.
- 모니터 연결 변경은 약 5초마다 확인하며, 선택한 모니터가 분리되면 주 모니터로 전환합니다. 전환 시 누른 키·마우스를 해제하고 이전 화면을 지웁니다.
- 다중 모니터 전체화면에서는 F12로 선택 창을 열고 목록 앞의 숫자(1~9)를 누르거나 원하는 모니터를 클릭하세요. Esc로 선택만 취소할 수 있습니다. 이때 F12 단독 입력은 TARGET에 전달되지 않습니다.
- HOST 수신 상태에 해상도와 정상 수신 여부를 표시합니다. 검은 화면 감지 시 주황색 표시와 TARGET 잠금·모니터·RDP 상태 확인 안내가 나옵니다. 이 안내만으로 장애 원인을 확정하지 않습니다.
- 전체화면 진입 시 Esc/F11 복귀 안내를 표시하고 3초 후 자동으로 닫습니다.
- 비밀번호 입력란의 눈 모양 버튼으로 표시·숨기기를 전환합니다.
### v0.4.3 원격 화면 화질 개선

TLS Relay JPEG 화면은 기존 가로 1600픽셀·품질 65 대신 **원본 해상도·JPEG 품질 95**를 기본으로 전송합니다. 1080p·4K 화면의 글자와 얇은 선을 축소하지 않고 전달합니다.

JPEG가 5MiB를 넘을 때만 품질을 85, 75 순서로 낮추며, 그래도 크면 해상도를 단계적으로 줄입니다. Base64와 JSON을 포함한 기존 8MiB Relay/서비스 IPC 제한을 유지하므로 서버 업데이트는 필요 없습니다.

### 내부 IP로 Relay 접속

HOST와 서비스 TARGET의 **접속 IP (선택)** 항목으로 TCP 접속 경로를 따로 지정할 수 있습니다.
Relay 서버의 내부 주소가 `10.0.0.3`이고 기존 공인 주소로 TLS 연결이 정상 동작했다면 다음처럼 설정하세요.

| 항목 | 값 |
|---|---|
| Relay 주소 | `61.105.141.21` (또는 기존 인증서와 일치하는 DNS 이름) |
| 포트 | `61000` |
| 접속 IP (선택) | `10.0.0.3` |

실제 TCP 연결은 `10.0.0.3:61000`으로 보내고, TLS 인증서는 기존 Relay 주소로 검증합니다. 인증서 신뢰·유효기간 검사와 비밀번호·이메일 인증은 그대로 적용합니다. 설정은 저장되며 자동 재접속에도 적용됩니다. 외부망에서는 접속 IP를 비워 기존 공인 주소를 사용하세요. 경로 자동 전환은 하지 않습니다.

HOST에서 내부 IP까지 접근 가능한 같은 LAN 또는 VPN 경로가 필요합니다. `10.0.0.3`은 **Relay가 실행되는 서버의 내부 IP**여야 하며, 제어할 TARGET PC의 IP를 입력하는 항목이 아닙니다. Relay는 기본적으로 `0.0.0.0`에서 수신하므로 서버 방화벽에서 내부망의 TCP 61000 접근을 허용하면 됩니다. HOST와 TARGET은 공인/내부 주소가 달라도 같은 Relay 프로세스에 연결되면 됩니다. 이미 공인 주소로 연결된 TARGET 서비스 설정은 바꾸지 않아도 됩니다. v0.4.2부터 TARGET 서비스 관리 UI에도 같은 접속 IP 옵션을 제공합니다. v0.4.1 서비스에는 이 옵션이 없습니다.

서버 연결을 누르기 전에 HOST PowerShell에서 `Test-NetConnection 10.0.0.3 -Port 61000`으로 경로를 확인할 수 있습니다. 이후 이메일 인증 → TARGET 목록 → 원격 화면·입력 순서로 확인하세요.

## Relay 설치 및 운영

Relay는 Python 3.8 이상과 표준 라이브러리를 사용합니다. 공개 DNS 이름에 유효한 TLS 인증서와 키를 준비하고 Ubuntu 서버에서 설치하세요. 다음 예시는 GitHub 저장소에 접근할 수 있는 경우입니다.


```sh
sudo apt-get update
sudo apt-get install -y git python3 ca-certificates
git clone https://github.com/forlovesea/work.git
cd work/PCRemoteControl
sudo sh server/install.sh /path/to/fullchain.pem /path/to/privkey.pem
```

이미 저장소를 복제한 서버라면 저장소 디렉터리에서 다음처럼 업데이트합니다.

```sh
git pull --ff-only origin main
sudo sh server/install.sh /path/to/fullchain.pem /path/to/privkey.pem
```

설치 스크립트는 `pcremote-relay` systemd 서비스를 설치·재시작합니다. TCP 61000이 이미 사용 중이면 설치를 중단합니다. 설치 후 서버 방화벽과 클라우드 보안 그룹에서 TCP 61000을 허용하세요. UFW를 사용하는 경우:

```sh
sudo ufw allow 61000/tcp
```

설치 시 `/etc/pcremote/relay.env`에 `PCREMOTE_PASSWORD`가 없으면 예시용 기본값 `jjh1234`가 생성됩니다. 공개 서버를 운영하기 전에 반드시 강한 비밀번호로 변경하고, HOST와 TARGET에도 같은 값을 입력하세요. 비밀번호를 바꾼 뒤에는 서비스를 재시작합니다.

```sh
sudo nano /etc/pcremote/relay.env
sudo systemctl restart pcremote-relay
```

이메일 인증을 사용하려면 `/etc/pcremote/relay.env`에 STARTTLS를 지원하는 SMTP 계정 정보를 설정하세요. 수신 주소는 `forlovesea@gmail.com`으로 고정되어 있습니다.

```ini
PCREMOTE_PASSWORD=replace-with-a-strong-password
PCREMOTE_SMTP_HOST=smtp.example.com
PCREMOTE_SMTP_PORT=587
PCREMOTE_SMTP_USER=sender@example.com
PCREMOTE_SMTP_PASSWORD=replace-with-smtp-credential
PCREMOTE_SMTP_FROM=sender@example.com
```

`PCREMOTE_SMTP_FROM`은 선택 항목이며 생략하면 SMTP 사용자 주소를 발신 주소로 사용합니다. 환경 파일은 비밀정보이므로 서버에서 권한을 제한하고 저장소에 올리지 마세요. 설정 후 서비스를 재시작하세요. 이메일 요청은 IP별 60초 간격 및 서버 전체 최소 5초 간격으로 제한됩니다.

서비스 상태와 로그:

```sh
sudo systemctl --no-pager --full status pcremote-relay
sudo journalctl -u pcremote-relay -f
```

Relay 업데이트는 저장소에서 `git pull --ff-only origin main`을 실행한 뒤 다음과 같이 적용합니다. Relay 재시작 중 연결된 세션은 종료되며 TARGET은 자동으로 재연결을 시도합니다.

```sh
sudo sh server/install.sh /etc/pcremote/fullchain.pem /etc/pcremote/privkey.pem
```

`NotTimeValid` 오류는 PC의 현재 시간이 인증서 체인의 유효기간과 맞지 않을 때 발생합니다. 먼저 오류가 발생한 Windows PC의 날짜·시간을 동기화하세요. 시간이 정확하다면 Relay 서버 인증서와 중간 인증서의 유효기간을 확인하고 갱신하세요. `install.sh`는 인증서를 `/etc/pcremote/fullchain.pem`과 `/etc/pcremote/privkey.pem`으로 **복사**하므로, 원본 인증서만 갱신하고 서비스를 재시작하면 기존 복사본이 계속 사용됩니다. 갱신된 인증서와 키를 인자로 설치 스크립트를 다시 실행하여 복사본을 교체하고 서비스를 재시작하세요. 클라이언트는 인증서 검증 실패 시 자동 재연결을 중지하고 UTC 시각과 서버 인증서 유효기간을 표시합니다. 조치 후 ‘서버 연결’을 누르세요. 인증서 검증은 계속 적용됩니다.


## 빌드 및 테스트

Windows x64와 .NET 8 SDK를 사용합니다. 기본 빌드는 두 실행 파일과 SHA-256 목록을 `release/v0.4.8/`에 생성합니다.

```powershell
.\build.ps1
# TARGET만 빌드할 경우
.\build-service.ps1

dotnet run --project FrameTests
dotnet run --project ServiceTests
dotnet run --project FileTransferTests
dotnet run --project CertificateTests
python -m unittest discover -s server
```

- HOST에 **전체 캡처 (PrtSc)**, **현재 창 (Alt+PrtSc)**, **캡처 저장 (Win+PrtSc)**, **영역 캡처 (Win+Shift+S)** 버튼을 추가했습니다. TARGET에서 실행되는 키 조합이며 HOST에 파일을 자동 저장하지 않습니다. 키보드가 없는 노트북/PrtSc가 Fn 조합인 노트북에서도 버튼으로 전송할 수 있습니다. PrtSc의 결과와 저장 위치는 TARGET Windows 설정을 따릅니다.
- **재접속 횟수**는 HOST와 서비스 TARGET에 있으며 기본 3회, 범위 0~10회입니다. 0은 재접속 안 함입니다. 양쪽 값이 다르면 낮은 값을 사용합니다. HOST는 서버 연결 시 설정을 저장하고 서비스형은 **설치 / 설정 저장 후 시작**으로 저장합니다.
- 통신 장애 시 기존 키/마우스를 해제하고 입력을 중지합니다. 최초 재시도는 5초 뒤, 이후 시도는 최대 20초 간격으로 진행합니다. 기본 3회는 장애 감지 후 약 65초 이내의 복구 대기 구간입니다. 성공한 원격 페어링만 횟수를 초기화합니다. 수동 종료/취소/프로그램의 정상 종료는 재시도하지 않고 최종 종료합니다. TARGET은 HOST의 재접속을 기다리며 서비스의 Relay 등록 재시도와 세션 복구는 구분됩니다. 세션 종료 후에도 서비스는 다음 접속을 위한 Relay 등록을 계속 유지합니다.
### v0.3.6 — 양방향 파일 업로드 / 다운로드

HOST에서 TARGET에 접속한 뒤 **파일 업로드 / 다운로드**를 누르면 별도 파일 전송 창이 열립니다. TARGET 공유 폴더 목록에서 폴더를 더블클릭해 이동하고 상위 폴더 / 새로고침 / 다음 목록으로 탐색합니다.

- **업로드 · HOST → TARGET**: HOST 파일을 여러 개 선택하면 현재 TARGET 폴더에 순서대로 전송합니다. 동일 이름이 있으면 `(1)`, `(2)` 등을 붙여 기존 파일을 보존합니다.
- **다운로드 · TARGET → HOST**: TARGET 파일을 선택해 HOST 저장 위치를 지정합니다. 여러 파일을 선택하면 저장 폴더를 한 번 선택하며 이름 충돌 시 번호를 붙입니다. 단일 파일의 기존 파일 교체는 저장 대화상자에서 확인한 경우에만 합니다.
- 진행 막대, 처리 바이트/전체 크기, 전송 속도(MB/s), 완료 목록, **전송 취소**를 제공합니다. 창을 닫으면 해당 작업도 취소합니다. 파일 목록은 200개씩 표시합니다.
- 기본 공유 폴더는 서비스 TARGET `%PROGRAMDATA%\PCRemoteControlService\Files`입니다. TARGET에서 **공유 폴더 선택...**으로 다른 폴더를 지정하고 **TARGET 공유 폴더 열기**로 열 수 있습니다. 서비스형은 관리 창에서 폴더를 선택한 뒤 **설치 / 설정 저장 후 시작**을 눌러 적용하세요. 서비스는 LocalSystem으로 실행되며 선택 폴더에 읽기/쓰기 권한이 필요합니다. 선택한 폴더와 그 하위 항목만 노출되며 드라이브 루트는 공유할 수 없습니다.
- 파일당 최대 100GB, 256KB 블록과 최대 4개 요청 파이프라인을 사용합니다. 전체 파일을 메모리에 올리지 않습니다. 파일 전송은 기존 TLS Relay 채널을 이용하므로 추가 포트가 필요하지 않습니다. 전송 중 TARGET 화면 전송 빈도를 최대 약 2fps로 낮춰 대역폭을 분배하며, 디스크 검증/flush 중에도 연결 유지 신호를 보냅니다. 실제 속도는 네트워크·Relay·디스크에 따라 다릅니다.
- 양방향 모두 길이/블록 순서/SHA-256 검증을 수행하고 임시 `.part` 파일을 완전히 기록한 뒤 최종 파일명으로 변경합니다. 디스크 오류, 해시 불일치, 취소, 정상 세션 해제 시 미완료 파일을 정리합니다. 경로 탈출, NTFS 대체 스트림, 심볼릭 링크/정션은 거부합니다.
- **재접속 시 미완료 파일을 자동 이어받지는 않습니다.** 파일 전송은 중단되고 새 세션에서 다시 선택해 전송해야 합니다. 완료 응답 직전에 연결이 끊기거나 취소한 경우 파일은 이미 정상 저장되었을 수 있으므로 TARGET 목록/저장 폴더를 확인하세요. 프로세스 강제 종료·전원 손실 시 `.pcremote-<ID>.part` 임시 파일이 남을 수 있으며 완료 파일로 취급하지 않습니다. 폴더 자체의 재귀 전송, ACL/수정 시각 보존은 지원하지 않습니다.
- **HOST/TARGET v0.3.6 이상과 파일 전송을 지원하는 `relay.py`를 함께 적용해야 합니다.** 양쪽 지원이 확인될 때만 파일 버튼을 활성화합니다. 파일 메시지는 현재 인증된 원격접속 쌍에만 전달하며, 재접속 전 세션의 늦은 메시지는 무시합니다. 운영 Relay는 이 로컬 빌드로 자동 업데이트되지 않습니다.

검증: `dotnet run --project FileTransferTests`에서 다중 블록 업로드/다운로드, 동명 파일 보존, 빈 파일, 양방향 변조 검출, 취소, 세션 단절, 경로 검증, 목록 페이지 처리를 확인했습니다. Relay 테스트 32개와 기존 화면/서비스 테스트도 통과했습니다. 전송 창의 기본/최소 크기 렌더링을 확인했습니다. 실제 두 PC 간 장시간·대용량·저속망 성능 및 운영 서비스 환경은 별도 현장 검증 대상입니다.

### v0.3.7 — HOST 화면 복사 및 전송 안내

- **HOST로 화면 복사**는 현재 HOST에 표시 중인 TARGET 모니터 프레임을 HOST 클립보드에 복사합니다. PrtSc나 Fn 입력에 의존하지 않으며, 원격으로 표시된 프레임의 해상도와 스트림 화질이 적용됩니다.
- 기존 캡처 키 버튼은 여전히 키 입력을 TARGET으로 보냅니다. 노트북의 Fn은 보통 펌웨어가 처리하는 하드웨어 키라 Windows `SendInput`으로 일반화해 전송할 수 없습니다. 따라서 해당 키 조합이 TARGET에서 캡처하더라도 TARGET 클립보드 내용이 HOST로 자동 공유되지는 않습니다.
- 파일 전송은 HOST가 TARGET에 원격접속한 뒤에 사용할 수 있습니다. 업로드는 HOST에서 파일을 선택해 TARGET 전용 공유 폴더로 보내고, 다운로드는 TARGET 목록에서 파일을 선택해 HOST 저장 위치를 정합니다.
- 파일 버튼이 비활성화되면 HOST/TARGET가 파일 전송 프로토콜을 협상하지 못한 상태입니다. 양쪽 앱과 파일 전송을 지원하는 Relay를 함께 업데이트하고 Relay를 재시작하세요. 양쪽 앱은 v0.3.6 이상, Relay는 `chunks-v1` 지원 버전이어야 합니다.
