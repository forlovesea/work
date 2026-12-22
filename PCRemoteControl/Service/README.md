# 로그인·잠금 화면용 TARGET 서비스 (v0.4.5)

최신 배포 파일은 `release/v0.4.5/PCRemoteControl.Target-v0.4.5.exe`입니다. v0.4.2에서 일반 앱에만 있던 접속 IP 옵션을 서비스에도 추가했습니다.

v0.4.3은 원본 해상도와 JPEG 품질 95로 화면을 전송합니다. 기존 가로 1600픽셀 축소·품질 65로 인한 글자 흐림을 줄였습니다. 5MiB를 넘는 JPEG만 품질과 해상도를 단계적으로 조정하며 기존 Relay/IPC 8MiB 제한은 유지합니다. CPU·네트워크 사용량은 늘 수 있습니다. 새 EXE를 실행한 뒤 기존 Relay 주소·접속 IP를 유지하고 **설치 / 설정 저장 후 시작**을 누르세요. HOST만 갱신해서는 전송 화질이 달라지지 않습니다. 기존 HOST 및 Relay와 호환되며 실제 운영망의 화면·입력 응답은 별도로 확인해야 합니다.

## 자동 복구와 응답 감시

새 TARGET 관리 창에서 **설치 / 설정 저장 후 시작**을 눌러 실행 파일과 Windows 서비스 복구 설정을 함께 갱신합니다. 관리 창 자체는 감시 대상에서 제외됩니다.

- Windows 서비스 제어 관리자는 프로세스 비정상 종료 또는 오류 상태로 정지한 서비스를 첫 장애 5초, 두 번째 30초, 이후 5분 뒤에 다시 시작합니다. 24시간 동안 장애가 없으면 횟수가 초기화됩니다. 정상 중지와 시스템 종료에는 복구를 요청하지 않습니다.
- 서비스 안의 전용 스레드가 5초마다 작업 진행 여부를 확인합니다. 90초 이상 진행이 없고 다음 확인에서도 그대로이면 서비스가 오류로 종료되어 Windows가 복구합니다. 프로세스 전체가 일시 중단되어 감시 스레드도 실행되지 않으면 감지할 수 없습니다.
- HOST 대기, Relay 재연결, 파일 검증 중에는 작업 루프가 계속 진행됩니다. 인증서 또는 기기 인증 실패로 대기하면 자동 복구를 보류합니다. 오류를 수정한 뒤 서비스를 중지하고 다시 시작하세요.
- `%ProgramData%\PCRemoteControlService\service.log`에서 시작 시각과 PID, Watchdog 감지 기록을 확인합니다. 강제 종료의 원인과 복구 실행 내역은 Windows 이벤트 뷰어의 시스템 로그에서 Service Control Manager 항목을 확인하세요.

관리자 PowerShell에서 다음 명령으로 복구 설정과 서비스 상태를 확인할 수 있습니다.

```powershell
sc.exe qfailure PCRemoteControlTarget
sc.exe qfailureflag PCRemoteControlTarget
Get-Service PCRemoteControlTarget
```

## 외부 통신이 차단된 TARGET의 내부망 접속

외부 HOST → Relay 공인 주소 → 동일 Relay의 내부 연결 → TARGET 서비스 구조를 지원합니다. TARGET은 Relay 내부 IP의 TCP 61000으로 연결하며, 화면·입력·파일도 해당 연결을 사용합니다. TARGET에서 공인 IP로 TCP 연결하거나 이메일 인증을 할 필요가 없습니다. HOST는 기존 비밀번호와 이메일 인증을 수행합니다.

1. 새 TARGET EXE를 해당 PC로 복사하고 관리자 권한으로 실행합니다.
2. **Relay 주소**에는 기존 인증서와 일치하는 `61.105.141.21` 또는 DNS 이름을 입력합니다. 이 값은 인증서 검증에 사용됩니다.
3. **접속 IP (선택)**에는 `10.0.0.3`, **포트**에는 `61000`을 입력합니다.
4. **설치 / 설정 저장 후 시작**을 누릅니다. 기존 기기 ID와 키는 유지됩니다. 단순히 ‘시작’만 누르면 수정한 설정은 저장되지 않습니다.
5. 로그에 `TCP connected to 10.0.0.3:61000; starting TLS for 61.105.141.21`, 이어서 `TARGET authenticated; awaiting HOST`가 나오는지 확인합니다. DNS 이름을 Relay 주소로 입력했다면 로그에도 그 이름이 표시됩니다.
6. 외부 HOST는 Relay 공인 주소로 연결하고 접속 IP는 비웁니다. TARGET을 선택해 화면과 입력을 확인합니다. 서비스 TARGET은 TLS Relay JPEG를 사용합니다.

