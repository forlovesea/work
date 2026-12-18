# PCRemoteControl v0.4.1

## 버전별 업데이트 (문서 갱신: 2026-12-12)

현재 소스와 빌드 스크립트의 버전은 **v0.4.1**입니다. 날짜는 문서 확인일이며 배포일을 의미하지 않습니다.

| 버전 | 주요 업데이트 |
| --- | --- |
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

### v0.3.3 사용 기능

- 클라이언트와 TARGET 관리 창을 처음 최소화할 때 트레이 이동 여부를 선택합니다. 선택은 프로그램 종료까지 유지되며 트레이의 **창 열기** 또는 더블클릭으로 복원합니다. TARGET 관리 창을 종료해도 서비스는 계속 실행됩니다.
- HOST 수신 상태에 해상도와 정상 수신 여부를 표시합니다. 검은 화면 감지 시 주황색 표시와 TARGET 잠금·모니터·RDP 상태 확인 안내가 나옵니다. 이 안내만으로 장애 원인을 확정하지 않습니다.
- 전체화면 진입 시 Esc/F11 복귀 안내를 표시하고 3초 후 자동으로 닫습니다.
- 비밀번호 입력란의 눈 모양 버튼으로 표시·숨기기를 전환합니다.
- 공통 다크 테마를 적용합니다.

### 최신 실행 및 업데이트

- HOST / 일반 TARGET: `release/v0.4.1/PCRemoteControl-v0.4.1.exe`
- 서비스 TARGET: `release/v0.4.1/PCRemoteControl.Target-v0.4.1.exe`
- 일반 TARGET 감시: `release/v0.4.1/PCRemoteControl.Watchdog-v0.4.1.exe`
- TARGET 서비스만 빌드: `.\build-service.ps1`
- 전체 빌드: `.\build.ps1 -IncludeWatchdog -IncludeService`

서비스 TARGET은 새 EXE를 실행하고 **설치 / 설정 저장 후 시작**으로 갱신합니다. 기존 기기 ID와 키는 유지하며 최초 설치 시에는 관리자 권한과 Relay 기기 등록이 필요합니다. 원격 크기 조절 커서 표시에는 HOST와 TARGET 서비스 모두 v0.4.0을 사용하세요. 상세 절차와 인수 시험은 [서비스 안내](Service/README.md)를 따릅니다.

### v0.4.0 원격 창 크기 조절 커서

- TARGET의 Windows 크기 조절 커서(가로·세로·대각선)를 HOST 화면에 표시합니다. Relay 서버 프로토콜이나 코드 업데이트는 필요하지 않습니다.
- HOST 원격 화면에서 `Ctrl+마우스 휠`로 포인터 기준 확대/축소하고 `Ctrl+0`으로 원래 크기로 돌아올 수 있습니다. 확대 중에도 입력 위치를 확대 비율에 맞춰 변환합니다.
- 배포 테스트는 HOST 클라이언트와 TARGET 서비스를 모두 v0.4.0으로 갱신한 뒤 진행하세요.
- 서버 연결을 중지한 상태에서도 HOST 창 닫기가 정상적으로 완료되도록 종료 처리를 보완했습니다.

현재 버전의 변경 및 검증 내용은 아래 버전별 기록을 참고하세요. v0.3.2 설명은 해당 배포 문서의 기록이며 현재 버전의 화질 보장을 뜻하지 않습니다. 아래 v0.3.0 이하의 경로와 제한은 해당 버전 당시의 기록입니다.

### v0.3.9 공유 폴더와 Relay 등록 안내

- 일반 TARGET과 서비스형 TARGET에서 HOST와 공유할 폴더를 직접 선택할 수 있습니다. 서비스형은 **설치 / 설정 저장 후 시작**으로 선택을 적용하며 LocalSystem 계정의 읽기/쓰기 권한이 필요합니다.
- **서버 등록 정보 복사**는 JSON을 클립보드에 복사하고 Relay 서버의 키 파일 편집 및 `sudo systemctl restart pcremote-relay` 절차를 안내합니다.
- 드라이브 루트와 앱 설정·서비스 데이터 폴더를 포함하는 경로는 공유할 수 없습니다.

## v0.3.0 로그인·잠금 화면용 설치형 TARGET 서비스 (2026-11-29)

별도 LocalSystem 서비스, 활성 콘솔 세션의 화면/입력 작업 프로세스, HOST의 Ctrl+Alt+Del 버튼을 추가했습니다. 기존 일반 TARGET EXE는 잠금 화면 제어를 지원하지 않습니다. 새 기능은 **관리자 서비스 설치 + Relay 업데이트/기기 키 등록 + v0.3.0 HOST**가 모두 필요합니다. HOST의 비밀번호·이메일 인증은 유지하고, 서비스 TARGET만 사전 등록한 기기 키로 로그인 전 연결을 유지합니다.

