# PCRemoteControl 문서

현재 제품은 **v0.4.3**, Word 설치·실행·관리 매뉴얼은 **v0.4.1** 기준입니다. v0.4.3 화질 개선은 루트 README를, v0.4.2에서 추가된 TARGET 서비스의 내부 IP 접속 및 외부 통신 차단 환경의 설정은 [서비스 안내](../Service/README.md)를 따르세요. 개발 상세 설계서는 v0.3.9 기준이며 최신 변경은 README와 소스를 함께 확인하세요.

- [설치·실행·관리 매뉴얼](./PCRemoteControl_설치_실행_관리_매뉴얼.docx): Relay, 일반 HOST/TARGET, TARGET 서비스, Watchdog, 파일 전송 및 장애 대응
- [개발 상세 설계서 v0.3.9](./PCRemoteControl-v0.3.9-개발상세설계서.docx): 구성, 인증, 프로토콜, 파일 전송, 서비스 경계와 검증

과거 설계 문서는 현재 동작의 기준 문서가 아닙니다.

Word 파일을 다시 만들려면 Python과 `python-docx`가 설치된 Windows 개발 환경에서 다음 명령을 실행합니다.

```powershell
python .\docs\build_manual.py
python .\docs\build_design.py
```

Relay 운영 시에는 현재 코드의 `server\install.sh`, `server\relay.py`, `Service\README.md`도 함께 확인합니다. 과거 버전용 절차를 현재 배포에 그대로 적용하지 마세요.
