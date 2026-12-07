# PCRemoteControl 문서

현재 제품 버전은 **v0.3.9**입니다. 아래 두 Word 파일을 현재 운영·개발 문서로 사용하세요.

- [설치·실행·관리 매뉴얼](./PCRemoteControl_설치_실행_관리_매뉴얼.docx): Relay, 일반 HOST/TARGET, TARGET 서비스, Watchdog, 파일 전송 및 장애 대응
- [개발 상세 설계서 v0.3.9](./PCRemoteControl-v0.3.9-개발상세설계서.docx): 구성, 인증, 프로토콜, 파일 전송, 서비스 경계와 검증

이전 설계 문서 [v0.1.2 개발 상세 설계서](./PCRemoteControl-v0.1.2-개발상세설계서.docx)는 기록 보존용이며 현재 동작의 기준 문서가 아닙니다.

Word 파일을 다시 만들려면 Python과 `python-docx`가 설치된 Windows 개발 환경에서 다음 명령을 실행합니다.

```powershell
python .\docs\build_manual.py
python .\docs\build_design.py
```

Relay 운영 시에는 현재 코드의 `server\install.sh`, `server\relay.py`, `Service\README.md`도 함께 확인합니다. 과거 버전용 절차를 현재 배포에 그대로 적용하지 마세요.