설치, 서버 등록, 제거 및 인수 시험은 [서비스 안내](Service/README.md)를 따르세요. 실제 임시 LocalSystem 서비스로 Winlogon 데스크톱 캡처(1600×900)와 모니터 2개 인식에 성공했습니다. 실제 로그인 입력·로그아웃·재부팅 후 재접속 시험은 남아 있습니다. 전체 인수 시험 없이 운영 완료로 간주하지 마세요.

```powershell
dotnet run --project ServiceTests/ServiceTests.csproj -c Release
.\build.ps1 -IncludeWatchdog -IncludeService
```

배포 파일은 `release/v0.3.0/`에 생성됩니다. 아래 버전 기록의 경로·기능 제한은 해당 이전 버전에 대한 설명입니다.

## v0.2.3 외부망 접속 개선 (2026-11-29)

- 화면 전송 기본값을 TLS Relay JPEG로 변경했습니다. TARGET 목록이 보이지만 WebRTC 경로가 연결되지 않는 외부망에서도 기존 TLS 연결로 화면을 받습니다. 서버 프로토콜 변경이나 TURN 추가 설정 없이 사용할 수 있습니다.
- `WebRTC 고속 화면 (사내망/TURN 설정 시)`를 양쪽 PC에서 선택하면 기존 VP8 전송을 사용합니다. 한쪽이라도 해제하면 Relay가 JPEG로 협상합니다. 선택은 저장되며 서버 연결을 중지한 상태에서 변경할 수 있습니다. 기존 설정 파일에 선택값이 없으면 TLS Relay가 기본입니다.
- HOST와 TARGET에는 `release/v0.2.3/PCRemoteControl-v0.2.3.exe`를 사용하세요. 현재 저장소의 Relay는 그대로 사용할 수 있습니다. 기존 v0.2.2 TARGET에도 새 HOST의 TLS Relay 선택이 적용됩니다.
- TLS Relay는 프레임 간 최소 150ms 대기와 JPEG 전송으로 WebRTC보다 부드러움이 낮고 서버 대역폭을 더 사용합니다. WebRTC 실패 시 자동 전환하는 기능은 없으며, 옵션을 해제한 뒤 서버에 재연결해야 합니다.
- TCP 접속, TLS 검증, 인증 완료 단계를 로그에서 구분합니다. WebRTC 화면 수신 시간 초과에는 TLS Relay로 재접속하는 방법을 표시합니다. 듀얼 모니터 선택과 좌표 처리는 유지됩니다.

### 이번 장애 분석과 확인 방법

사용자는 집에서 TARGET 목록은 보이지만 화면 연결이 실패했다고 보고했습니다. 이는 HOST의 Relay 접속·인증 성공을 의미하며, 화면 경로나 TARGET 캡처 실패를 우선 확인해야 합니다. 기존 코드가 WebRTC를 자동 선택하지만 실패 시 Relay로 전환하지 않는 점을 확인했습니다. 다만 이번 실패 시점의 양쪽 로그가 없어 NAT/방화벽 문제로 확정하지는 않았습니다.

현재 PC의 기존 로그에는 11월 16일 인증서 유효기간 오류, 11월 18일 TARGET 잠금/보안 화면 캡처 실패, 11월 19일 TLS Relay 화면 수신 성공이 있습니다. 이는 이번 외부 접속 실패를 직접 재현한 기록이 아닙니다. 모니터가 두 개라는 사실만으로 실패 원인을 설명할 수 없습니다.

1. 양쪽 PC에서 새 EXE로 실행하고 `WebRTC 고속 화면`을 해제한 상태로 서버 연결과 이메일 인증을 마칩니다.
2. 사내 TARGET의 Windows 잠금/UAC 보안 화면을 해제한 뒤 집 HOST에서 원격접속합니다. 화면 수신과 모니터 1·2 전환을 확인합니다.
3. 여전히 실패하면 양쪽 `%LOCALAPPDATA%\PCRemoteControl\client.log`의 같은 시각 기록을 확인합니다. `capture-error`는 TARGET 캡처 문제, `certificate`는 인증서 문제, `connection-stage`는 서버 연결 진행 단계입니다. 잠금 화면 원격 해제는 지원하지 않습니다.

아래 v0.2.2 설명은 이전 버전 기록이며, 기본 전송 방식과 실행 파일 경로는 위 v0.2.3 안내가 우선합니다.

## v0.2.2 수정 내용 (2026-11-19)

- 모니터 전환 중 먼저 도착한 주기적 목록을 선택 완료 응답으로 처리하던 경쟁 조건을 수정했습니다. 요청한 화면이 확인될 때까지 이전 화면 표시와 입력을 차단하고, 요청한 모니터가 분리된 경우에는 주 모니터 대체 응답을 허용합니다.
- WebRTC 전송 중에도 캡처 실패 및 TARGET 미디어 초기화·연결 오류를 TLS 제어 채널로 HOST에 알립니다. 잠금 화면이나 FFmpeg 문제를 HOST에서 단순 화면 수신 시간 초과로만 보던 상황을 보완했습니다.
- HOST와 TARGET을 모두 새 실행 파일로 교체하세요. 서버 프로토콜 변경은 없습니다. 이번 빌드는 로컬 `release/v0.2.2/`에 생성하며 GitHub에는 게시하지 않았습니다.

