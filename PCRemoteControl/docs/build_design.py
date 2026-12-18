"""Build the Korean v0.3.9 detailed design document with python-docx."""
from pathlib import Path

from docx import Document
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor


ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "PCRemoteControl-v0.3.9-개발상세설계서.docx"
NAVY = "17365D"
BLUE = "2878A5"
TEAL = "188A8A"
INK = "243447"
PALE = "EAF1F7"
ALT = "F5F8FB"
LINE = "CCD6E0"

d = Document()
section = d.sections[0]
section.page_width, section.page_height = Cm(21), Cm(29.7)
section.top_margin = section.bottom_margin = Cm(1.7)
section.left_margin = section.right_margin = Cm(2)
for name in ("Normal", "Title", "Subtitle", "Heading 1", "Heading 2"):
    style = d.styles[name]
    style.font.name = "맑은 고딕"
    style.element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), "맑은 고딕")
    style.font.color.rgb = RGBColor.from_string(INK)
d.styles["Normal"].font.size = Pt(9.5)
d.styles["Normal"].paragraph_format.space_after = Pt(6)
d.styles["Normal"].paragraph_format.line_spacing = 1.12
d.styles["Title"].font.size = Pt(27)
d.styles["Title"].font.color.rgb = RGBColor.from_string(NAVY)
d.styles["Heading 1"].font.size = Pt(17)
d.styles["Heading 1"].font.color.rgb = RGBColor.from_string(NAVY)
d.styles["Heading 2"].font.size = Pt(11.5)
d.styles["Heading 2"].font.color.rgb = RGBColor.from_string(BLUE)

footer = section.footer.paragraphs[0]
footer.alignment = WD_ALIGN_PARAGRAPH.RIGHT
footer.add_run("PCRemoteControl 설계서 v0.3.9  |  ")
page_field = OxmlElement("w:fldSimple")
page_field.set(qn("w:instr"), "PAGE")
footer._p.append(page_field)


def shade(cell, fill):
    props = cell._tc.get_or_add_tcPr()
    element = OxmlElement("w:shd")
    element.set(qn("w:fill"), fill)
    props.append(element)


def set_cell_text(cell, text, *, size=8.5, bold=False, color=INK, align=None):
    cell.text = str(text)
    cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
    for paragraph in cell.paragraphs:
        paragraph.paragraph_format.space_after = Pt(2)
        paragraph.paragraph_format.space_before = Pt(2)
        if align is not None:
            paragraph.alignment = align
        for run in paragraph.runs:
            run.font.name = "맑은 고딕"
            run._element.get_or_add_rPr().rFonts.set(qn("w:eastAsia"), "맑은 고딕")
            run.font.size = Pt(size)
            run.font.bold = bold
            run.font.color.rgb = RGBColor.from_string(color)


def set_cell_borders(cell):
    props = cell._tc.get_or_add_tcPr()
    borders = OxmlElement("w:tcBorders")
    for side in ("top", "bottom", "left", "right"):
        edge = OxmlElement("w:" + side)
        edge.set(qn("w:val"), "single")
        edge.set(qn("w:sz"), "4")
        edge.set(qn("w:color"), LINE)
        borders.append(edge)
    props.append(borders)


def p(text):
    return d.add_paragraph(text)


def bullet(text):
    return d.add_paragraph(text, "List Bullet")


def h(text):
    d.add_heading(text, 2)


def page(title):
    d.add_page_break()
    d.add_heading(title, 1)


def code(text):
    for line in text.strip("\n").splitlines():
        paragraph = d.add_paragraph()
        paragraph.paragraph_format.left_indent = Cm(0.18)
        paragraph.paragraph_format.space_after = Pt(1)
        paragraph.paragraph_format.line_spacing = 1
        props = paragraph._p.get_or_add_pPr()
        background = OxmlElement("w:shd")
        background.set(qn("w:fill"), "F1F4F7")
        props.append(background)
        run = paragraph.add_run(line)
        run.font.name = "Consolas"
        run.font.size = Pt(8)
        run.font.color.rgb = RGBColor.from_string("263746")


def table(headers, rows, widths):
    t = d.add_table(rows=1, cols=len(headers))
    t.autofit = False
    t.alignment = 1
    for col, width in zip(t.columns, widths):
        col.width = Cm(width)
    for index, (cell, label) in enumerate(zip(t.rows[0].cells, headers)):
        cell.width = Cm(widths[index])
        set_cell_text(cell, label, size=8.7, bold=True, color="FFFFFF")
        shade(cell, NAVY)
        set_cell_borders(cell)
    for row_index, values in enumerate(rows):
        cells = t.add_row().cells
        for col_index, (cell, value) in enumerate(zip(cells, values)):
            cell.width = Cm(widths[col_index])
            set_cell_text(cell, value)
            if row_index % 2 == 1:
                shade(cell, ALT)
            set_cell_borders(cell)
        t.rows[-1]._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
    t.rows[0]._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))
    d.add_paragraph().paragraph_format.space_after = Pt(1)
    return t