Relay 코드 업데이트는 필요 없습니다. 동일 Relay 프로세스가 공인/내부 경로 모두에서 수신해야 하며, TARGET PC에 서버 인증서의 신뢰 체인이 준비되어 있어야 합니다. 인증서 검증은 유지합니다. 기존에 등록된 기기를 이번 주소 변경 때문에 다시 등록할 필요는 없으며, 최초 등록하지 않은 기기는 기존 절차대로 등록하세요.

접속 IP를 비우고 설정을 저장하면 Relay 주소로 직접 연결합니다. 공인/내부 경로 자동 전환은 하지 않습니다. 수동 설치 스크립트에서도 `-Server 61.105.141.21 -ConnectAddress 10.0.0.3 -Port 61000`을 사용할 수 있습니다. 설치 시 `-ConnectAddress` 생략 또는 빈 값은 직접 연결을 의미합니다.

## EXE 하나로 설치·실행

사내 PC에 `release/v0.4.5/PCRemoteControl.Target-v0.4.5.exe` **한 개만** 복사하고 더블클릭합니다. Windows 관리자 권한 요청을 허용하면 서비스 관리 화면이 열립니다. Relay 주소·포트·TARGET 이름을 확인하고 **설치 / 설정 저장 후 시작**을 누르세요. PowerShell 창이나 명령 입력, 별도 PS1 파일이 필요 없습니다.

설치 후 Windows가 부팅할 때 서비스를 자동으로 실행합니다. 관리 창을 닫아도 원격 연결은 유지되며 매일 EXE를 실행할 필요가 없습니다. 같은 EXE를 다시 열어 시작·중지·제거를 할 수 있지만, 관리 창은 한 번에 하나만 실행됩니다. 관리 창을 열 때는 관리자 권한 요청이 표시됩니다. 제거는 서비스만 제거하고 설정·기기 키는 보존합니다.

최초 설치 후 관리 화면의 **서버 등록 정보 복사** 버튼으로 기기 ID/키 해시 JSON을 복사해 아래 2번 절차대로 Relay에 등록합니다. 이미 등록된 v0.3.0 설치는 기존 기기 ID와 키를 유지합니다. 새 EXE에서 설치 버튼을 누르면 바이너리를 갱신하고 설정 저장 후 시작합니다. HOST 앱은 기존 v0.3.0을 계속 사용하며, 이번 관리 UI 변경 때문에 Relay 코드를 다시 바꿀 필요는 없습니다.

설치 작업은 EXE에 내장한 스크립트를 관리자만 접근할 수 있는 임시 폴더에서 창 없이 실행합니다. 별도 스크립트 배포나 시스템 실행 정책의 영구 변경은 없습니다. 수동 설치 스크립트는 개발/관리자용으로 아래에 남겨 둡니다.

단일 TARGET EXE 빌드: `powershell -NoProfile -ExecutionPolicy Bypass -File .\build-service.ps1`. v0.4.0은 TARGET의 가로·세로·대각선 크기 조절 커서 모양을 HOST로 전달합니다. 이 표시를 사용하려면 HOST 클라이언트도 v0.4.0 이상이어야 합니다. Relay 서버 코드는 변경할 필요가 없습니다. 관리 화면 렌더링과 자동 테스트 13개(명령 인수의 리터럴 전달, 창 없는 설치 실행 설정, 잘못된 작업 거부, 입력/IPC 검증)가 통과했습니다. GUI 도입 시 발견한 STA 스레드의 데스크톱 전환 문제는 캡처용 MTA 스레드 분리로 수정했습니다. 새 EXE로 임시 LocalSystem 서비스를 등록·실행·제거해 Default 데스크톱 캡처(1600×900, 모니터 2개)에 성공했습니다. 신규 GUI를 통한 실제 서비스 설치·제거와 UAC 동의 흐름은 대상 PC에서 확인해야 합니다.