분석한 기존 로컬 로그에는 11월 16일 인증서 유효기간 오류, 11월 18일 TARGET 잠금·보안 데스크톱 캡처 실패가 있습니다. 11월 19일 13:42에는 HOST 화면 수신 성공이 기록돼 있습니다. 모니터 기능만을 전체 장애의 단일 원인으로 확정할 수는 없습니다. 인증서 오류가 다시 나오면 아래 인증서 교체 안내를 따르고, TARGET 잠금·UAC 화면은 해당 PC에서 해제해야 합니다.

Windows 10/11 PC 간 화면 보기와 키보드·마우스 제어를 위한 원격제어 프로그램입니다. 하나의 클라이언트에서 HOST 또는 TARGET 역할을 선택합니다.

## 주요 기능

- HOST 왼쪽의 **TARGET 모니터** 목록에서 모니터 1·2·3 등을 선택할 수 있습니다. 처음에는 TARGET의 주 모니터를 표시하며, 선택한 화면을 기준으로 마우스를 제어합니다. 모니터 번호는 Windows 장치 이름의 DISPLAY 번호이며 해상도와 주 화면 여부를 함께 표시합니다.
- 모니터 연결 변경은 약 5초마다 확인하며, 선택한 모니터가 분리되면 주 모니터로 전환합니다. 전환 시 누른 키·마우스를 해제하고 이전 화면을 지웁니다. WebRTC 모드에서는 새 화면의 해상도에 맞춰 미디어 연결을 다시 맺으므로 잠시 대기할 수 있습니다. 전체 화면에서는 F11로 돌아온 뒤 모니터를 선택하세요.
- 다중 모니터 기능은 HOST와 TARGET 모두 `release/v0.2.2/PCRemoteControl-v0.2.2.exe`로 교체해야 합니다. Relay 서버 변경은 필요 없습니다. 구버전 TARGET 연결 시 모니터 선택은 비활성화되고 기존 주 화면 보기가 유지됩니다.

- Relay가 양쪽 클라이언트의 `webrtc-v1` 지원을 확인한 경우 화면을 WebRTC VP8로 전송합니다. 전송 방식 협상이 없는 구버전 Relay에서는 JPEG 화면을 기존 TLS/TCP 연결로 전송하므로 서버 교체 없이 사용할 수 있습니다. 인증·입력 명령은 두 모드 모두 TLS/TCP로 처리합니다.
- TLS Relay 호환 모드에서는 캡처·전송 완료 후 150ms 간격을 두며, WebRTC보다 프레임률이 낮고 Relay 대역폭을 사용합니다. HOST와 TARGET 모두 수정된 실행 파일로 교체하세요. WebRTC 연결 실패 시의 자동 전환 기능은 아닙니다.
- 화면 미디어는 ICE 연결과 DTLS-SRTP로 보호됩니다. NAT/방화벽 환경에 따라 STUN만으로 연결되지 않을 수 있으며, 이 경우 TURN 서버를 설정해야 합니다.
- 선택한 모니터를 최대 가로 1600px로 축소하고 약 20fps를 목표로 캡처합니다. 실제 프레임률은 캡처, 인코딩, 네트워크 상태에 따라 달라집니다.
- 원격 마우스 이동·버튼·휠, 키보드 입력, 전체 화면(F11)을 지원합니다. 오디오, 파일 전송, 클립보드는 지원하지 않습니다.
- WebRTC 미디어 인코딩·디코딩에 필요한 FFmpeg 8.1 Shared 네이티브 라이브러리를 Windows x64 클라이언트 EXE에 포함합니다. 별도 FFmpeg 설치는 필요하지 않습니다.

## 연결 및 인증

```text
HOST ── TLS/TCP ── Relay ── TLS/TCP ── TARGET
HOST ═══════ WebRTC VP8 미디어 경로 ═══════ TARGET
```

1. HOST와 TARGET은 Relay에 연결합니다. 비밀번호 인증 후 서버에 고정된 이메일 주소로 전송된 6자리 코드를 입력해야 연결이 완료됩니다.
2. HOST에서 온라인 TARGET을 선택하고 **원격접속**을 누릅니다. TARGET 화면에 접속 상태가 표시되며 별도의 세션별 승인 대화상자는 없습니다.
3. HOST 화면을 클릭하면 원격 입력이 활성화됩니다. TARGET에서 연결을 중지하거나 종료하면 화면 공유와 제어가 끝납니다.

이메일 코드는 `forlovesea@gmail.com`으로 발송되며 5분 동안 유효하고 한 번만 사용할 수 있습니다. 서버에 SMTP를 설정하지 않았거나 발송에 실패하면 연결이 허용되지 않습니다. 자동 재연결 시에도 새 이메일 인증이 필요합니다.