def diagram(nodes, arrows, caption):
    t = d.add_table(rows=1, cols=len(nodes) * 2 - 1)
    t.autofit = False
    t.alignment = 1
    total_width = 17
    arrow_width = min(2.15, total_width * 0.16)
    node_width = (total_width - arrow_width * len(arrows)) / len(nodes)
    for index, cell in enumerate(t.rows[0].cells):
        if index % 2 == 0:
            node_index = index // 2
            cell.width = Cm(node_width)
            set_cell_text(cell, nodes[node_index], size=9, bold=True, color="FFFFFF",
                          align=WD_ALIGN_PARAGRAPH.CENTER)
            shade(cell, NAVY if node_index % 2 == 0 else TEAL)
        else:
            arrow_index = index // 2
            cell.width = Cm(arrow_width)
            set_cell_text(cell, arrows[arrow_index], size=8, bold=True, color=BLUE,
                          align=WD_ALIGN_PARAGRAPH.CENTER)
            shade(cell, PALE)
        set_cell_borders(cell)
    caption_paragraph = d.add_paragraph(caption)
    caption_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    caption_paragraph.paragraph_format.space_after = Pt(6)
    for run in caption_paragraph.runs:
        run.italic = True
        run.font.size = Pt(8)
        run.font.color.rgb = RGBColor.from_string("657789")


def callout(text, fill="FFF4D6"):
    t = d.add_table(rows=1, cols=1)
    cell = t.cell(0, 0)
    set_cell_text(cell, text, size=9, color=INK)
    shade(cell, fill)
    set_cell_borders(cell)
    d.add_paragraph().paragraph_format.space_after = Pt(1)


d.add_paragraph("PCRemoteControl", "Title")
d.add_paragraph("개발 상세 설계서", "Subtitle")
p("설계 기준 제품 버전 v0.3.9  |  문서 확인일 2026년 12월 7일")
p("이 문서는 Windows HOST/TARGET 클라이언트, TARGET Windows 서비스, 파일 전송, Watchdog 및 Python TLS Relay의 구현 책임·통신·상태·보안 경계를 설명합니다. 코드 및 테스트 프로젝트가 현재 기준이며, 운영 인수 시험은 배포 환경에서 별도로 수행해야 합니다.")
callout("핵심 구조: TLS Relay는 인증과 메시지를 중계합니다. 일반 클라이언트는 비밀번호/이메일 인증, 서비스 TARGET은 등록 키 인증, 미디어와 파일 전송은 기능 협상 결과에 따릅니다.", "E4F2F1")
h("목차")
table(
    ["장", "주제"],
    [
        ["1–2", "목적·범위, 논리 구성 및 컴포넌트"],
        ["3–4", "인증·신뢰 경계, 프로토콜과 메시지 프레이밍"],
        ["5–6", "미디어, 입력, 파일 전송 및 디렉터리 보안"],
        ["7–8", "서비스 TARGET, 세션 수명주기, 재접속과 오류"],
        ["9–10", "구성·배포, 테스트 및 운영 검증"],
    ],
    [3.0, 14.0],
)
diagram(
    ["HOST\n.NET 8 WinForms", "Relay\nPython asyncio/TLS", "TARGET\n.NET 8 WinForms"],
    ["TLS/TCP 61000 ↔", "TLS/TCP 61000 ↔"],
    "일반 원격 세션의 제어 경로. 화면 미디어는 협상에 따라 TLS Relay 또는 WebRTC를 사용합니다.",
)