v0.4.4부터 TARGET은 Windows 서비스로만 제공합니다. 서비스는 로그인 전에도 Relay 연결을 유지하고, 활성 **물리 콘솔 세션**에 화면/입력 작업 프로세스를 실행합니다. 작업 프로세스는 현재 입력 데스크톱(Default/Winlogon 등)에 연결해 캡처와 입력을 처리합니다. 로그아웃이나 콘솔 세션 변경 시 작업 프로세스를 다시 실행합니다. 기존 일반 TARGET 앱만 실행한 상태에는 이 기능이 적용되지 않습니다.

서비스는 TLS Relay JPEG 전송만 사용합니다. HOST는 v0.3.0 이상이 필요합니다. 기존 HOST는 서비스 화면을 볼 수 있어도 새 데스크톱 식별자가 없으므로 입력이 거부됩니다.

## 검증 상태

빌드, Relay 인증/메시지, IPC 크기 제한, 이전 데스크톱 입력 거부, HOST 화면 처리 자동 테스트를 통과했습니다. 2026-11-29 임시 LocalSystem 서비스를 실제 등록·실행해 콘솔 세션 3의 **Winlogon 데스크톱에서 1600×900 캡처 및 모니터 2개 인식**에 성공했습니다. 검증 서비스는 삭제했고 화면 이미지는 저장하지 않았습니다. **실제 비밀번호/PIN 입력과 로그인, 로그아웃·재부팅 후 재접속, UAC 전환 및 물리 모니터 전환 시험은 아직 수행하지 않았습니다.** 아래 인수 시험을 통과하기 전에는 유일한 원격 접속 수단으로 사용하지 마세요.

## 1. 사내 TARGET PC에 설치

