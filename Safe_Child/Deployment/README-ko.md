# SafeChild Windows 10/11 x64 배포본

## 유튜브 기본 차단

새 설치 및 기존 설정의 첫 업데이트 시 `youtube.com`, `m.youtube.com`, `youtu.be`, `youtube-nocookie.com`을 기본 차단 목록에 추가합니다. `www.` 주소는 기존 차단 엔진이 함께 처리합니다. 기본 항목은 시간 제한 없이 차단 상태이며 관리자 모드에서 수정/해제/삭제할 수 있습니다. 이미 등록된 동일 도메인의 상태·시간표·전달 메시지는 유지합니다. 추가는 한 번만 수행하므로 직접 삭제하거나 설정초기화한 항목은 재실행 때 자동 추가되지 않습니다.

hosts 방식은 등록한 호스트 이름 단위입니다. 이 목록만으로 모든 YouTube 하위 도메인, 앱, 이미 연결된 영상 스트림이나 우회 접속까지 차단한다고 보장하지 않습니다. 적용 후 브라우저를 완전히 종료하고 다시 실행해 확인하세요.

주소 참고: https://support.google.com/youtube/answer/171780 및 https://community.cisco.com/t5/secure-access-announcements/youtube-com-bot-warning-message-for-secure-access-swg/tac-p/5354759

## 실행 진단 보완 (2026-12-06)

설정 파일의 NUL 바이트/빈 파일/잘못된 JSON으로 실행되지 않는 문제를 보완했습니다. 정상 설정은 `settings.json.bak`에도 기록하며, 임시 파일을 디스크에 기록 완료한 후 교체합니다. 기본 파일 손상 또는 유실 시 정상 백업으로 자동 복구합니다. 손상 원본은 `settings.json.damaged-날짜-식별자`로 보관합니다. 백업도 사용할 수 없으면 새 설정으로 시작할지 확인하며, **아니요**를 선택하면 파일 변경 없이 종료합니다. **예**를 선택하면 관리자 비밀번호와 보호 규칙을 다시 설정해야 합니다. 기존 Windows 차단 규칙은 남아 있을 수 있습니다. 파일 권한/사용 중 오류를 손상으로 오인하여 초기화하지 않습니다.

- 바탕화면/시작 메뉴 바로가기는 `SafeChild.Launcher.exe`를 실행합니다. 설치 파일 누락, .NET 호스트 시작 실패, 비정상 종료 코드와 60초 이상 시작 지연을 팝업으로 안내합니다. 시작 지연만으로 앱을 강제 종료하지 않습니다.
- 앱 내부에서는 창 생성 전 초기화 오류와 UI/백그라운드 예외를 기록합니다. 설정 파일 손상이나 접근 권한 오류가 발생해도 기존 설정을 자동 삭제하지 않습니다.
- 로그는 `C:\ProgramData\SafeChild\Logs`에 저장합니다. 저장할 수 없으면 `%LOCALAPPDATA%\SafeChild\Logs`, `%TEMP%\SafeChild\Logs` 순으로 시도하며 실제 경로를 팝업에 표시합니다.
- .NET 8, Windows Desktop, ASP.NET Core, SQLite, QR 라이브러리는 배포 폴더에 포함합니다. 진단 실행기와 설치기는 Windows 10/11 기본 제공 .NET Framework 및 Windows PowerShell을 사용합니다. 별도 SDK나 개발 도구 설치는 필요 없습니다. OS 구성요소까지 없는 완전 무의존 실행 파일은 아닙니다.
- 기존 자동 실행 작업은 업데이트 후 앱의 **재부팅후 자동실행** 버튼을 한 번 다시 눌러 진단 실행기로 갱신하세요.
- 진단만 실행하려면 관리자 권한에서 `SafeChild.Launcher.exe --startup-check`를 실행하세요. WinForms, SQLite 메모리 DB, QR 생성 초기화를 검사하고 종료하며 사용자 설정/차단 규칙을 변경하지 않습니다. 성공 종료 코드는 0입니다.
- Windows가 실행기 자체를 차단하거나 UAC 승인을 취소한 경우에는 앱이 자체 팝업을 띄울 수 없습니다. Windows 보안의 보호 기록을 확인하세요. ARM 전용/32비트 OS는 검증 대상이 아닙니다.