page("1. 설계 범위와 핵심 품질 속성")
h("포함 범위")
bullet("Windows x64 클라이언트가 HOST 또는 일반 TARGET 역할로 Relay에 TLS 연결합니다.")
bullet("공통 비밀번호와 이메일 코드, 또는 사전 등록한 서비스 TARGET 기기 키를 사용해 인증합니다.")
bullet("화면 프레임, 원격 입력, 클립보드 화면 복사, 원격 파일 전송 및 제한된 세션 재접속을 제공합니다.")
bullet("별도 Windows 서비스는 LocalSystem 특권과 별도 콘솔 작업 프로세스를 조합해 서비스 TARGET을 운영합니다.")
bullet("Watchdog는 일반 TARGET 앱의 종료/응답 상태를 감시하지만 서비스·전원·네트워크 전체 복구 대체재는 아닙니다.")
h("제품 및 기술 기준")
table(
    ["항목", "기준"],
    [
        ["제품 버전", "v0.3.9"],
        ["클라이언트/서비스", ".NET 8, Windows x64, WinForms"],
        ["Relay", "Python 3.8+, 표준 라이브러리, asyncio, TLS"],
        ["전송", "4-byte big-endian length + UTF-8 JSON object, 최대 payload 8 MiB"],
        ["파일 협상 식별자", "chunks-v1"],
        ["미디어 협상", "relay-jpeg 기본, 양측 선택 시 webrtc-v1"],
    ],
    [5.0, 12.0],
)
h("설계상 제한")
p("Relay는 신뢰 경계 내부에 있습니다. HOST-Relay와 TARGET-Relay는 TLS로 보호되지만 Relay가 메시지를 중계하기 위해 복호화하므로 종단간 암호화는 아닙니다. 기본 권한 모델은 공통 비밀번호 기반이며 사용자별 계정/역할 인가, 감사 이력 또는 TARGET별 HOST 허가 목록은 제공하지 않습니다.")

page("2. 아키텍처와 컴포넌트")
diagram(
    ["HOST UI\n제어·파일 UI", "Relay\n인증·세션 중계", "TARGET 앱/서비스\n캡처·입력·파일"],
    ["TLS JSON ↔", "TLS JSON ↔"],
    "제어·파일 메시지는 기존 TLS Relay 연결을 공유합니다. 파일 전송은 별도 포트를 열지 않습니다.",
)
table(
    ["구성 요소", "책임 및 중요 경계"],
    [
        ["Client/MainForm.cs", "역할/설정, 연결 수명, 목록, pairing, 타이머, 모니터/미디어 선택 및 사용자 상태"],
        ["Client/Connection.cs", "TLS 인증서 검증, hello/이메일 인증, 길이 프레이밍, 송신 직렬화와 응답"],
        ["Client/Desktop.cs 및 FrameCodec.cs", "화면 캡처·변환, JPEG 코덱, 좌표 변환, SendInput 및 눌린 입력 해제"],
        ["Client/FileTransfer.cs / FileTransferForm.cs", "chunks-v1, 페이지 목록, 업/다운로드, 경로 검사, 진행/취소 UI"],
        ["Client/WebRtcSession.cs", "선택형 WebRTC VP8 미디어 연결, FFmpeg 기반 인코딩/디코딩 및 장애 전달"],
        ["Service/TargetService.cs", "기기 키 인증, Relay 연결/페어링, 잠금 데스크톱 제어 및 파일 전송"],
        ["Service/WorkerBroker.cs / DesktopWorker.cs", "세션 사용자 작업 프로세스와 Named Pipe IPC, 캡처·입력 요청 전달"],
        ["Service/ServiceManagerForm.cs", "관리 UI, 사용자 지정 공유 폴더, 서비스 작업 및 등록 JSON 복사 안내"],
        ["Watchdog/Program.cs", "자기 실행 TARGET 프로세스 복구, health 상태/로그 관리"],
        ["server/relay.py", "TLS peer 수용, 인증, TARGET 등록, pairing, capability 선택과 짝 메시지 중계"],
    ],
    [5.2, 11.8],
)
h("서버의 인메모리 상태")
p("Relay는 연결된 peers, online targets, pair 관계, 이메일 발송 제한, IP별 실패 제한 및 재개 토큰을 프로세스 메모리에 둡니다. Relay 프로세스 재시작은 모든 연결·pair·재개 토큰을 종료합니다. 서비스 TARGET은 이후 device key로 재접속할 수 있지만 기존 HOST 세션을 복원하지는 않습니다.")

