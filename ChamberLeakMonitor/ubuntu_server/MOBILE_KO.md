# Android 직접 접속 준비 · 읽기 전용 시험판

## STEP 10-6 · 모바일 TLS 격리 시험

Ubuntu 설치본 적용 후 ubuntu_server 폴더에서 일반 사용자로 `bash deploy/step10-mobile-tls.sh`를 실행한다. sudo는 별도 네트워크 공간과 임시 Nginx 구동에만 사용한다. 운영 Relay는 시작 전과 종료 후 /readyz로 확인한다. 기존 batterywatch-ip 인증서의 IPv4 SAN과 신뢰 체인을 검사하고 임시 Relay, 메모리 DB 및 임시 사용자 5명으로 등록, 조회, WSS 누수 수신, 갱신, 로그아웃, 기기 폐기와 다른 계정의 세션 유지를 검사한다. 운영 계정, MQTT, 실제 제어 및 FCM은 사용하지 않는다. 11443은 격리된 루프백에서만 열린다. STEP 10 MOBILE TLS PASS는 인터넷이나 실제 기기에서의 성공을 뜻하지 않는다.

사내 노트북용 OpenVPN은 유지한다. Android에는 별도 VPN 앱을 요구하지 않는다. 휴대폰은 HTTPS와 WSS로만 통신하고 MQTT, RTSP, 카메라 계정 및 초기 관리 토큰은 전달하지 않는다. 현재 단계는 서버 코드 시험이다. v0.0.1 모의 APK에는 아래 기능이 없다.

## 기존 서버에 영향을 주지 않는 회귀 시험

ubuntu_server에서 일반 사용자로 실행한다.

```bash
.venv/bin/python -m pytest -q tests/test_mobile.py
```

5명 등록과 상태 WS, 코드 재사용 거부, 재시작, 갱신 토큰 교체, 로그아웃, 기기 폐기를 임시 DB와 모의 계정으로 시험한다. 인터넷 포트를 열거나 systemd를 재시작하지 않는다. git pull만으로 /opt/chamber-relay 설치본이 변경되지 않는다.

## 앱 연결 계약

- 사용자 operator, viewer2, viewer3, viewer4, viewer5에 각각 기기 하나를 등록한다. operator도 이 경로에서는 조회 권한만 있다.
- 관리자가 발급한 일회용 코드는 10분 후 만료된다. POST /mobile/v1/enroll의 Authorization 헤더에 Bearer와 코드를 넣는다. 성공하면 user, access_token, refresh_token, expires_in(초), refresh_until(Unix 초)을 반환한다.
- access_token은 최대 15분이다. GET /mobile/v1/state, GET /mobile/v1/events 및 WSS /mobile/v1/ws/state에 Bearer 헤더를 사용한다. 토큰을 URL에 넣지 않는다.
- refresh_token은 최초 등록부터 최대 30일이다. POST /mobile/v1/refresh에 refresh_token을 Bearer로 보내면 두 토큰을 모두 교체한다. 동시 갱신 금지. 갱신 후 새 토큰을 Keystore로 보호하고 WS를 재연결해 상태와 최근 이력을 다시 읽는다. 이전 토큰은 즉시 무효가 된다.
- POST /mobile/v1/logout에 현재 access_token을 보내면 해당 기기 세션을 폐기한다. 다시 등록하려면 관리자가 새 코드를 발급해야 한다. 관리자 재발급 및 폐기도 기존 세션을 무효화한다. DB와 등록 파일을 함께 보호하고 백업한다.
- 구독 메시지는 state, incident, heartbeat로 제한한다. 앱이 종료된 상태의 푸시, 영상 및 제어는 이 라우트에 포함하지 않았다.

## 배포 준비 사항

초기 설치본 c5ab2202에만 적용한다. git pull 후 ubuntu_server에서 아래 명령을 순서대로 실행한다. 첫 명령은 서비스와 파일 버전을 확인한다. CHECK PASS이면 짧은 Relay 재시작이 가능한 시간에 두 번째 명령으로 적용한다.

```bash
sudo /opt/chamber-relay/venv/bin/python -I deploy/step10_mobile.py
sudo /opt/chamber-relay/venv/bin/python -I deploy/step10_mobile.py --apply
```

기존 main.py와 relay.env는 /var/backups/chamber-relay 하위 root 전용 경로에 보관한다. 설정 파일에는 비밀번호가 있으므로 공유하지 않는다. 재시작 후 준비 상태 또는 비인증 접근 차단 검사가 실패하면 기존 파일 복원과 재시작을 시도한다. 전원 차단이나 강제 종료 시 수동 복구가 필요할 수 있다. DB, MQTT 설정, Nginx, 방화벽은 수정하지 않는다. 적용 후 외부 공개 없이 로컬 REST의 인증 요구 여부만 검사한다. 기존 코드와 새 설치본의 버전이 다르면 자동 설치를 중단한다.

MOBILE_DIR이 없으면 모바일 인증은 비활성이다. 추후 설치본과 별도 시험 환경을 동기화한 뒤 chamberrelay만 읽고 쓰는 등록 경로를 사용한다. 예를 들어 /var/lib/chamber-relay/mobile을 MOBILE_DIR에 지정한다. 같은 경로와 서비스 계정으로 app.mobile 모듈을 실행해 관리한다. 아래 예시는 업데이트가 적용된 서버에서만 쓸 수 있으며 재발급은 기존 휴대폰 연결을 해제한다.

```bash
cd /opt/chamber-relay/ubuntu_server
sudo -u chamberrelay env MOBILE_DIR=/var/lib/chamber-relay/mobile ../venv/bin/python -m app.mobile viewer2
sudo -u chamberrelay env MOBILE_DIR=/var/lib/chamber-relay/mobile ../venv/bin/python -m app.mobile viewer2 --revoke
```

첫 명령은 등록, 두 번째는 분실 시 폐기다. 연속으로 실행하지 않는다. 등록 코드는 사용 당사자에게만 안전하게 전달한다.

deploy/mobile-local.conf.example은 시험용 Nginx 설정이며 루프백 전용이다. STEP 10 임시 프록시와 동시에 사용하지 않는다. 기존 범용 /api/v1 프록시는 외부 공개하지 않는다. 모바일 외부 공개 전 OS 및 Python 보안 패치 공급, 인증서 갱신 후 재적용, 요청 제한, 토큰 분실 대응, 실제 Android 앱과 외부망 시험을 별도로 검증한다. 이 작업으로 공인 포트, 방화벽, 기존 웹서비스, OpenVPN은 변경되지 않는다.
