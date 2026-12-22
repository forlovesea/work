# TeamPCRemoteControl v1.0.0

개인용 PCRemoteControl과 별도로 설치하는 Windows x64 HOST, TARGET 서비스와 Ubuntu Relay입니다. 사용자마다 본인 소유로 등록하고 현재 연결된 PC만 보입니다. 원격 화면, 입력, 모니터 선택, 파일 전송, 재접속과 서비스 장애 복구를 지원합니다.

## Ubuntu 관리자 설치

Ubuntu 22.04 이상에서 Python 3.10 이상과 표준 라이브러리를 사용합니다. 팀 도메인을 서버로 연결하고 해당 도메인의 신뢰할 수 있는 TLS 인증서와 개인 키를 준비하세요. TCP 51000을 HOST, TARGET, 인증 메일을 여는 브라우저에서 접근할 수 있도록 허용합니다. 같은 포트에서 TLS 앱 연결과 HTTPS 인증 화면을 제공합니다. HTTP 전용 프록시를 앞에 두면 앱 통신이 실패합니다.

Ubuntu에 TeamPCRemoteControl.Relay-v1.0.0.tar.gz를 복사한 뒤 실행합니다.

    tar -xzf TeamPCRemoteControl.Relay-v1.0.0.tar.gz
    cd server

    sudo apt-get update
    sudo apt-get install -y python3 ca-certificates sqlite3
    sudo sh install.sh /path/to/fullchain.pem /path/to/privkey.pem
    sudoedit /etc/team-pcremote/relay.env
    sudoedit /etc/team-pcremote/members.txt

- TEAMREMOTE_ORIGIN에 실제 공개 주소를 소문자로 입력합니다. 예시는 https://relay.example.com:51000 입니다. 끝에 /를 붙이지 마세요.
- SMTP 호스트, STARTTLS 포트(기본 587), 사용자, 비밀번호 및 허가된 발신 주소를 설정하세요. SMTP 비밀번호를 소스나 배포 파일에 넣지 마세요.
- members.txt에 허용할 개인별 이메일을 한 줄에 하나씩 입력하세요. #으로 시작하는 줄은 무시합니다. 공용 메일함은 사용하지 마세요. 비어 있으면 시작되지 않습니다.

    sudo systemctl enable team-pcremote-relay
    sudo systemctl restart team-pcremote-relay
    sudo systemctl status team-pcremote-relay --no-pager
    sudo journalctl -u team-pcremote-relay -n 50 --no-pager

브라우저에서 https://relay.example.com:51000/verify 를 열어 TLS와 페이지 표시를 확인합니다. 메일 링크가 없으면 승인이 비활성화됩니다. 인증서 갱신 시 원본 인증서와 키로 설치 명령을 다시 실행한 다음 팀 서비스를 재시작합니다. 기존 설정과 DB는 유지됩니다. 재시작하면 기존 연결과 로그인 링크가 만료됩니다.

## 팀원 사용 순서

1. 제어받을 PC에서 TeamPCRemoteControl.Target-v1.0.0.exe를 열고 팀 Relay 주소(도메인만), 포트 51000, 이름, 본인 이메일을 입력합니다. **설치 / 인증**을 누른 뒤 메일 링크에서 PC의 6자리 번호를 입력해 승인합니다. 상세 내용은 TARGET-README.md 또는 소스의 Service/README.md에 있습니다.
2. 제어할 PC에서 TeamPCRemoteControl.Host-v1.0.0.exe를 열고 같은 Relay 주소와 본인 이메일을 입력합니다. **이메일 인증**을 클릭하고 메일의 PC 이름과 요청 번호가 본인 화면과 같은지 확인한 다음 링크를 열어 승인합니다. 직접 요청하지 않은 메일은 승인하지 마세요.
3. 앱에 표시된 본인의 온라인 PC를 선택하고 **원격접속**을 누릅니다. 세션 종료 시 TARGET의 Windows 잠금이 요청됩니다. 공용 PC에서는 반드시 연결을 중지하고 HOST를 종료하세요.

메일 링크는 5분간 한 번만 유효합니다. 링크 미리보기는 승인되지 않습니다. 재요청은 같은 주소와 역할 기준 30초 후 가능합니다. 메일 링크가 열리지 않으면 브라우저의 51000 접근, 도메인과 인증서, 메일 필터가 링크의 # 뒤를 제거하는지 확인하세요. 접속 IP는 내부망 TCP 경로만 변경하며 인증서와 메일 링크는 팀 도메인을 사용합니다.

## 접근 철회와 운영

팀 탈퇴 시 members.txt에서 해당 계정을 삭제하고 팀 Relay를 재시작합니다. 메일 주소를 재사용하기 전에 기존 기기도 폐기하세요. 개별 PC 폐기는 아래처럼 기기 ID를 확인하고 정확한 ID로 비활성화합니다.

    sudo sqlite3 /var/lib/team-pcremote/devices.sqlite3 'SELECT id,owner,name,enabled FROM devices;'
    sudo sqlite3 /var/lib/team-pcremote/devices.sqlite3 "UPDATE devices SET enabled=0 WHERE id='기기ID';"
    sudo systemctl restart team-pcremote-relay

DB에는 이메일, PC 이름과 ID, 기기 키의 SHA-256 해시가 있습니다. 관리자만 접근하고 별도 백업하세요. Relay는 양쪽 TLS 연결을 종단하므로 신뢰할 수 있는 서버에서만 운영합니다. 개인용 서버의 설정, 계정, 기기 키는 가져오지 않습니다. 같은 PC에 개인용과 팀용 서비스를 모두 실행하면 물리 콘솔을 공유하므로 동시 제어에 주의하세요.

## 개발 및 검증

Windows x64, .NET 8 SDK 환경에서 build.ps1을 실행하면 release/v1.0.0에 두 EXE와 server, 안내문, SHA-256 목록이 만들어집니다.

    powershell -NoProfile -ExecutionPolicy Bypass -File .\build.ps1
    dotnet run --project ServiceTests
    dotnet run --project FrameTests
    dotnet run --project FileTransferTests
    dotnet run --project CertificateTests
    python -m unittest discover -s server -v