page("3. 인증 흐름과 신뢰 경계")
h("일반 HOST/일반 TARGET 연결")
diagram(
    ["클라이언트\nTLS hello/password", "Relay\n비밀번호 비교", "SMTP\n6자리 발송", "클라이언트\n코드 제출"],
    ["→", "→ STARTTLS", "← 인증 완료"],
    "일반 연결은 새 인증 시 비밀번호 검증 후 이메일 코드 검증을 통과해야 사용할 수 있습니다.",
)
table(
    ["단계", "검증 및 결과"],
    [
        ["TLS", "서버 인증서 체인과 접속 주소를 검증합니다. 인증서 검증을 생략하는 옵션은 없습니다."],
        ["비밀번호", "Relay가 문자열을 검사하고 hmac.compare_digest로 공통 비밀번호를 비교합니다."],
        ["발송 제한", "IP별 실패 횟수 제한, 이메일 발송 IP 제한 및 전체 최소 발송 간격을 적용합니다."],
        ["이메일 코드", "6자리 일회성 값, 고정 수신자, 300초 만료. 발송 실패/오입력/잘못된 메시지는 인증 거부."],
        ["성공", "Relay는 역할·기기 ID에 바인딩된 임의 재개 토큰을 응답하고 online peer를 등록합니다."],
    ],
    [3.0, 14.0],
)
h("서비스 TARGET 기기 키")
p("서비스 설치 시 무작위 256-bit 키를 만들고 DPAPI LocalMachine으로 보호된 설정만 로컬에 보관합니다. Relay에 옮기는 값은 기기 ID와 SHA-256 해시뿐입니다. relay-registration.json은 TARGET 밖의 키 등록에 쓰이며 실제 원문 기기 키를 포함하지 않습니다.")
code("""{
  "target-id": "64자리 소문자 SHA-256 해시"
}
PCREMOTE_TARGET_KEYS_FILE=/etc/pcremote/target-keys.json""")
p("Relay는 TARGET 역할, ID, 64자리 device_key를 확인하고 수신 키의 SHA-256을 등록 해시와 constant-time 비교합니다. 키 인증은 TARGET 서비스에만 허용하며 HOST는 계속 공통 비밀번호와 이메일 인증을 사용합니다. 키 파일 누락 시 등록된 서비스 인증은 성공하지 않습니다.")
h("재개 토큰")
p("일반 클라이언트는 연결이 유지되는 동안 5분 만료 토큰을 ping으로 갱신합니다. 자동 재접속 시 비밀번호를 다시 검사하고, 역할/ID와 만료되지 않은 이전 토큰이 일치하면 이메일 단계를 건너뜁니다. 토큰은 메모리 전용이며 Relay 재시작/만료 후에는 새 이메일 인증이 필요합니다. 서비스 TARGET은 기기 키 방식으로 재접속합니다.")
callout("보안 운영: 일반 사용자 공통 비밀번호, SMTP 비밀 및 Relay 개인 키는 저장소/Word 문서/로그에 넣지 않습니다. Relay 운영자는 전송되는 화면과 제어 명령을 볼 수 있는 신뢰 주체입니다.")

page("4. 프레이밍과 Relay 프로토콜")
h("프레임 형식")
code("""+----------------------+---------------------------+
| 4 byte unsigned BE   | UTF-8 JSON object         |
| payload byte length  | 1 .. 8 MiB                |
+----------------------+---------------------------+""")
p("헤더 길이는 JSON payload 바이트 수이며 헤더 자체는 크기에 포함하지 않습니다. Relay와 클라이언트는 잘못된 크기, 제한 초과, JSON 객체가 아닌 메시지 및 제한 시간 초과를 거절합니다. 송신자는 길이 헤더와 payload를 같은 직렬화 임계 구간에서 씁니다.")
table(
    ["메시지", "방향", "사용 시점"],
    [
        ["hello / email_required / verify_email / ok / error", "Client ↔ Relay", "역할 및 ID 설정, 비밀번호/이메일/기기 키 인증"],
        ["ping / pong", "Client ↔ Relay", "연결 생존 및 재개 토큰 만료 갱신"],
        ["list / targets", "HOST ↔ Relay", "온라인 TARGET ID/name 및 ready/busy 상태"],
        ["connect / paired", "HOST ↔ Relay → 양측", "목표 ID 선택, 미디어/파일 전송 capability 협상"],
        ["frame", "TARGET → Relay → HOST", "relay-jpeg 화면 프레임"],
        ["input", "HOST → Relay → TARGET", "키보드·마우스·캡처 단축키·입력 해제"],
        ["rtc", "HOST ↔ Relay ↔ TARGET", "WebRTC offer/answer/ICE signaling"],
        ["file", "HOST ↔ Relay ↔ TARGET", "현재 pair/file_session 안의 파일 요청/응답"],
        ["disconnect / ended", "Client ↔ Relay → 상대", "명시적 원격 세션 종료 및 종료 원인 전달"],
    ],
    [5.5, 3.3, 8.2],
)
h("Pairing 및 capability")
p("HOST는 online TARGET 중 미사용 상태인 ID로 connect를 보냅니다. 대상이 사라졌거나 이미 pair된 경우 거절합니다. relay는 양측 media 선호가 모두 webrtc-v1이면 그 모드를, 아니라면 relay-jpeg를 협상합니다. 양측 file_transfer가 모두 chunks-v1일 때만 파일 협상 값과 새 file_session 토큰을 제공합니다.")
p("파일 메시지는 현재 authenticated pair와 file_session ID에 묶입니다. 이전 세션의 지연 메시지는 무시됩니다. 각 peer는 단 하나의 상대만 연결하며 Relay 프로세스 내 최대 peer 수를 제한합니다.")
h("제어 메시지의 안전성")
p("서버는 역할과 연결 상태를 확인해 HOST input 및 TARGET frame을 상대에만 전달합니다. 서버가 원격 입력의 의미를 모두 검증하는 구조가 아니라서 Windows 클라이언트에서도 가상 키 코드, 버튼 종류, 정규화 좌표, 크기 등 입력을 제한합니다. 새 메시지 종류를 추가할 때 역할·pair·크기·수명주기 조건을 함께 추가해야 합니다.")

