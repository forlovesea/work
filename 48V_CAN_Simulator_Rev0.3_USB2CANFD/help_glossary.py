# -*- coding: utf-8 -*-
"""Display-only terminology; wire message names remain unchanged."""
import re

TERMS = {
    'HB': ('Heartbeat', '생존 확인 요청. 정류기가 500ms마다 배터리에 송신합니다 (0x101).'),
    'HBR': ('Heartbeat Response', '생존 확인 응답. 배터리가 HB의 카운터를 되돌려 보냅니다 (0x111).'),
    'CAN': ('Controller Area Network', '장비 사이의 직렬 통신 버스.'),
    'BMS': ('Battery Management System', '배터리 관리 시스템. 보호 및 충·방전 허가를 관리합니다.'),
    'CMD': ('Command', '충·방전 허가/금지 및 경보 재평가 명령 (0x121).'),
    'ACK': ('Acknowledgment', '명령 또는 조회 수락/거절 응답 (0x141). CAN 하드웨어 ACK와 구분합니다.'),
    'REQ': ('Request', '지정한 상태 데이터의 즉시 조회 요청 (0x201).'),
    'STAT': ('Status', '팩 전압, 전류, SOC, SOH, 잔여 용량 (0x181).'),
    'LIM': ('Limit', '충·방전 전압 및 전류 허용 한계 (0x1A1).'),
    'THERM': ('Thermal', '최고/최저 셀 전압과 온도 (0x1C1).'),
    'STATE': ('State', '운전 모드, 허가 및 접점 상태 (0x1E1). 축약어가 아닌 메시지 이름입니다.'),
    'ALM': ('Alarm', '경보, 보호 및 고장 비트맵 (0x161).'),
    'INFO': ('Information', '제품 정보: FW 버전, 셀 수, 정격 용량, 공칭 전압 (0x221).'),
    'SOC': ('State of Charge', '충전율(%). 현재 남은 충전량의 비율을 나타내는 시험값.'),
    'SOH': ('State of Health', '건강도(%). 배터리 열화 상태를 나타내는 시험값.'),
    'FW': ('Firmware', '배터리 펌웨어 버전의 시험 입력값. 시뮬레이터 SW 버전과 별개입니다.'),
    'SW': ('Software', '시뮬레이터 프로그램 자체의 버전.'),
    'AC': ('Alternating Current', '교류 전원. AC 정전은 상용 교류 전원 차단 상황을 뜻합니다.'),
    'DC': ('Direct Current', '직류 전원.'),
    'RTT': ('Round Trip Time', 'HB 송신부터 HBR 응답까지의 왕복 시간(ms).'),
    'DLC': ('Data Length Code', 'CAN 프레임 데이터 길이 코드. 본 프로토콜은 8바이트 사용.'),
    'ID': ('Identifier', 'CAN 메시지 식별자. 본 프로토콜은 11비트 표준 ID 사용.'),
    'COM': ('Communications Port', 'Windows 직렬 통신 포트 명칭. 예: COM48.'),
    'USB': ('Universal Serial Bus', 'PC와 USB2CANFD 어댑터를 연결하는 인터페이스.'),
    'CAN FD': ('CAN Flexible Data-Rate', '확장 CAN 방식. 현재 시뮬레이터는 어댑터를 Classical CAN 모드로 사용합니다.'),
    'SLCAN': ('Serial Line CAN', '직렬 포트에서 ASCII 문자로 CAN 프레임을 송수신하는 방식.'),
    'USB2CANFD': ('USB to CAN FD', 'USB-CAN 변환 어댑터 제품 표기. 현재 Classical CAN 통신에 사용합니다.'),
    'ASCII': ('American Standard Code for Information Interchange', '문자 인코딩 규격. SLCAN은 문자 형식 프레임을 사용합니다.'),
    'N/A': ('Not Available', '값이 없거나 무효임을 표시합니다. 숫자 0과 다릅니다.'),
    'TX': ('Transmit', '송신.'), 'RX': ('Receive', '수신.'),
    'ERR': ('Error', '오류.'), 'SYS': ('System', '시스템 이벤트.'),
    'CSV': ('Comma-Separated Values', '쉼표로 구분된 로그 파일 형식.'),
    'LED': ('Light-Emitting Diode', '상단 상태 표시등(화면 표시).'),
    'UI': ('User Interface', '사용자 조작 화면.'),
    'Seq': ('Sequence', '요청/응답을 대응시키는 순번.'),
    'ΔT': ('Delta Temperature', '온도 차이. Indoor 조건에서 관련 보호 비트를 반영합니다.'),
    'kbps': ('kilobits per second', '초당 1,000비트 단위 통신 속도.'),
    'ms': ('milliseconds', '밀리초. 1초는 1,000ms.'),
    'Ah': ('Ampere-hour', '전하 용량 단위(암페어시).'),
    'mV': ('millivolt', '밀리볼트. 1V는 1,000mV.'),
    'V': ('volt', '전압 단위.'), 'A': ('ampere', '전류 단위.'),
    'MB': ('megabyte', '이 프로그램의 로그 제한은 5,000,000바이트입니다.'),
}
# Only expand unambiguous standalone tokens, never inside identifiers or hex values.
PATTERN = re.compile(r'(?<![A-Za-z0-9_])(' + '|'.join(re.escape(k) for k in sorted(TERMS,key=len,reverse=True) if k not in {'A','V','ms','mV','Ah','MB','kbps','ID'}) + r')(?![A-Za-z0-9_])')

def glossary_sections(sections):
    seen=set()
    def expand(value):
        def sub(m):
            k=m.group(0)
            if k in seen: return k
            seen.add(k)
            return f'{k} ({TERMS[k][0]})'
        return PATTERN.sub(sub,value)
    expanded=[]
    for title, entries in sections:
        expanded.append((title, [(expand(t), expand(d)) for t,d in entries]))
    expanded.append(('약어 / 영문 용어 사전', [(f'{k} ({v[0]})',v[1]) for k,v in TERMS.items()]))
    return expanded
