# Relay 로컬 모의 서버
Windows Python 3.10에서 시험한 FastAPI 앱이다. 운영 인증과 영구 DB가 없다. 반드시 127.0.0.1에서 단일 worker로 실행한다. Windows 전용 잠금 파일을 Ubuntu에 적용하지 않는다.
POST /simulate 에서 s1, s2, meter를 지정하고 /api/v1/devices/CHAMBER_01/state 와 /ws를 확인한다. POST power/commands는 X-Mock-Role 헤더 operator와 Idempotency-Key가 필요하다. 헤더는 모의 입력일 뿐 인증 수단이 아니다. POST /simulate/readback/{key}가 모의 결과를 확정한다. 서버 종료 시 상태는 삭제된다.
openapi.json은 구현된 모의 API에 한정한다. 외부 공개, 실제 FCM, MQTT 명령, 영상 및 계정 데이터 입력 금지.