검증: 현재 Windows 호스트에서 배포 실행기와 자체 포함 앱의 `--startup-check` 성공, 오류 분류 회귀 검사 통과. 다른 호스트 및 Windows 업데이트별 설치/실행은 별도 확인이 필요합니다.

## 다른 PC에 설치

1. `SafeChild-Setup-Win10-x64.exe`를 대상 PC에 복사합니다. 파일명의 Win10은 배포 프로필 이름이며 Windows 11 x64에도 동일한 설치 파일을 사용합니다. 이 설치 파일 하나에 앱과 런타임이 포함되어 있습니다.
2. 설치 파일을 더블클릭하고 관리자 권한 요청을 허용합니다. 대안으로 `Final\_Release` 폴더 전체를 복사한 후 `Install.cmd`를 실행해도 됩니다.
3. 바탕화면의 SafeChild 바로가기를 실행합니다.
4. 최초 실행 시 관리자 비밀번호를 설정합니다. 기존 설치를 업데이트하면 기존 설정과 접속 기록을 유지합니다.

설치 위치: `C:\Program Files\SafeChild`
설정·기록 위치: `C:\ProgramData\SafeChild`

Windows 10/11 **64비트**용입니다. 32비트 Windows와 ARM 전용 배포본은 포함하지 않습니다. .NET 8 런타임, Windows Desktop/ASP.NET Core 런타임, SQLite 네이티브 라이브러리를 포함하므로 대상 PC에 .NET SDK, VS Code, Visual Studio 또는 별도 .NET 런타임을 설치할 필요가 없습니다. 설치 자체는 인터넷 연결 없이 가능합니다.

설치 프로그램은 앱 파일 복사 및 바탕화면/시작 메뉴 바로가기 생성을 수행합니다. 자동 실행은 앱에서 직접 설정합니다. **관리자 모드 → 창 맨 아래 중앙 → 재부팅후 자동실행**을 누르면 해당 PC의 작업 스케줄러에 등록됩니다. 재부팅 후 버튼을 누른 Windows 계정에 로그인하면 관리자 권한으로 실행되며 앱의 관리자 모드는 잠금 상태를 유지합니다. Windows 계정 비밀번호는 저장하지 않습니다. 다른 Windows 계정이나 로그인 전에는 실행되지 않습니다. 프로그램 경로를 옮긴 경우 버튼을 다시 눌러 갱신하세요. 자동실행만 해제하려면 창 맨 아래 중앙의 **자동실행 삭제** 버튼을 누르세요. 다음 재부팅 후 해당 계정으로 로그인할 때 자동으로 시작하지 않습니다. 설정초기화를 누르는 경우에도 현재 계정의 자동 실행이 해제됩니다.

현재 개발 PC의 비밀번호 설정 파일, 접속 기록, QR 인증서 등 사용자 데이터는 배포본에 포함하지 않습니다. 소스에 이미 구현된 마스터 인증 기능은 그대로 포함됩니다.

## 포함된 설치 파일과 실행 방법

- `SafeChild-Setup-Win10-x64.exe`: 앱과 필요한 런타임을 포함한 통합 설치 파일입니다.
- `Install.cmd`, `Install.ps1`, `Payload.zip`: 폴더 단위로 전달할 때 사용하는 대체 설치 구성입니다. 세 파일을 같은 폴더에 두고 `Install.cmd`를 실행하세요.
- `App`: 실행 파일과 .NET/SQLite 구성요소, 브라우저 확장이 들어 있습니다. 일반적인 설치는 위 통합 설치 파일을 사용하세요.
- `SHA256SUMS.txt`: 배포 파일 무결성 확인용 SHA-256 목록입니다.