page("5. 화면, 입력 및 미디어 설계")
h("기본 Relay JPEG")
table(
    ["항목", "구현"],
    [
        ["캡처", "일반 TARGET의 선택 모니터/서비스 TARGET의 현재 콘솔 화면 캡처 경로"],
        ["JPEG", "Windows x64 네이티브 라이브러리 포함 배포에서 인코딩·디코딩"],
        ["중계", "TLS JSON frame 메시지를 Relay가 현재 pair로 전달"],
        ["HOST 표시", "Zoom 표시, 프레임 교체 시 이전 이미지 자원 해제"],
        ["파일 동시 전송", "대역폭을 나누기 위해 화면 빈도를 최대 약 2fps로 낮춤"],
    ],
    [4.1, 12.9],
)
h("선택형 WebRTC")
p("양쪽에서 WebRTC 고속 화면을 선택하고 Relay가 webrtc-v1로 협상했을 때 VP8 미디어 경로를 엽니다. FFmpeg shared 라이브러리는 단일 Windows x64 실행 파일에 포함됩니다. ICE/STUN/TURN 환경에 영향을 받으며 WebRTC 미디어 실패가 자동으로 TLS JPEG로 전환되지는 않습니다. 옵션을 해제하고 서버에 다시 연결하는 것이 안내되는 복구 방법입니다. 인증·입력·파일 데이터와 signaling은 TLS Relay를 계속 사용합니다.")
h("화면 복사와 캡처 입력")
table(
    ["기능", "동작 및 경계"],
    [
        ["HOST로 화면 복사", "HOST가 현재 표시 중인 remote Bitmap을 복제해 HOST Windows Clipboard에 이미지로 기록합니다."],
        ["TARGET 캡처 키", "PrtSc, Alt+PrtSc, Win+PrtSc, Win+Shift+S 순서대로 key down/up을 보냅니다."],
        ["Fn", "일반 Win32 SendInput 키가 아니라 펌웨어 처리 키인 경우가 많아 범용 전송할 수 없습니다."],
        ["화면 감추기", "v0.3.8에서 옵션 및 구현을 제거했습니다. TARGET 로컬 화면은 세션 중 표시됩니다."],
        ["Win32 권한", "일반 사용자 입력은 권한 경계/보안 데스크톱에서 차단될 수 있습니다. 서비스 동작은 별도 설치 및 정책이 필요합니다."],
    ],
    [4.0, 13.0],
)
h("입력 처리와 정리")
p("HOST 입력은 원격 화면 포커스가 유효한 경우만 전송합니다. 마우스 위치는 화면 이미지의 letterbox 여백을 제외해 정규화하고 TARGET에서 모니터 픽셀과 가상 화면 절대 좌표로 변환합니다. 키, 버튼, wheel 및 캡처 shortcut 메시지를 처리하며 허용 목록 밖 값은 거부합니다.")
p("입력 포커스를 잃거나 pair/desktop epoch가 바뀌면 release를 보내 키와 버튼을 해제합니다. 화면 전환이나 세션 종료 이후의 오래된 입력을 막기 위해 모니터 식별자 및 desktop_epoch를 검사합니다.")

