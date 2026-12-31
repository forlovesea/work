# Chamber Relay v0.0.1 · Ubuntu 20.04 설치 및 5인 시험

## STEP 10 · 외부 공개 전 로컬 HTTPS/WSS 시험

STEP 9 통과 후 ubuntu_server에서 `sudo bash deploy/step10-local.sh`를 실행한다. sudo로 실행하기 전 스크립트를 검토한다. 이 서버의 기존 batterywatch-ip 인증서와 최초 발급 토큰 파일이 필요하다. 토큰을 교체했거나 원문 파일을 삭제했다면 시험을 위해 기존 토큰을 복원하지 않는다.

임시 Nginx가 127.0.0.1:11443에서만 상태 조회와 상태 WS를 프록시한다. 기존 웹서버와 설정 파일은 변경하지 않는다. 기존 인증서의 IPv4 SAN과 시스템 신뢰 체인을 검사하며 TCP는 루프백으로만 연결한다. 서비스 로그인 정보나 인증서 개인키를 출력하지 않는다. 5명 상태 수신 및 하트비트 확인 후 임시 프로세스와 설정을 정리한다. 마지막 STEP 10 LOCAL PASS는 외부망, 영상, 알람 푸시 또는 제어 시험 결과가 아니다.

## STEP 9 · 격리 MQTT 통합 시험

설치된 Relay가 /readyz에서 HTTP 200을 반환하고, 로컬 Mosquitto의 chamber.passwd, chamber.acl 및 certs/chamber-ca.crt, chamber-server.crt, chamber-server.key가 준비된 서버에서 실행한다. 일반 사용자로 ubuntu_server 폴더에서 다음을 실행한다.

```bash
bash deploy/step9.sh
```

sudo 인증 이후 relay01, station01 순으로 MQTT 암호를 로컬 터미널에 입력한다. 화면에 표시되지 않는다. Ubuntu에서 unshare --net 권한, runuser, ip, ss 및 프로젝트 .venv가 필요하다. 외부 인터페이스가 없는 별도 네트워크 네임스페이스에서 같은 Mosquitto 실행 파일과 TLS·계정·ACL 파일을 읽어 임시 브로커를 구동한다. 임시 Relay와 SQLite, 인증 토큰을 사용한다. 기존 8765 서비스는 시험 전후 준비 상태만 조회한다. 운영 이력, retained 데이터, FCM 및 전원 제어를 건드리지 않는다. 네트워크 격리가 불가능하면 중단하며 운영 토픽으로 대체 시험하지 않는다.

5개 WS와 REST에서 S1/S2 누수, 45.2W, 0W, 결측, 10초 STALE, 20초 OFFLINE, 복구를 검사한다. 각 누수의 저장 ACK와 중복 제거도 점검한다. STEP 9 PASS와 종료 후 원래 /readyz 결과를 확인한다. 이 결과는 내부 통합 시험에 한정한다. 운영 Relay의 MQTT 콜백 자체와 외부 WAN, 실물 장치, 영상 및 FCM을 인증하지 않는다. tests/test_step9.py는 브로커와 시간 경과를 생략한 로컬 회귀 시험이다.

대상은 x86_64, 장치 CHAMBER_01 한 대, 사용자 5명이다. 이 폴더의 app.main이 설치 대상이다. 개발 PC의 ubuntu_server.mock은 배포하지 않는다. 기존 Android mockDebug와 Windows Simulator는 실서버용 클라이언트가 아니다.

## 1. 내려받기

일반 사용자로 새 경로에 내려받는다. GitHub 저장소가 비공개라면 권한이 있는 계정의 Git 인증을 사용한다. 토큰을 URL에 적지 않는다. Ubuntu 20.04 기본 Git의 호환성을 위해 일반 clone을 사용한다.

