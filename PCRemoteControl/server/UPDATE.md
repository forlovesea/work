# 운영 Relay 업데이트 — PCRemoteControl v0.3.6

이 절차는 `server/install.sh`로 설치한 Linux 서버(`/opt/pcremote`, `pcremote-relay.service`) 기준입니다.
HOST/TARGET도 v0.3.6으로 업데이트해야 파일 전송을 사용할 수 있습니다.
서비스 재시작 시 현재 원격접속은 끊어지므로 작업과 파일 전송을 먼저 종료하세요.

## 1. 코드 가져오기와 테스트

기존 작업 사본과 섞이지 않게 새 디렉터리에 받습니다. Python 3.8 이상이 필요합니다.

```sh
git clone --depth 1 --single-branch --branch pcremotecontrol-v0.3.6 \
  https://github.com/forlovesea/work.git pcremotecontrol-v0.3.6
cd pcremotecontrol-v0.3.6/PCRemoteControl
python3 -m py_compile server/relay.py
(cd server && python3 -m unittest -v test_relay.py)
sudo systemctl cat pcremote-relay
```

마지막 명령에서 실제 실행 파일이 `/opt/pcremote/relay.py`인지 확인합니다.
다르게 설치한 서버는 해당 실행 경로와 서비스 이름을 사용하세요.

## 2. 백업 후 적용

다음 명령은 코드만 교체합니다. `/etc/pcremote/relay.env`, TLS 인증서·키,
`PCREMOTE_TARGET_KEYS_FILE`로 지정한 기기 키 목록과 systemd 설정은 변경하지 않습니다.

```sh
sudo cp -p /opt/pcremote/relay.py /opt/pcremote/relay.py.pre-v0.3.6
sudo install -o root -g root -m 644 server/relay.py /opt/pcremote/relay.py.next
sudo mv /opt/pcremote/relay.py.next /opt/pcremote/relay.py
sudo systemctl restart pcremote-relay
sudo systemctl is-active pcremote-relay
sudo journalctl -u pcremote-relay -n 50 --no-pager
```

정상 실행 후 HOST/TARGET v0.3.6으로 새로 인증하고 접속합니다.
서버 재시작 이전의 메모리 복구 토큰은 만료되므로 일반 클라이언트는 이메일 인증이 다시 필요합니다.
파일 전송은 기존 TCP 61000/TLS 연결을 사용하며 추가 포트는 없습니다.

## 3. 동작 확인

1. HOST에서 TARGET 접속 후 **파일 업로드 / 다운로드** 버튼이 활성화되는지 확인합니다.
2. 작은 파일을 업로드하고 다시 다운로드해 원본과 SHA-256을 비교합니다.
3. 동명 업로드 시 기존 파일이 보존되는지, 전송 취소와 접속 종료 후 미완료 파일이 정리되는지 확인합니다.
4. 원격접속 재시도 및 최종 종료 시 TARGET 잠금도 확인합니다.

공유 폴더 위치, 파일당 100GB 제한, 중단 시 재전송 및 강제 종료 시 임시 파일 제한은
[프로젝트 README](../README.md)의 v0.3.6 항목을 참고하세요.

## 문제 발생 시 롤백

```sh
sudo test -f /opt/pcremote/relay.py.pre-v0.3.6
sudo install -o root -g root -m 644 /opt/pcremote/relay.py.pre-v0.3.6 /opt/pcremote/relay.py.next
sudo mv /opt/pcremote/relay.py.next /opt/pcremote/relay.py
sudo systemctl restart pcremote-relay
sudo systemctl is-active pcremote-relay
```

구버전 Relay로 롤백하면 파일 전송 기능은 비활성화됩니다.
이 문서와 코드를 GitHub에 올리는 작업 자체는 운영 서버에 접속하거나 서비스를 재시작하지 않습니다.