page("6. 파일 전송 및 공유 경로 보호")
h("전송 파라미터")
table(
    ["파라미터", "값/역할"],
    [
        ["Capability", "chunks-v1. 양쪽 클라이언트가 알리고 Relay가 모두 지원될 때 사용 가능"],
        ["최대 파일 크기", "100 GiB"],
        ["Chunk size / window", "256 KiB / 최대 4개 outstanding request"],
        ["목록 페이지", "200개 entry"],
        ["무결성", "방향별 순차 offset, 길이 및 최종 SHA-256 검증"],
        ["저장 완료", "임시 파일 flush 후 TARGET 이름 충돌을 피한 원자적 이동"],
        ["이어받기", "지원하지 않음. 세션 단절/취소 시 다시 시작"],
    ],
    [5.2, 11.8],
)
diagram(
    ["HOST UI", "TLS Relay\npair/file_session", "TARGET FileTransferServer\n선택 공유 폴더"],
    ["file request/response ↔", "256 KiB chunks ↔"],
    "업로드와 다운로드는 동일한 인증 TLS 연결의 제한된 파일 전송 메시지를 사용합니다.",
)
h("전송 수명주기")
table(
    ["단계", "처리"],
    [
        ["목록", "상대 공유 루트에 대해 상대 경로를 resolve하고 200개씩 목록을 반환. reparse point는 목록에서 제외"],
        ["Begin", "upload/download ID, 크기 또는 source open, SHA-256 누적기 준비. 기존 transfer가 있으면 거절"],
        ["Chunk", "오프셋은 예상 위치와 일치해야 하고 0보다 큰 블록 크기, chunk·전체 크기 경계 검사"],
        ["Finish", "전체 길이 도달 후 업로드 SHA-256 비교 및 flush. 충돌 파일을 덮어쓰지 않고 번호 부여"],
        ["Cancel/error", "임시 파일과 스트림을 정리. 60초 비활성 전송도 만료 처리"],
    ],
    [3.0, 14.0],
)
h("경로/파일명 검증")
bullet("공유 폴더는 절대 경로여야 하며 드라이브 루트/네트워크 공유 루트는 허용되지 않습니다.")
bullet("일반 설정 디렉터리 또는 서비스 설정 데이터가 들어 있는 디렉터리와 그 상위 경로는 공유할 수 없습니다.")
bullet("상대 경로가 루트를 벗어나거나 절대 경로가 되는지 검사합니다. 기호 링크·정션·reparse point를 통한 경로는 거부합니다.")
bullet("NTFS alternate data stream, 예약 장치명, 잘못된 구분자, 후행 점/공백, .pcremote- 접두 임시 파일을 제한합니다.")
bullet("서비스형의 파일 시스템 접근 권한은 LocalSystem과 공유 폴더 ACL의 교집합에 따릅니다. 선택 폴더 권한을 자동 변경하지 않습니다.")
callout("프로세스 강제 종료/전원 손실에서는 임시 .part 파일이 남을 수 있습니다. 완료 파일인지 확인할 때 임시 접두를 구분해야 하며, 재개 데이터로 취급하지 않습니다.")

page("7. TARGET 서비스 및 권한 분리")
h("설치 구성")
diagram(
    ["서비스 관리자 UI\n관리자 권한", "Windows Service\nLocalSystem", "콘솔 worker\n사용자 데스크톱"],
    ["설치·설정", "Named Pipe IPC ↔"],
    "특권 서비스는 원격 화면 UI를 직접 만들지 않고 별도 사용자 세션 worker에 작업을 위임합니다.",
)
table(
    ["구성", "동작"],
    [
        ["관리 EXE", "내장 설치 작업을 관리자 권한으로 실행. install-service.ps1은 개발/관리자용 절차로 제공"],
        ["서비스", "PCRemoteControlTarget, Automatic start, LocalSystem. Relay 등록·입력·로그 관리"],
        ["worker", "물리 콘솔 세션 사용자로 실행. 캡처/입력 및 현재 desktop 감지 수행"],
        ["Named Pipe", "CurrentUserOnly/FirstPipeInstance, 단일 연결. 양방향 process ID를 확인"],
        ["보호 설정", "%ProgramData%의 설정·로그 및 Program Files 설치 디렉터리 제한 ACL"],
        ["공유 경로", "관리 UI에서 선택 가능. 반드시 LocalSystem read/write 권한을 가져야 함"],
    ],
    [4.0, 13.0],
)
h("IPC와 오래된 요청 거부")
p("WorkerBroker는 고유 pipe name을 만들고 별도 프로세스를 시작합니다. 양 끝은 Named Pipe peer process ID가 예상된 서버/자식 프로세스와 일치하는지 검사합니다. 서비스가 받은 요청과 worker 응답은 message size·type을 검증합니다. worker는 바뀐 desktop_epoch의 이전 입력을 거부하며 콘솔/desktop 변경 시 재시작 또는 상태 갱신합니다.")
h("기기 등록 및 키 수명")
p("설치 스크립트는 최초로 ID와 32-byte random key를 만들고 재설치 시 기존 ID/key를 유지합니다. key는 LocalMachine DPAPI로 보호해 ProgramData의 ACL 보호 설정에 저장합니다. UI의 등록 JSON에는 SHA-256 hash만 표시하며 사용자는 해당 hash를 Relay target-keys.json에 등록합니다. 서비스를 제거해도 설정과 키는 의도적으로 보존됩니다.")
h("보안 화면 및 정책")
p("서비스 TARGET은 로그인/잠금 화면 접근을 위해 Windows service 및 콘솔 worker 구조를 씁니다. Ctrl+Alt+Del 요청은 정책 허용 조건을 확인합니다. 설치 스크립트는 UAC, Windows 로그인 정책, 방화벽을 자동 변경하지 않습니다. UEFI/BitLocker 사전 부팅, 전원 꺼짐/절전, 연결되지 않은 별도 RDP 세션은 범위 밖입니다.")