## Windows 클라이언트 실행

1. [PCRemoteControl-v0.2.2.exe](release/v0.2.2/PCRemoteControl-v0.2.2.exe)를 실행하고 Relay 주소, 포트, 비밀번호를 설정합니다. TARGET에는 표시할 PC 이름도 지정합니다.
2. 두 PC에서 **서버 연결**을 누르고 각각 이메일 인증을 완료합니다.
3. HOST의 TARGET 목록에서 대상 PC를 골라 **원격접속**을 누릅니다.

기본 Relay 주소는 `61.105.141.21`, 포트는 `61000`입니다. 실제 서버 인증서에 포함된 DNS 이름을 사용하세요. IP 주소로 직접 연결하려면 서버 인증서에 해당 IP SAN이 있어야 합니다. TLS 인증서 검증을 끄는 옵션은 없습니다.

### 내부 IP로 Relay 접속

일반 HOST/TARGET 앱의 **접속 IP (선택)** 항목으로 TCP 접속 경로를 따로 지정할 수 있습니다.
Relay 서버의 내부 주소가 `10.0.0.3`이고 기존 공인 주소로 TLS 연결이 정상 동작했다면 다음처럼 설정하세요.

| 항목 | 값 |
|---|---|
| Relay 주소 | `61.105.141.21` (또는 기존 인증서와 일치하는 DNS 이름) |
| 포트 | `61000` |
| 접속 IP (선택) | `10.0.0.3` |

실제 TCP 연결은 `10.0.0.3:61000`으로 보내고, TLS 인증서는 기존 Relay 주소로 검증합니다. 인증서 신뢰·유효기간 검사와 비밀번호·이메일 인증은 그대로 적용합니다. 설정은 저장되며 자동 재접속에도 적용됩니다. 외부망에서는 접속 IP를 비워 기존 공인 주소를 사용하세요. 경로 자동 전환은 하지 않습니다.

HOST에서 내부 IP까지 접근 가능한 같은 LAN 또는 VPN 경로가 필요합니다. `10.0.0.3`은 **Relay가 실행되는 서버의 내부 IP**여야 하며, 제어할 TARGET PC의 IP를 입력하는 항목이 아닙니다. Relay는 기본적으로 `0.0.0.0`에서 수신하므로 서버 방화벽에서 내부망의 TCP 61000 접근을 허용하면 됩니다. HOST와 TARGET은 공인/내부 주소가 달라도 같은 Relay 프로세스에 연결되면 됩니다. 이미 공인 주소로 연결된 TARGET 서비스 설정은 바꾸지 않아도 됩니다. 이 접속 IP UI는 일반 앱에 추가되었으며 서비스 관리 UI에는 적용되지 않습니다.

서버 연결을 누르기 전에 HOST PowerShell에서 `Test-NetConnection 10.0.0.3 -Port 61000`으로 경로를 확인할 수 있습니다. 이후 이메일 인증 → TARGET 목록 → 원격 화면·입력 순서로 확인하세요.

TARGET 역할만 실행하려면 다음 인수를 사용할 수 있습니다.

```powershell
.\PCRemoteControl-v0.2.2.exe --target
```

설정과 기기 ID는 `%LOCALAPPDATA%\PCRemoteControl\settings.json`에 저장됩니다. TARGET 비밀번호는 자동 복구용으로 `%LOCALAPPDATA%\PCRemoteControl\target-password.bin`에 Windows DPAPI로 암호화해 저장합니다. 클라이언트 로그는 `%LOCALAPPDATA%\PCRemoteControl\client.log`에 기록되며 크기가 512000바이트를 넘으면 `.old` 파일로 회전합니다. 비밀번호, 인증 코드, 화면 내용은 로그에 기록하지 않습니다.

클라이언트는 로그인된 Windows 데스크톱에서 실행해야 합니다. Windows 잠금·로그인 화면, UAC 보안 데스크톱, Ctrl+Alt+Del 및 일반 권한으로 실행한 TARGET에서의 관리자 권한 앱 제어는 지원하지 않습니다.

## STUN/TURN 설정

기본 ICE 설정은 Cloudflare STUN입니다. TURN이 필요한 네트워크에서는 HOST와 TARGET 양쪽 Windows 사용자 환경에 `PCREMOTE_ICE_SERVERS`를 설정하고 앱을 다시 실행하세요. TURN 주소와 자격 증명은 TURN 운영자가 제공한 값을 사용합니다.

```powershell
[Environment]::SetEnvironmentVariable(
  "PCREMOTE_ICE_SERVERS",
  '[{"urls":"stun:stun.cloudflare.com:3478"},{"urls":"turn:turn.example.com:3478?transport=udp","username":"<user>","credential":"<credential>"}]',
  "User")
```

값은 JSON 배열이며 각 항목은 `urls`를 포함하고, TURN 인증이 필요한 경우 `username`과 `credential`을 함께 포함해야 합니다. 최대 16개 서버를 지정할 수 있습니다. 실제 자격 증명을 소스 코드나 로그에 기록하지 마세요. TURN을 이용하면 미디어 패킷이 TURN 사업자를 통과하지만 DTLS-SRTP로 암호화됩니다.