`PCRemoteControl.Service.exe`와 `install-service.ps1`이 있는 배포 폴더에서 **관리자 권한 Windows PowerShell**로 실행합니다. `-Server`에는 서버 인증서와 일치하는 Relay 주소를 입력합니다.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\install-service.ps1 -Server relay.example.com -Port 61000 -Name "Office PC (Service)"
```

설치 경로는 `%ProgramFiles%\PCRemoteControlService`, 설정/로그 경로는 `%ProgramData%\PCRemoteControlService`입니다. 이 폴더는 SYSTEM과 Administrators만 접근하도록 설정합니다. 기기 키는 무작위 256비트 값이며 Windows DPAPI LocalMachine으로 암호화합니다. 일반 사용자와 공유하는 경로에 키를 복사하지 마세요. 설치 스크립트는 서비스 시작/자동 시작을 설정하며, UAC·방화벽·로그인 정책은 변경하지 않습니다.

스크립트가 출력하는 JSON과 `relay-registration.json`에는 기기 ID와 **키의 SHA-256 해시만** 있습니다. 실제 키가 들어 있는 `config.json`은 TARGET 밖으로 복사하지 않습니다. 재설치 시 기존 기기 ID와 키를 유지합니다. 서비스명은 `PCRemoteControlTarget`입니다.

## 2. Relay 업데이트 및 기기 등록

v0.3.0의 `server/relay.py`로 서버를 업데이트해야 합니다. 기존 인증서 경로를 사용해 기존 설치 명령을 실행합니다.

```sh
sudo sh server/install.sh /etc/pcremote/fullchain.pem /etc/pcremote/privkey.pem
```

관리자가 `relay-registration.json` 내용을 `/etc/pcremote/target-keys.json`에 등록합니다. 첫 기기는 출력 JSON 그대로 사용할 수 있습니다. 여러 기기는 하나의 JSON 객체에 ID/해시 항목을 합치고 기존 항목을 덮어쓰지 않습니다.

```json
{
  "<설치 시 생성된 기기 ID>": "<설치 시 출력된 64자리 SHA-256 해시>"
}
```

```sh
sudo chown root:pcremote /etc/pcremote/target-keys.json
sudo chmod 640 /etc/pcremote/target-keys.json
sudo nano /etc/pcremote/relay.env
```

`relay.env`에 아래 설정을 추가합니다. 기존 SMTP/비밀번호 설정은 유지합니다.

```ini
PCREMOTE_TARGET_KEYS_FILE=/etc/pcremote/target-keys.json
```

```sh
sudo systemctl restart pcremote-relay
```

서비스는 15초 간격으로 연결을 재시도합니다. TARGET 서비스만 등록된 기기 키로 인증하므로 로그인 화면에서 이메일 코드를 입력할 필요가 없습니다. **HOST는 기존 비밀번호 + 이메일 인증을 모두 통과해야 합니다.** 기기 키로 HOST 인증은 할 수 없습니다. 미등록/틀린 키는 거부하며 키 파일이 잘못되면 Relay 시작을 중단합니다. 키 파일 설정을 생략하면 서비스 기기 인증은 모두 거부되고 기존 방식은 유지됩니다.

## 3. HOST에서 연결

`PCRemoteControl.Host-v0.4.5.exe`로 서버 연결과 이메일 인증을 완료한 뒤 `Office PC (Service)`를 선택합니다. 화면을 클릭하고 Windows 비밀번호/PIN을 입력합니다. Windows 로그인 자격증명은 프로그램이 저장하거나 로그에 남기지 않습니다. 생체인식·보안 키 등 물리 장치가 필요한 로그인 방식은 원격으로 대체할 수 없습니다.

잠금 화면에서 Ctrl+Alt+Del을 요구하면 HOST의 **Ctrl+Alt+Del 보내기** 버튼을 사용합니다. Windows의 `컴퓨터 구성 → 관리 템플릿 → Windows 구성 요소 → Windows 로그온 옵션 → 소프트웨어 보안 주의 시퀀스 사용 안 함 또는 사용` 정책에서 **서비스** 허용이 필요합니다. 설치 스크립트는 이 정책을 자동 변경하지 않습니다. 조직 관리 PC에서는 관리자가 정책을 적용해야 합니다. 정책이 허용되지 않으면 HOST에 오류를 표시합니다.

서비스는 기본 Windows 로그인·권한 검증을 그대로 사용합니다. 로그인 없이 Windows를 잠금 해제하지 않습니다. Windows 부팅 전 BitLocker/UEFI 화면, 절전·전원 꺼짐, 연결이 끊긴 별도 RDP 세션은 지원 범위 밖입니다. 현재 실행 환경이 RDP인 경우 물리 콘솔과 다른 화면일 수 있습니다.

## 상태 확인 및 제거

```powershell
Get-Service PCRemoteControlTarget
Get-Content "$env:ProgramData\PCRemoteControlService\service.log" -Tail 50
Restart-Service PCRemoteControlTarget
powershell -NoProfile -ExecutionPolicy Bypass -File .\install-service.ps1 -Uninstall
```

인증서 검증 실패 시 서비스는 원격 접속을 허용하지 않고 대기합니다. 인증서/신뢰 저장소/시각을 수정한 후 서비스를 재시작하세요. 서비스는 사용자 인증서 저장소가 아닌 LocalSystem의 신뢰 환경을 사용합니다.

제거는 서비스를 중지·삭제하며 설정과 실행 파일은 보존합니다. 접근 권한을 철회하려면 Relay의 해당 기기 ID/해시를 제거하고 Relay를 재시작합니다. Relay 재시작 시 기존 연결도 종료됩니다. 필요하면 관리자가 위 두 전용 폴더를 별도로 삭제합니다. 일반 TARGET 앱과 서비스는 서로 다른 기기 ID로 등록되므로 목록에 두 개가 보일 수 있습니다.

## 인수 시험

사내 PC 앞에 복구 가능한 사용자가 있는 상태에서 다음 순서로 확인합니다.

1. 일반 바탕화면 캡처, 키보드/마우스 및 모니터 1·2 전환.
2. Win+L 이후 잠금 화면 표시와 비밀번호/PIN 입력, 로그인 후 화면 회복.
3. 로그아웃 이후 로그인 화면 표시와 재로그인.
4. 서비스 자동 시작을 설정한 PC를 재부팅하고 로그인 전 접속.
5. UAC 보안 화면 표시/입력, 허용된 정책에서 Ctrl+Alt+Del 버튼.
6. HOST 연결 종료 시 눌린 키 해제, 재접속 및 네트워크 단절 후 서비스 복구.
7. 일반 사용자에게 설정/키/IPC 접근이 거부되는지 확인.

각 단계에서 양쪽 로그의 시각을 함께 기록하되 비밀번호·PIN이나 화면 내용은 기록하지 않습니다. 이 구현은 시스템 서비스에 창을 만들지 않고 별도 프로세스를 사용하며, IPC는 LocalSystem 제한 및 양방향 프로세스 ID 확인을 적용합니다. 이전 데스크톱/모니터에서 전송된 입력은 거부합니다.

설계 근거: [Microsoft SetThreadDesktop](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-setthreaddesktop), [CreateProcessAsUser](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-createprocessasuserw), [SendSAS](https://learn.microsoft.com/en-us/windows/win32/api/sas/nf-sas-sendsas).


### v0.3.8 화면 감추기 옵션 제거

서비스 관리 화면에서 화면 감추기 옵션을 제거했습니다. 원격 접속 중 TARGET 화면은 로컬 모니터에 표시되며, Windows 버전과 무관하게 서비스 화면 캡처·입력을 사용할 수 있습니다. 이전 설정의 `HideTargetScreen` 값은 무시되고 새 설정에는 저장되지 않습니다. 잠금/UAC 화면의 제어는 Windows 정책 및 서비스 권한에 따릅니다.


### v0.3.9 공유 폴더 선택 및 Relay 등록 안내

TARGET 관리 창에서 HOST와 공유할 폴더를 선택할 수 있습니다. 서비스형 TARGET은 관리 창에서 폴더를 선택한 뒤 **설치 / 설정 저장 후 시작**을 눌러 적용합니다. 서비스 계정(LocalSystem)에 해당 위치의 읽기/쓰기 권한이 있어야 합니다.

**서버 등록 정보 복사**를 누르면 JSON이 클립보드에 복사되고, `/etc/pcremote/target-keys.json` 편집 및 `sudo systemctl restart pcremote-relay` 실행 절차가 안내됩니다.


### v0.3.5 추가 설정

원격접속 최종 종료 시 TARGET을 잠급니다. 통신 장애일 때는 현재 화면을 유지한 채 복구를 기다립니다. **재접속 횟수** 기본 3회(0~10회), 설치 스크립트 인자는 `-ReconnectAttempts 3`입니다. 양쪽 설정 중 낮은 횟수를 적용합니다. 수동 종료는 재시도하지 않습니다. 세션 종료 후에도 서비스는 다음 HOST 접속을 위한 Relay 연결을 유지합니다.
HOST 캡처 버튼으로 PrtSc / Alt+PrtSc / Win+PrtSc / Win+Shift+S를 전송할 수 있습니다. 캡처 결과는 TARGET Windows 설정을 따릅니다.
**HOST/TARGET v0.3.5와 함께 새 server/relay.py를 운영 서버에 적용해야 자동 재접속을 사용할 수 있습니다.** 기존 포트·TLS·SMTP·기기 키 설정은 유지합니다. 서버 적용은 별도이며 이 빌드 작업에서 운영 서버는 변경하지 않았습니다.


### v0.3.6 파일 전송

HOST의 **파일 업로드 / 다운로드** 창에서 서비스형 TARGET의 공유 폴더 및 하위 폴더를 탐색할 수 있습니다. 기본 폴더는 `%PROGRAMDATA%\PCRemoteControlService\Files`입니다. 관리 창의 **공유 폴더 선택...**으로 다른 폴더를 고른 다음 **설치 / 설정 저장 후 시작**을 눌러 적용하고, **TARGET 공유 폴더 열기 (관리자)**로 폴더를 엽니다. 서비스는 LocalSystem으로 실행되므로 선택 폴더에 읽기/쓰기 권한이 있어야 합니다. 기존 설정은 기본 폴더를 계속 사용합니다.
파일당 최대 100GB, 256KB 블록/4개 파이프라인, SHA-256 검증, 진행률/속도/취소 기능을 제공합니다. 업로드 충돌은 번호를 붙여 보존합니다. 정상 세션 단절 시 미완료 임시 파일을 정리하며 자동 이어받기는 하지 않습니다. 재접속 후 다시 전송하세요. 폴더 재귀 전송은 지원하지 않습니다. HOST/TARGET v0.3.6와 새 Relay를 함께 적용해야 파일 버튼이 활성화됩니다.