page("8. 세션 상태와 장애 처리")
h("세션 흐름")
diagram(
    ["Disconnected", "TLS + 인증", "Relay ready", "Paired control"],
    ["연결 →", "인증 완료 →", "connect →"],
    "원격제어 세션 종료와 Relay 서버 연결 종료는 분리되어 있습니다.",
)
table(
    ["상태/이벤트", "처리"],
    [
        ["연결 시작", "새 Connection과 cancellation lifetime을 만들고 TLS/인증을 실행"],
        ["인증 완료", "ping과 HOST 목록 주기/ TARGET 화면 캡처를 시작"],
        ["Paired", "미디어와 파일 capability를 활성화하고 remote control 입력을 허용"],
        ["통신 장애", "입력 해제, media/file 세션 정리, 설정된 횟수 안에서 재접속 상태 시작"],
        ["수동 종료", "자동 재시도하지 않고 pair와 연결 자원 종료"],
        ["재접속 예산 소진", "원격 세션을 최종 종료. TARGET 서비스는 Relay peer로서 새 HOST 접속 대기"],
    ],
    [4.4, 12.6],
)
h("재접속 예산")
table(
    ["값", "규칙"],
    [
        ["기본/범위", "기본 3회, 0~10회. 0은 자동 재접속 없음"],
        ["Pair 협상", "HOST/TARGET 설정 중 작은 값을 적용"],
        ["첫 시도", "장애 감지 5초 뒤"],
        ["시도 간격", "이후 최대 20초 단위 예산"],
        ["초기화", "TLS 연결만으로 리셋하지 않고 성공적인 원격 페어링에서 초기화"],
        ["인증 수단", "일반 클라이언트는 비밀번호+유효 resume token, 서비스 TARGET은 등록 기기 키"],
    ],
    [4.0, 13.0],
)
h("주요 오류 경로")
p("TLS/인증/SMTP 실패는 인증을 열어주지 않습니다. 잘못된 JSON, 크기 초과, 프로토콜 단계 오류, 중복 TARGET ID, 사용 중 대상 및 오래된 file session은 거절 또는 무시됩니다. 파일 전송 취소/전송 오류는 화면 원격 세션 전체를 자동 성공 상태로 바꾸지 않고 실패 상태를 UI에 표시합니다. Relay 재시작은 연결을 닫으며 자체적인 세션 영속성은 없습니다.")