## Relay 설치 및 운영

Relay는 Python 3.8 이상과 표준 라이브러리를 사용합니다. 공개 DNS 이름에 유효한 TLS 인증서와 키를 준비하고 Ubuntu 서버에서 설치하세요. 다음 예시는 GitHub 저장소에 접근할 수 있는 경우입니다.

v0.2.0 클라이언트에는 WebRTC `offer`/`answer`/ICE 신호를 중계하는 Relay가 필요합니다. 이전 Relay는 연결 페어링까지는 되지만 첫 `rtc` 메시지를 처리하지 못해 연결을 닫을 수 있으며, HOST에는 `Unable to read beyond the end of the stream`으로 표시됩니다. 기존 서버도 저장소의 최신 코드를 받은 뒤 설치 스크립트를 다시 실행해 Relay를 업데이트하세요.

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

TLS 인증서가 갱신된 뒤에도 Relay 서비스를 재시작해야 새 인증서를 사용합니다. NAT 환경에서 미디어 연결이 안 되면 별도 TURN 서비스를 구성하고 위의 ICE 설정을 양쪽 PC에 적용하세요. Relay 포트 개방만으로 모든 WebRTC 미디어 경로가 보장되는 것은 아닙니다.

`NotTimeValid` 오류는 PC의 현재 시간이 인증서 체인의 유효기간과 맞지 않을 때 발생합니다. 먼저 오류가 발생한 Windows PC의 날짜·시간을 동기화하세요. 시간이 정확하다면 Relay 서버 인증서와 중간 인증서의 유효기간을 확인하고 갱신하세요. `install.sh`는 인증서를 `/etc/pcremote/fullchain.pem`과 `/etc/pcremote/privkey.pem`으로 **복사**하므로, 원본 인증서만 갱신하고 서비스를 재시작하면 기존 복사본이 계속 사용됩니다. 갱신된 인증서와 키를 인자로 설치 스크립트를 다시 실행하여 복사본을 교체하고 서비스를 재시작하세요. 클라이언트는 인증서 검증 실패 시 자동 재연결을 중지하고 UTC 시각과 서버 인증서 유효기간을 표시합니다. 조치 후 ‘서버 연결’을 누르세요. 인증서 검증은 계속 적용됩니다.

## TARGET 자동 복구 (선택)

`build.ps1 -IncludeWatchdog`로 Watchdog를 함께 빌드할 수 있습니다. 생성된 `PCRemoteControl.Watchdog-v0.2.2.exe`를 클라이언트와 같은 폴더에 두고 실행하세요. Watchdog는 TARGET만 감시하며 HOST는 감시하지 않습니다.

- 비정상 종료 시 TARGET을 다시 실행하고 Relay 재연결을 시도합니다. 인증이 다시 필요하면 이메일 코드를 입력해야 합니다.
- TARGET에서 **연결 중지**를 누르면 자동 복구를 멈춥니다. 정상 종료한 TARGET은 자동으로 다시 실행하지 않습니다.
- Watchdog는 이미 수동 실행 중인 TARGET을 인계받지 않습니다. TARGET 비밀번호는 현재 Windows 사용자 계정에 종속된 DPAPI로 암호화 저장됩니다.
- Watchdog 자체의 장애, Windows 로그아웃·재부팅, 절전 또는 전원 꺼짐은 복구하지 않습니다. 로그인 시 자동 실행은 사용자가 별도로 설정해야 합니다.

## 빌드 및 테스트

필요한 도구: .NET 8 SDK, Windows x64 빌드 환경, 빌드 시 FFmpeg 패키지를 내려받을 인터넷 연결, Relay 테스트용 Python 3.8 이상.

```powershell
dotnet build .\Client\PCRemoteControl.csproj -c Release
dotnet run --project .\FrameTests\FrameTests.csproj -c Release
dotnet run --project .\RecoveryTests\RecoveryTests.csproj -c Release
python -m unittest discover -s server -v
.\build.ps1
```

배포 EXE와 SHA-256 목록은 `release/v0.2.2/`에 생성됩니다. 빌드 스크립트는 FFmpeg-Builds의 Windows x64 LGPL Shared 8.1 패키지를 내려받고 고정된 SHA-256을 확인한 뒤, 필요한 네이티브 라이브러리를 단일 EXE에 포함합니다. 실행 시 .NET이 네이티브 라이브러리를 사용자 임시 폴더에 풀어 사용합니다. 배포 시 `FFmpeg-LICENSE.txt`, `GPL-LICENSE.txt`, `FFmpeg-NOTICE.txt`도 EXE와 함께 제공하세요. Watchdog 포함 빌드:

```powershell
.\build.ps1 -IncludeWatchdog
```

