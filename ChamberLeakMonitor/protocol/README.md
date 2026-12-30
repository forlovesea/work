# v1
docs/SPEC.md 6장 및 9장의 예시를 기반으로 python protocol/generate.py로 JSON Schema와 fixture를 갱신한다. UART는 JSON 원본에 CCITT-FALSE CRC를 적용하고 CRLF 포함 512바이트로 제한한다. status.power와 REST data.power, WS data.power는 같은 형식이다. VALID만 현재 W를 가진다. 제어 성공은 별도 출력 재조회로 판정한다. command와 ACK는 command_id, event와 저장 확인은 event_id로 연결한다. 형식 검증과 별도로 만료, 세션, 시간 순서, 권한을 수신 측에서 검증해야 한다.