page("9. 설정, 빌드 및 배포")
h("설정 및 민감 정보")
table(
    ["저장 위치", "포함 내용/주의"],
    [
        ["일반 사용자 %LOCALAPPDATA%\\PCRemoteControl", "일반 HOST/TARGET 설정, 선택 공유 폴더, 인증된 TARGET 사용자 DPAPI 비밀번호"],
        ["서비스 %PROGRAMDATA%\\PCRemoteControlService", "ACL 제한 config.json, 보호된 device key, service.log, 등록 hash JSON"],
        ["/etc/pcremote/relay.env", "Relay 비밀번호와 SMTP 설정. root:pcremote 및 제한 권한"],
        ["/etc/pcremote/target-keys.json", "서비스 TARGET ID와 키 해시만. Relay 서비스가 읽을 수 있는 제한 권한"],
    ],
    [7.0, 10.0],
)
h("빌드 명령")
code(r"""# Windows x64: HOST/TARGET, Watchdog 및 서비스 TARGET
powershell -NoProfile -ExecutionPolicy Bypass -File .\build.ps1 -IncludeWatchdog -IncludeService

# 특정 기능 수정 시 관련 테스트
dotnet run --project .\FileTransferTests\FileTransferTests.csproj
dotnet run --project .\FrameTests\FrameTests.csproj
dotnet run --project .\ServiceTests\ServiceTests.csproj -- --no-ui

# Relay 테스트
python -m unittest discover -s .\server -v""")
p("빌드 스크립트는 FFmpeg shared 라이브러리 및 고정 SHA-256 검증을 확인하고 .NET 자체 포함 단일 파일을 생성합니다. `release/v0.3.9`에는 HOST/TARGET, 선택 Watchdog, 서비스 TARGET, Relay 사본, 라이선스/NOTICE 및 SHA256SUMS가 생성됩니다. 생성된 버전 파일명과 선택 옵션을 실제 릴리스 목록과 대조합니다.")
h("테스트 책임")
table(
    ["테스트 프로젝트", "검증 초점"],
    [
        ["FrameTests", "프레임 변환, 화면/입력 관련 상태, 화면 전환 및 재접속 동작"],
        ["FileTransferTests", "chunk 업/다운로드, 해시, 경로 검증, 취소/정리 및 페이지 처리"],
        ["ServiceTests", "서비스 설정/설치 UI 흐름, IPC 검증, 키 등록/데스크톱 작업"],
        ["CertificateTests", "TLS 인증서 검증/거부 경로"],
        ["server/test_relay.py", "인증, TARGET 등록/목록, pair, 전송 및 Relay 예외 처리"],
    ],
    [5.0, 12.0],
)
callout("자동 테스트는 실제 운영 SMTP, 여러 Windows PC 간 화면/입력 품질, 외부 NAT·TURN 조합 및 장시간 파일 전송을 대신하지 않습니다. 배포 환경 수동 검증을 별도로 계획하세요.", "FFF0E8")

page("10. 운영 검증 및 변경 체크리스트")
h("인수 테스트")
for item in (
    "올바른/잘못된 Relay 주소, TLS 이름, 만료 인증서 및 비밀번호 동작을 확인합니다.",
    "일반 HOST와 TARGET 각각 이메일 인증, TARGET 목록, 중복/사용 중 대상 상태를 확인합니다.",
    "화면 수신, 모니터 전환, 원격 키/마우스, 키 해제와 수동 연결 종료를 확인합니다.",
    "각 캡처 단축키를 실제 TARGET에서 확인하고, Fn 조합은 대상 노트북 모델별 결과를 구분해 기록합니다.",
    "HOST 클립보드에 현재 표시된 화면 이미지가 들어가는지 확인하고 TARGET clipboard와 혼동하지 않습니다.",
    "공유 폴더 경계, 파일명, 업로드 충돌, 단일/복수 다운로드, 해시 실패, 취소 및 네트워크 단절을 시험합니다.",
    "서비스 설치·갱신·재부팅·로그인 화면 및 허용된 보안 정책을 별도 복구 경로가 있는 PC에서 검증합니다.",
    "Relay 등록 키 추가/폐기 후 재시작하고 기존 키/항목이 의도대로 유지되는지 확인합니다.",
):
    bullet(item)
h("프로토콜/기능 변경 시")
table(
    ["변경 분야", "필수 검토"],
    [
        ["새 Relay message", "framing 크기/timeout, peer role, paired 상태, 인증 여부, malformed 입력 및 종료 경로"],
        ["파일 전송", "협상 버전, file_session 격리, 경로 경계, 임시 파일 정리, 재접속·취소, 메모리 상한"],
        ["서비스 IPC", "pipe ACL, 양방향 프로세스 신원, 메시지 크기/필드, desktop epoch, 서비스 권한"],
        ["UI 동작", "키보드 접근성, 작업 중 취소, 상태 오류 명시, 설정 저장과 기존 설정 호환"],
        ["배포", "릴리스 버전 일치, 단일 EXE 구성, 의존 라이선스/NOTICE, 해시 매니페스트 및 Relay 업데이트 절차"],
    ],
    [4.0, 13.0],
)
p("코드 변경 후 관련 최소 테스트를 실행하고, 실제 대상 환경에서 남은 검증 범위를 문서와 릴리스 노트에 구분합니다. Relay와 Windows 바이너리의 호환성 조건은 사용자에게 명시적으로 알립니다.")

d.core_properties.title = "PCRemoteControl v0.3.9 개발 상세 설계서"
d.core_properties.subject = ".NET Windows client, TARGET service, file transfer and Python TLS Relay"
d.core_properties.author = "PCRemoteControl"
d.save(OUTPUT)
print(OUTPUT)