설치 후 바탕화면의 **SafeChild**를 실행하고 Windows 관리자 권한 요청을 허용하세요. 관리자 비밀번호 설정 후 상단의 **관리자 모드**에서 인증하면 보호 설정과 창 하단의 자동실행 버튼을 사용할 수 있습니다. X 버튼이나 최소화는 앱을 종료하지 않고 트레이에 숨깁니다. 다시 열 때는 트레이 아이콘을 사용하고, 종료할 때는 관리자 모드의 **프로그램 종료**를 누르세요.

## 전달 메시지

앱 자체에서 팝업을 표시하지만 접속 감지는 현재 Chrome/Edge 확장이 필요합니다. 관리자 모드 → 전달 메시지 → 확장 폴더 열기를 누른 뒤 Chrome의 `chrome://extensions` 또는 Edge의 `edge://extensions`에서 개발자 모드를 켜고 압축해제된 확장 프로그램 로드로 설치된 `BrowserExtension` 폴더를 선택하세요. 자녀가 사용하는 각 프로필에 설치해야 합니다. 자세한 안내는 `App\BrowserExtension\README.md`를 참고하세요.

## 배포 옵션

시간 설정에서 **반복 시간 (평일·주말)**을 선택하면 월~금과 토·일의 차단 시간을 각각 저장해 매주 반복합니다. 평일/주말의 ‘사용’ 체크로 요일 그룹을 켜거나 끌 수 있습니다. 종료 시각이 시작보다 이르면 다음 날까지 이어지고, 두 시각이 같으면 해당 요일은 종일 차단합니다. 예: 금요일 22:00~07:00은 토요일 07:00까지 차단합니다. 반복 일정은 PC 현지 날짜·시각을 사용하므로 시계 변경의 영향을 받습니다. URL/도메인과 포트에 동일하게 적용되며 테이블에 다음 시작/해제까지 남은 시간이 표시됩니다.

- Release, win-x64, Optimize=true
- SelfContained=true: 런타임 포함
- PublishReadyToRun=true: 시작 시 JIT 작업 감소
- TieredCompilation/TieredPGO=true, 워크스테이션 GC
- PublishTrimmed=false: WinForms/리플렉션 호환성 유지
- PublishSingleFile=false: 외부 확장 및 네이티브 파일을 안정적인 설치 경로에 유지
- DebugType=none, DebugSymbols=false

프로필: `Properties\PublishProfiles\Windows10-x64.pubxml`
개발 PC에서 재생성: `powershell -NoProfile -ExecutionPolicy Bypass -File .\Deployment\Build-Release.ps1`

## 업데이트 및 제거

업데이트 전에는 관리자 모드의 프로그램 종료 버튼으로 앱을 종료하세요. X 버튼은 트레이로 숨깁니다. 기존 앱이 멈춘 상태라면 작업 관리자에서 종료한 후 설치하세요.

이 설치 스크립트는 Windows 앱 목록에 제거 프로그램을 등록하지 않습니다. 제거하려면 먼저 앱 관리자 모드의 설정초기화로 차단 규칙을 해제하고 앱을 종료한 뒤 설치 폴더와 바로가기를 삭제합니다. 설정초기화는 비밀번호와 접속 기록을 지우지 않습니다. 설정과 접속 기록까지 지우려는 경우에만 ProgramData의 SafeChild 폴더를 별도로 삭제하세요.

배포본은 코드 서명되지 않았습니다. 대상 Windows 10 실제 PC에서 설치·브라우저 확장·도메인/포트 차단·종료·재부팅 동작을 확인한 후 사용하세요.

참고: https://learn.microsoft.com/en-us/dotnet/core/deploying/