릴리스 의존성의 라이선스 조건도 확인하세요. SIPSorcery에는 추가 사용 제한이 명시되어 있고, SIPSorceryMedia.FFmpeg는 LGPL-2.1-only 라이선스를 사용합니다. 포함된 FFmpeg 라이브러리는 LGPL Shared 빌드이며 라이선스와 소스 안내는 배포 폴더의 `FFmpeg-LICENSE.txt`, `GPL-LICENSE.txt`, `FFmpeg-NOTICE.txt`에 있습니다. FFmpeg 및 빌드 스크립트의 소스는 [FFmpeg](https://ffmpeg.org/)와 [FFmpeg-Builds](https://github.com/FFmpeg-Builds/FFmpeg-Builds)에서 확인할 수 있습니다.

## 검증 범위와 제한

자동 테스트는 화면 프레임 변환, 클라이언트 복구 정책, Relay 인증 및 메시지 처리, WebRTC signaling 전달 등을 검증합니다. 실제 두 PC 간 연결, 다양한 NAT 조합, TURN 서비스, FFmpeg 인코딩·디코딩을 포함한 운영 환경 검증은 배포 환경에서 별도로 수행해야 합니다.

### v0.2.2 검증 결과

클라이언트와 Watchdog 단일 EXE 빌드 성공. 화면·모니터 테스트 39개, 복구 테스트 7개, 인증서 거부 테스트 2개, Relay 테스트 19개 통과. 인증서 테스트는 제한된 실행 환경의 키 저장소 접근 오류로 일반 실행 환경에서 재검증했습니다. SHA-256 목록과 FFmpeg 라이선스 파일을 배포 폴더에 포함했습니다. 실제 두 PC 및 물리적 다중 모니터에서의 전환·입력 검증, 운영 서버 인증서 변경은 이번 작업에서 수행하지 않았습니다.


### v0.3.4 — TARGET 모니터 화면 감추기

- 일반 TARGET 및 서비스 관리 창에 **HOST 접속 중 TARGET 모니터 화면 감추기** 옵션을 추가했습니다. 새 설치와 옵션이 없는 기존 설정 모두 기본값은 켜짐입니다.
- 일반 TARGET은 서버 연결 전에 옵션을 선택하면 연결 시 저장됩니다. 서비스형은 옵션 선택 후 **설치 / 설정 저장 후 시작**을 눌러 적용합니다. HOST에서 이 옵션을 해제할 수 없습니다.
- HOST 접속 시 모든 로컬 모니터를 검게 덮고, HOST에는 원래 화면을 전송합니다. 접속 종료·연결 손실·프로그램 종료 시 가림 창을 제거합니다. 프로세스 강제 종료 시에도 Windows가 해당 창을 제거합니다.
- Windows 10 2004 이상 및 DWM이 필요합니다. 화면 가림 초기화 실패 시 일반 TARGET은 접속을 종료하고 서비스형은 캡처/입력을 차단하여 오류를 전송합니다.
- **소프트웨어 가림 기능이며 물리 모니터 전원 차단이나 보안 드라이버가 아닙니다.** 로컬 사용자의 시스템 조작, 다른 최상위 창, 화면 구성 변경 순간까지 완전한 기밀성을 보장하지 않습니다. 잠금·로그인·UAC 화면 자체는 가리지 못합니다. 옵션이 켜진 동안 해당 화면의 캡처와 원격 입력 및 Ctrl+Alt+Del은 차단됩니다. 해당 화면 제어가 필요하면 TARGET에서 감추기를 해제하고 다시 연결/설정 저장해야 합니다.
- 구현 근거: [Microsoft SetWindowDisplayAffinity](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-setwindowdisplayaffinity)의 `WDA_EXCLUDEFROMCAPTURE`.

검증: `dotnet run --project ServiceTests -- --no-ui`, `dotnet run --project FrameTests`. 화면 감추기 기능과 실제 모니터를 가리는 전용 테스트는 v0.3.8에서 제거했습니다.
실제 두 PC에서 다중 모니터, 화면 재연결, 네트워크 단절, 잠금/UAC 전환도 배포 환경에 맞게 확인해야 합니다.


### v0.3.5 — 종료 시 잠금 / 캡처 키 / 재접속

- 일반 TARGET과 서비스형 TARGET 모두 원격접속의 최종 종료 시 Windows 잠금을 요청합니다. Windows 세션 잠금 상태를 확인한 뒤 화면 가림을 해제합니다. 이미 잠겨 있으면 그대로 유지합니다. 잠금 실패는 로그에 남기며 정상 종료 경로에서는 가림을 유지하고 다시 요청합니다. 프로세스 강제 종료/시스템 장애까지 보장하는 기능은 아닙니다.
- HOST에 **전체 캡처 (PrtSc)**, **현재 창 (Alt+PrtSc)**, **캡처 저장 (Win+PrtSc)**, **영역 캡처 (Win+Shift+S)** 버튼을 추가했습니다. TARGET에서 실행되는 키 조합이며 HOST에 파일을 자동 저장하지 않습니다. 키보드가 없는 노트북/PrtSc가 Fn 조합인 노트북에서도 버튼으로 전송할 수 있습니다. PrtSc의 결과와 저장 위치는 TARGET Windows 설정을 따릅니다.
- **재접속 횟수**는 HOST/일반 TARGET/서비스형 TARGET에 있으며 기본 3회, 범위 0~10회입니다. 0은 재접속 안 함입니다. 양쪽 값이 다르면 낮은 값을 사용합니다. 일반 클라이언트는 서버 연결 시 설정을 저장하고 서비스형은 **설치 / 설정 저장 후 시작**으로 저장합니다.
- 통신 장애 시 기존 키/마우스를 해제하고 입력을 중지하며 TARGET 가림을 유지합니다. 최초 재시도는 5초 뒤, 이후 시도는 최대 20초 간격으로 진행합니다. 기본 3회는 장애 감지 후 약 65초 이내의 복구 대기 구간입니다. 성공한 원격 페어링만 횟수를 초기화합니다. 수동 종료/취소/프로그램의 정상 종료는 재시도하지 않고 최종 종료합니다. TARGET은 HOST의 재접속을 기다리며 서비스의 Relay 등록 재시도와 세션 복구는 구분됩니다. 세션 종료 후에도 서비스는 다음 접속을 위한 Relay 등록을 계속 유지합니다.
- **HOST, TARGET 실행 파일과 server/relay.py를 함께 업데이트해야 합니다.** 기존 Relay는 종료 이유/인증 복구를 제공하지 않아 새 자동 재접속을 보장하지 않습니다. 이 배포는 운영 Relay에 자동 적용되지 않습니다.
- 이메일 인증을 마친 일반 클라이언트만 TLS 연결에서 메모리 전용 복구 토큰을 받습니다. 토큰은 역할/기기 ID에 묶이고 비밀번호도 다시 검사합니다. 연결 중 갱신되며 마지막 갱신 후 5분에 만료됩니다. 디스크에는 저장하지 않습니다. 인증/인증서 오류나 Relay 재시작으로 토큰이 무효화되면 사용자가 새로 인증해야 합니다. 서비스형의 기기 키 검증은 그대로 유지합니다.
- 감추기 옵션을 켠 경우 Windows 잠금 화면은 원격 제어할 수 없으므로 최종 종료 후 새 작업을 시작하려면 TARGET을 로컬에서 잠금 해제하거나 서비스 설정에서 감추기를 해제해야 합니다.

검증: FrameTests의 재접속/종료 상태 테스트(잠금 호출 대체), ServiceTests의 재시도 예산·캡처 키 순서/실패 정리·설정 테스트, Relay 소켓 복구/재페어링·토큰 제약·명시적 종료 테스트, 인증서 거부 테스트. 실제 Windows 잠금 실행과 두 PC 사이의 장애 복구/OS 캡처 결과는 현장 확인이 필요합니다. Windows 잠금 상태 조회는 실제 OS에서 확인했습니다.
잠금 확인 근거: [LockWorkStation](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-lockworkstation), [WTS session flags](https://learn.microsoft.com/en-us/windows/win32/api/wtsapi32/ns-wtsapi32-wtsinfoex_level1_w).


### v0.3.6 — 양방향 파일 업로드 / 다운로드

HOST에서 TARGET에 접속한 뒤 **파일 업로드 / 다운로드**를 누르면 별도 파일 전송 창이 열립니다. TARGET 공유 폴더 목록에서 폴더를 더블클릭해 이동하고 상위 폴더 / 새로고침 / 다음 목록으로 탐색합니다.

- **업로드 · HOST → TARGET**: HOST 파일을 여러 개 선택하면 현재 TARGET 폴더에 순서대로 전송합니다. 동일 이름이 있으면 `(1)`, `(2)` 등을 붙여 기존 파일을 보존합니다.
- **다운로드 · TARGET → HOST**: TARGET 파일을 선택해 HOST 저장 위치를 지정합니다. 여러 파일을 선택하면 저장 폴더를 한 번 선택하며 이름 충돌 시 번호를 붙입니다. 단일 파일의 기존 파일 교체는 저장 대화상자에서 확인한 경우에만 합니다.
- 진행 막대, 처리 바이트/전체 크기, 전송 속도(MB/s), 완료 목록, **전송 취소**를 제공합니다. 창을 닫으면 해당 작업도 취소합니다. 파일 목록은 200개씩 표시합니다.
- 기본 공유 폴더는 일반 TARGET `%LOCALAPPDATA%\PCRemoteControl\Files`, 서비스형 TARGET `%PROGRAMDATA%\PCRemoteControlService\Files`입니다. TARGET에서 **공유 폴더 선택...**으로 다른 폴더를 지정하고 **TARGET 공유 폴더 열기**로 열 수 있습니다. 서비스형은 관리 창에서 폴더를 선택한 뒤 **설치 / 설정 저장 후 시작**을 눌러 적용하세요. 서비스는 LocalSystem으로 실행되며 선택 폴더에 읽기/쓰기 권한이 필요합니다. 선택한 폴더와 그 하위 항목만 노출되며 드라이브 루트는 공유할 수 없습니다.
- 파일당 최대 100GB, 256KB 블록과 최대 4개 요청 파이프라인을 사용합니다. 전체 파일을 메모리에 올리지 않습니다. 파일 전송은 기존 TLS Relay 채널을 이용하므로 추가 포트가 필요하지 않습니다. 전송 중 TARGET 화면 전송 빈도를 최대 약 2fps로 낮춰 대역폭을 분배하며, 디스크 검증/flush 중에도 연결 유지 신호를 보냅니다. 실제 속도는 네트워크·Relay·디스크에 따라 다릅니다.
- 양방향 모두 길이/블록 순서/SHA-256 검증을 수행하고 임시 `.part` 파일을 완전히 기록한 뒤 최종 파일명으로 변경합니다. 디스크 오류, 해시 불일치, 취소, 정상 세션 해제 시 미완료 파일을 정리합니다. 경로 탈출, NTFS 대체 스트림, 심볼릭 링크/정션은 거부합니다.
- **재접속 시 미완료 파일을 자동 이어받지는 않습니다.** 파일 전송은 중단되고 새 세션에서 다시 선택해 전송해야 합니다. 완료 응답 직전에 연결이 끊기거나 취소한 경우 파일은 이미 정상 저장되었을 수 있으므로 TARGET 목록/저장 폴더를 확인하세요. 프로세스 강제 종료·전원 손실 시 `.pcremote-<ID>.part` 임시 파일이 남을 수 있으며 완료 파일로 취급하지 않습니다. 폴더 자체의 재귀 전송, ACL/수정 시각 보존은 지원하지 않습니다.
- **HOST/TARGET v0.3.6와 동봉된 `relay.py`를 함께 적용해야 합니다.** 양쪽 지원이 확인될 때만 파일 버튼을 활성화합니다. 파일 메시지는 현재 인증된 원격접속 쌍에만 전달하며, 재접속 전 세션의 늦은 메시지는 무시합니다. 운영 Relay는 이 로컬 빌드로 자동 업데이트되지 않습니다.

검증: `dotnet run --project FileTransferTests`에서 다중 블록 업로드/다운로드, 동명 파일 보존, 빈 파일, 양방향 변조 검출, 취소, 세션 단절, 경로 검증, 목록 페이지 처리를 확인했습니다. Relay 테스트 32개와 기존 화면/서비스 테스트도 통과했습니다. 전송 창의 기본/최소 크기 렌더링을 확인했습니다. 실제 두 PC 간 장시간·대용량·저속망 성능 및 운영 서비스 환경은 별도 현장 검증 대상입니다.

### v0.3.7 — HOST 화면 복사 및 전송 안내

- **HOST로 화면 복사**는 현재 HOST에 표시 중인 TARGET 모니터 프레임을 HOST 클립보드에 복사합니다. PrtSc나 Fn 입력에 의존하지 않으며, 원격으로 표시된 프레임의 해상도와 스트림 화질이 적용됩니다.
- 기존 캡처 키 버튼은 여전히 키 입력을 TARGET으로 보냅니다. 노트북의 Fn은 보통 펌웨어가 처리하는 하드웨어 키라 Windows `SendInput`으로 일반화해 전송할 수 없습니다. 따라서 해당 키 조합이 TARGET에서 캡처하더라도 TARGET 클립보드 내용이 HOST로 자동 공유되지는 않습니다.
- 파일 전송은 HOST가 TARGET에 원격접속한 뒤에 사용할 수 있습니다. 업로드는 HOST에서 파일을 선택해 TARGET 전용 공유 폴더로 보내고, 다운로드는 TARGET 목록에서 파일을 선택해 HOST 저장 위치를 정합니다.
- 파일 버튼이 비활성화되면 HOST/TARGET가 파일 전송 프로토콜을 협상하지 못한 상태입니다. 양쪽 앱과 파일 전송을 지원하는 Relay를 함께 업데이트하고 Relay를 재시작하세요. 양쪽 앱은 v0.3.6 이상, Relay는 `chunks-v1` 지원 버전이어야 합니다.

### v0.3.8 — 화면 감추기 옵션 제거

- HOST와 일반 TARGET, 서비스 관리 화면에서 **HOST 접속 중 TARGET 모니터 화면 감추기** 옵션을 제거했습니다. TARGET 화면은 원격 접속 중 로컬 모니터에 표시됩니다.
- `PrivacyScreen` 구현과 서비스 입력 제한도 제거해 Windows 10 2004 빌드 검사와 화면 감추기로 인한 잠금/UAC/Ctrl+Alt+Del 제한을 없앴습니다.
- 기존 설정 파일의 `hideTargetScreen` 및 서비스 `HideTargetScreen` 값은 무시됩니다. 다음 설정 저장부터 이 항목은 더 이상 저장되지 않습니다.