```bash
cd ~
git clone --depth 1 --branch main --single-branch https://github.com/forlovesea/work.git chamber-source
cd ~/chamber-source/ChamberLeakMonitor/ubuntu_server
git rev-parse HEAD
bash deploy/preflight.sh
```

Git 2.25 이상에서 저장소가 큰 경우 위의 clone 대신 아래와 같이 필요한 경로만 가져올 수 있다.

```bash
git clone --depth 1 --filter=blob:none --no-checkout -b main https://github.com/forlovesea/work.git chamber-source
cd chamber-source
git sparse-checkout init --cone
git sparse-checkout set ChamberLeakMonitor/ubuntu_server ChamberLeakMonitor/protocol
git checkout main
cd ChamberLeakMonitor/ubuntu_server
bash deploy/preflight.sh
```

기존 저장소가 있으면 변경 사항을 먼저 확인하고 깨끗한 main에서만 git pull --ff-only origin main을 사용한다.

## 2. 보안과 런타임 확인

Ubuntu 20.04의 일반 보안 지원은 2025년 5월 종료됐다. Ubuntu Pro ESM 적용과 패치 상태를 관리자에게 확인한다. Python 3.10의 upstream 지원 종료일은 2026-10-01이다. 승인된 보안 패치 공급 경로가 없는 경우 외부 공개를 보류한다. [Ubuntu](https://ubuntu.com/about/release-cycle) · [Python](https://devguide.python.org/versions/)

기본 Python 3.8과 /usr/bin/python3를 교체하지 않는다. 별도 관리되는 python3.10과 venv, ensurepip, SSL, curl, systemd가 필요하다. 없다면 설치를 중단하고 조직의 보안 패치 지원 Python 3.10 경로를 확인한다. 미승인 PPA를 추가하지 않는다. 다른 경로라면 아래 PY에 절대경로를 지정한다. /home 아래 런타임은 systemd ProtectHome 때문에 사용할 수 없다. 8765 사용 중이면 기존 서비스를 중단하지 말고 포트를 조정한다. NTP 동기화가 필요하다.

## 3. 일반 사용자로 독립 검증

```bash
PY=$(command -v python3.10)
"$PY" -m venv .venv
.venv/bin/python -m pip install --only-binary=:all: -r requirements.lock.txt
.venv/bin/python -m pip check
.venv/bin/python -m pytest -qs tests
.venv/bin/python -m pip freeze > .venv/ubuntu-verified.txt
```

시험은 임시 DB와 loopback으로만 수행한다. 실제 장치나 FCM에 전송하지 않는다. 실패하면 다음 단계로 진행하지 않는다. 고정 패키지는 Windows 3.10.11에서 시험했으며 x86_64 glibc 2.31 이하 호환 wheel 62개의 다운로드를 확인했다. 실제 Linux 실행은 현장에서 확인한다. 구형 pip가 manylinux 태그를 인식하지 못하면 3.10 환경의 승인된 pip 버전을 확인한다.

## 4. 최초 설치와 로컬 확인

deploy/install.sh 내용을 검토한 뒤 최초 1회 실행한다. 별도 chamberrelay 시스템 사용자, /opt/chamber-relay, /etc/chamber-relay, /var/lib/chamber-relay 및 systemd unit을 만든다. 기존 경로나 계정이 있으면 중단한다. 설치 중 실패 시 생성된 경로를 확인하고 임의 삭제하지 않는다. 패키지는 전용 가상환경에만 설치한다. 방화벽, 공인 포트, 기존 Nginx와 DB 설정은 변경하지 않는다.

```bash
sudo env PYTHON310="$PY" bash deploy/install.sh
sudo systemctl start chamber-relay
sudo systemctl status chamber-relay --no-pager
curl -fsS http://127.0.0.1:8765/healthz
sudo journalctl -u chamber-relay -n 50 --no-pager
```

healthz에서 ok가 true이면 프로세스가 시작됐다. MQTT 설정 전 readyz의 503은 정상이다. API는 127.0.0.1로만 바인딩한다. 기본 SQLite는 설치 점검용이다. 모의 서버와 같은 포트를 사용하지 않는다.

초기 접근 비밀은 /etc/chamber-relay/initial-tokens.json에 root 전용으로 생성되고 검증용 해시는 keys.json에 저장된다. station은 현장 Windows 한 대, operator는 제어 담당자 한 명, viewer2~viewer5는 조회 전용이다. 각 사람에게 자기 토큰만 안전하게 전달하고 비밀 저장소로 이전한다. 원문 파일을 공유하거나 Git에 올리지 않는다. 분실 시 app.setup으로 새 경로에 전체 재발급 후 keys.json을 교체하고 서비스를 재시작한다. 현재 방식은 고정 Bearer 토큰으로 내부망 시험용이다. 다중 사용자 상용 로그인, 만료·갱신·개별 폐기 및 Android Keystore 연동은 별도 작업이다.

## 5. PostgreSQL과 MQTT 구성

실제 장치 연결 전에 승인된 패치 상태의 전용 PostgreSQL과 Mosquitto TLS를 준비한다. 기존 인스턴스에 같은 이름을 재사용하지 않는다. 로컬 PostgreSQL peer 인증을 사용하는 경우 신규 역할과 DB만 아래처럼 만든다.

```bash
sudo systemctl stop chamber-relay
sudo -u postgres createuser --no-superuser --no-createdb --no-createrole chamberrelay
sudo -u postgres createdb -O chamberrelay chamberrelay
sudo -u chamberrelay psql -d chamberrelay -c 'select current_user'
sudoedit /etc/chamber-relay/relay.env
```

RELAY_DB는 한 줄만 남겨 postgresql:///chamberrelay로 변경한다. 최초 기동 시 relay_records 테이블을 생성한다. SQLite 시험 데이터가 자동 이관되지는 않는다. DB는 외부에 공개하지 않는다.

MQTT_HOST에는 TLS 인증서와 일치하는 호스트명을 넣고 MQTT_USER=relay01, MQTT_PASSWORD를 설정한다. 사설 CA만 MQTT_CA 경로를 사용한다. station01은 현장 PC의 별도 MQTT 계정이다. deploy/mosquitto.conf.example과 mosquitto.acl.example은 전용 broker용 예시다. 기존 파일을 덮어쓰지 않는다. 전용 신규 패스워드 파일만 mosquitto_passwd -c로 최초 생성하며 두 번째 사용자부터 -c를 사용하지 않는다. 브로커가 인증서와 파일을 읽을 수 있는지, 익명 접속 차단 및 ACL을 확인한다. API 서버에 RTSP/Tapo 암호를 저장하지 않는다.

CONTROL=no 및 REMOTE_ON=no를 유지한다. 승인된 시험부하, 실제 Windows readback·만료·중복 차단, 현장 차단 수단과 사고 후 복구 승인 절차가 검증되기 전에는 활성화하지 않는다. 원격 ON은 별도 복구 승인 기능 보완 전 사용하지 않는다.

```bash
sudo systemctl restart chamber-relay
bash deploy/verify.sh
sudo systemctl enable chamber-relay
```

readyz가 200이어도 online=false이면 아직 현장 status를 받지 못했다. 가능하면 새 장치 연결 전 MQTT 구독 권한과 station 발행을 독립적으로 확인한다.

## 6. 5명 연결 계약과 성능

- API는 단일 worker로 실행한다. 구독과 영상 큐가 프로세스 메모리에 있다. 여러 worker를 켜면 분배되지 않는다. 외부 연결은 승인된 TLS 또는 VPN에서만 허용한다. deploy/nginx.conf.example은 전용 HTTPS server의 일부로 사용하며 적용 전 nginx -t와 기존 서비스 충돌 점검이 필요하다. 8765, DB, 카메라 포트를 인터넷에 열지 않는다.
- REST와 WSS는 Authorization 헤더에 Bearer와 토큰을 넣는다. GET /api/v1/devices/CHAMBER_01/state 후 /api/v1/ws/state에 접속한다. 재접속 때 상태 및 /events를 다시 읽는다. 새 status가 20초 없으면 offline, 계측 10초 경과 시 STALE이다. Windows는 5초 이내 주기로 새 state_seq의 status를 보내야 한다. retained 메시지는 현재 상태로 인정하지 않는다.
- POST /api/v1/devices/CHAMBER_01/video/sessions 응답의 viewer_ws_url을 WSS 호스트에 연결한다. 영상 전용 token을 사용하고 60초마다 텍스트 lease를 전송한다. 120초 후 만료되며 사용자당 동시 한 세션이다. DELETE /api/v1/devices/CHAMBER_01/video/sessions/{session_id}로 종료한다.
- 첫 시청자가 MQTT video/request의 open을 발생시킨다. 현장 PC가 video_session_id로 /api/v1/ws/video/publish/{video_session_id}에 station 토큰으로 한 번 접속한다. renew로 연장하고 마지막 시청자가 나가면 close한다. 프레임은 big endian uint64 seq와 uint64 Windows 수신 UTC ms 뒤 JPEG를 붙인다. 전체 1MiB 이하, 3~5fps. 오래된 프레임은 버린다. 40KB × 5fps 기준 업로드 약 1.6Mbps, 서버 송출 5명 합계 약 8Mbps에 TLS 및 네트워크 여유가 추가된다.
- 누수는 MQTT event를 영속 저장한 뒤 event/ack하고 상태 채널에 incident를 전달한다. operator의 POST /api/v1/incidents/{event_id}/ack는 센서를 DRY로 바꾸지 않는다. 기본 FCM 비활성. 실앱과 승인된 Firebase 환경을 준비한 뒤 서비스 계정 파일을 root:chamberrelay 0640으로 보호하고 GOOGLE_APPLICATION_CREDENTIALS를 설정한다. POST /api/v1/push/tokens에 token을 등록한다. 사용자당 한 기기다. 미확인 누수에 한해 5분 안에 재시도한다. 실제 잠금화면과 절전 중 수신 시간은 기기별 확인이 필요하다.
- 제어는 operator만 가능하다. POST /api/v1/devices/CHAMBER_01/power/commands에 Idempotency-Key와 desired, reason, confirmed=true가 필요하다. 202 접수 후 command_result를 확인한다. 동시에 한 건만 허용하며 10초 이내 readback이 없으면 UNKNOWN으로 남긴다. 자동 재전송하지 않는다. 장치 측에서도 만료 및 안전조건을 독립 검증해야 한다.
- [OpenAPI](relay-openapi.json)와 ../protocol/schemas를 참고한다. 실제 휴대폰 5대, WAN, MQTT, PostgreSQL, FCM, 장시간 시험은 아직 수행하지 않았다. 앱의 로컬 경보와 배경 알림은 별도 실앱 작업이 필요하다.

## 7. 백업, 갱신, 복구

PostgreSQL 백업은 접근이 제한된 위치에서 umask 077 후 sudo -u postgres pg_dump -Fc chamberrelay > chamberrelay.dump 로 생성한다. 비밀 설정은 별도로 암호화해 보관한다. 복구는 새 격리 DB에서 pg_restore --exit-on-error로 검증 후 서비스를 정지하고 RELAY_DB를 전환한다. 기존 운영 DB를 덮어쓰지 않는다. 설치본은 소스와 별개이므로 git pull만으로 서비스가 변경되지 않는다. 갱신 전 git rev-parse HEAD와 기존 /opt/chamber-relay 및 설정을 보관하고 동일 절대경로로 되돌릴 수 있게 한다. 오류 발생 시 서비스를 중단하고 이전 코드·환경·호환 DB를 복원한 뒤 verify.sh로 확인한다.
