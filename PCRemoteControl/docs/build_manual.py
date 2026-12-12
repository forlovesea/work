"""Build the Korean v0.4.1 operations manual with python-docx."""
from pathlib import Path

from docx import Document
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor


ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "PCRemoteControl_설치_실행_관리_매뉴얼.docx"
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
d.styles["Heading 1"].paragraph_format.space_before = Pt(10)
d.styles["Heading 2"].font.size = Pt(11.5)
d.styles["Heading 2"].font.color.rgb = RGBColor.from_string(BLUE)

footer = section.footer.paragraphs[0]
footer.alignment = WD_ALIGN_PARAGRAPH.RIGHT
footer.add_run("PCRemoteControl v0.4.1  |  ")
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
d.add_paragraph("설치 · 실행 · 관리 매뉴얼", "Subtitle")
p("현재 코드 기준 v0.4.1  |  문서 확인일 2026년 12월 12일")
p("Windows HOST와 TARGET, TARGET 서비스, Watchdog 및 Linux Relay의 설치와 일상 운영을 안내합니다. 이 문서는 현재 기능을 기준으로 작성되었으며, 과거 버전의 제한이나 배포 절차는 적용되지 않을 수 있습니다.")
callout("빠른 시작: Relay 준비 → TARGET 실행/서비스 설치 → HOST 인증 및 접속 → 화면·입력·파일 기능 확인", "E4F2F1")
h("구성 및 연결 흐름")
diagram(
    ["HOST\nWindows 앱", "Relay\nTLS/TCP 61000", "TARGET\nWindows 앱/서비스"],
    ["TLS 연결 ↔", "TLS 연결 ↔"],
    "HOST와 TARGET은 Relay로 각각 외부 연결을 만듭니다. TARGET 측 인바운드 포트 포워딩은 일반적으로 필요하지 않습니다.",
)
table(
    ["구성 요소", "실행 위치", "역할"],
    [
        ["HOST", "Windows x64", "TARGET 목록, 원격 화면과 키보드·마우스 제어, 파일 전송"],
        ["일반 TARGET", "로그인된 Windows 사용자", "바탕화면 캡처와 입력 처리, 선택 공유 폴더 제공"],
        ["TARGET 서비스", "Windows 서비스(LocalSystem)", "로그인 전 물리 콘솔 화면과 입력 처리, 공유 폴더 제공"],
        ["Watchdog", "TARGET 사용자 세션", "Watchdog가 시작한 일반 TARGET의 프로세스 복구"],
        ["Relay", "Linux 서버", "TLS 연결, 인증, HOST-TARGET 메시지 중계"],
    ],
    [3.1, 5.2, 8.7],
)
diagram(
    ["Relay 준비", "TARGET 등록", "HOST 연결", "운영·점검"],
    ["→", "→", "→"],
    "아래 장을 순서대로 따라가면 최초 연결과 점검을 마칠 수 있습니다.",
)

page("1. 설치 전 준비")
h("필요한 정보와 권한")
table(
    ["준비 항목", "확인 방법"],
    [
        ["Relay 주소와 포트", "TLS 인증서에 포함된 DNS 이름 또는 IP SAN과 일치하는 주소를 사용합니다. 기본 포트는 TCP 61000입니다."],
        ["Relay 비밀번호", "Relay 환경 설정과 HOST/일반 TARGET에서 동일한 값을 사용합니다. 실제 값은 문서·메신저에 기록하지 않습니다."],
        ["이메일 인증", "일반 HOST/일반 TARGET 연결에 고정 이메일 주소로 받은 6자리 코드를 입력합니다. 코드는 5분 유효합니다."],
        ["Windows 실행 권한", "일반 앱은 사용자 권한, TARGET 서비스 설치·관리는 관리자 권한이 필요합니다."],
        ["네트워크", "Relay 인바운드 TCP 61000과 PC의 아웃바운드 TCP 61000을 허용합니다. WebRTC 선택 사용 시 NAT/TURN 조건도 별도로 확인합니다."],
    ],
    [4.1, 12.9],
)
callout("TLS 인증서 검증을 끄는 옵션은 없습니다. 인증서 이름 불일치, 만료, PC 시각 오류 또는 신뢰 체인 문제는 연결을 차단합니다.")
h("구성 파일과 배포 파일 구분")
p("Windows 실행 파일과 Linux Relay는 별도 배포물입니다. HOST/TARGET EXE를 교체해도 운영 서버 Relay 코드는 자동으로 바뀌지 않습니다. 특히 파일 전송과 서비스 TARGET 인증에 필요한 Relay 설정은 서버에 별도로 적용해야 합니다.")
table(
    ["배포물", "주요 용도"],
    [
        ["PCRemoteControl-v0.4.1.exe", "HOST 또는 로그인된 사용자용 일반 TARGET"],
        ["PCRemoteControl.Target-v0.4.1.exe", "서비스 TARGET 설치·설정·시작·중지·제거 관리"],
        ["PCRemoteControl.Watchdog-v0.4.1.exe", "일반 TARGET 프로세스 감시"],
        ["SHA256SUMS-v0.4.1.txt", "배포 파일 무결성 확인"],
        ["server/relay.py 및 install.sh", "Linux Relay 배포와 업데이트"],
    ],
    [6.4, 10.6],
)
p("실행 파일은 저장소에 소스와 함께 항상 포함되는 것이 아닙니다. 릴리스 폴더를 전달받거나 Windows 개발 환경에서 아래 명령으로 생성하세요.")
code(r"powershell -NoProfile -ExecutionPolicy Bypass -File .\build.ps1 -IncludeWatchdog -IncludeService")

page("2. Relay 서버 설치 및 등록")
h("신규 설치 또는 최신 소스 업데이트")
p("Linux Relay 서버에서 저장소의 main 브랜치에 있는 PCRemoteControl 코드를 준비합니다. 운영 중인 환경은 기존 설정과 인증서를 백업하고, 저장소의 server/install.sh 요구 인자를 확인한 뒤 변경을 적용합니다.")
code("""git clone https://github.com/forlovesea/work.git
cd work/PCRemoteControl
sudo sh server/install.sh /path/to/fullchain.pem /path/to/privkey.pem
sudo systemctl status pcremote-relay --no-pager
sudo ss -ltnp 'sport = :61000'""")
p("이미 저장소가 있다면 로컬 변경을 확인한 후 main을 갱신합니다. 설치 스크립트에 실제 인증서 파일 경로를 전달하세요. 비밀번호·SMTP 자격 증명·개인 키를 소스 저장소에 넣지 않습니다.")
h("비밀번호와 이메일 인증용 SMTP")
p("일반 HOST와 일반 TARGET은 Relay 공통 비밀번호와 이메일 코드를 사용합니다. 설치 후 Relay 환경 파일에 운영용 비밀번호와 SMTP 발신 계정을 설정합니다. 실제 값은 조직의 비밀번호 저장소로 관리하세요.")
code("sudoedit /etc/pcremote/relay.env")
code("""PCREMOTE_PASSWORD=<운영용_긴_비밀번호>
PCREMOTE_SMTP_HOST=<SMTP_서버>
PCREMOTE_SMTP_PORT=587
PCREMOTE_SMTP_USER=<발신_계정>
PCREMOTE_SMTP_PASSWORD=<SMTP_비밀값>
PCREMOTE_SMTP_FROM=<발신_주소>""")
p("이메일 코드는 Relay에 설정된 고정 수신 주소로 전송됩니다. SMTP STARTTLS 연결이 실패하면 일반 클라이언트 인증은 완료되지 않습니다. relay.env는 관리자만 읽을 수 있도록 설치 기본 권한을 확인하고, 실제 환경 파일을 이 문서나 코드 저장소에 복사하지 마세요.")
code("sudo systemctl restart pcremote-relay")
h("서비스 TARGET 키 등록")
p("TARGET 서비스 관리 화면에서 최초 설치 후 **서버 등록 정보 복사**를 누릅니다. 기기 ID와 SHA-256 키 해시 JSON이 복사되고 적용 방법이 안내됩니다. JSON에는 서비스가 사용하는 실제 기기 키가 아니라 검증용 해시가 포함됩니다.")
code("""sudo vi /etc/pcremote/target-keys.json
sudo chown root:pcremote /etc/pcremote/target-keys.json
sudo chmod 640 /etc/pcremote/target-keys.json
sudo vi /etc/pcremote/relay.env""")
p("키 파일은 하나의 JSON 객체로 유지합니다. 새 서비스가 여러 개면 기존 항목을 지우거나 덮어쓰지 말고 ID/해시 쌍을 추가합니다.")
code("""{
  "target-device-id-1": "64자리_SHA256_해시_1",
  "target-device-id-2": "64자리_SHA256_해시_2"
}""")
p("relay.env에 다음 설정이 없으면 추가하고, SMTP·비밀번호 등 기존 환경 설정은 보존합니다.")
code("PCREMOTE_TARGET_KEYS_FILE=/etc/pcremote/target-keys.json")
code("sudo systemctl restart pcremote-relay")
callout("Relay를 재시작하면 기존 연결도 끊깁니다. 키 파일은 유효한 JSON이어야 하며 Relay 서비스 계정이 읽을 수 있어야 합니다.", "FFF0E8")

page("3. 일반 TARGET 및 HOST 사용")
h("일반 TARGET 설정")
bullet("PCRemoteControl-v0.4.1.exe를 실행하고 역할을 TARGET으로 선택합니다.")
bullet("Relay 주소, 포트, 공통 비밀번호와 TARGET 이름을 입력하고 서버 연결을 누른 뒤 이메일 인증을 마칩니다.")
bullet("TARGET 공유 폴더 선택...에서 공유 위치를 지정합니다. 설정은 Windows 사용자 프로필에 저장됩니다.")
bullet("TARGET의 로컬 화면은 원격 접속 중에도 계속 보입니다. 화면 감추기 기능은 제거되었습니다.")
h("HOST 접속")
bullet("같은 EXE에서 HOST 역할을 선택하고 Relay 주소·포트·비밀번호를 입력합니다.")
bullet("서버 연결과 이메일 인증 후 TARGET 목록에서 장치를 선택하고 원격접속을 누릅니다.")
bullet("원격 화면을 클릭하면 키보드·마우스 입력을 전달합니다. 한 TARGET은 동시에 한 HOST와만 연결됩니다.")
bullet("원격접속 종료는 해당 제어 세션을 끝냅니다. TARGET의 서버 연결은 유지되어 다른 HOST 접속을 기다릴 수 있습니다.")
h("화면 캡처 키와 HOST 클립보드")
table(
    ["기능", "사용 방법과 경계"],
    [
        ["캡처 단축키", "HOST 화면의 전체 캡처(PrtSc), 현재 창(Alt+PrtSc), 캡처 저장(Win+PrtSc), 영역 캡처(Win+Shift+S) 버튼을 누릅니다."],
        ["노트북 Fn", "Fn은 대개 키보드 펌웨어가 처리하는 하드웨어 키라 일반 Windows 입력 API로 보낼 수 없습니다. 대상 노트북에서 PrtSc 동작을 Fn 조합으로 설정해야 하는 모델은 해당 제조사 설정을 확인하세요."],
        ["HOST로 화면 복사", "현재 HOST에 표시 중인 TARGET 프레임을 HOST 클립보드에 이미지로 복사합니다. TARGET의 Windows 클립보드 내용을 가져오는 기능은 아닙니다."],
        ["보안 데스크톱", "일반 TARGET은 잠금/UAC 보안 화면 원격 제어가 목적이 아닙니다. 로그인 전 제어가 필요하면 별도의 TARGET 서비스 기능 및 Windows 정책을 확인하세요."],
    ],
    [4.0, 13.0],
)

page("3-1. 내부망 IP 접속과 v0.4.1 변경 사항")
h("내부 IP 10.0.0.3으로 접속")
p("10.0.0.3이 Relay 서버의 내부 IP이고 HOST에서 같은 LAN 또는 VPN으로 접근 가능한 경우 사용합니다. 제어할 TARGET PC의 IP를 입력하는 기능이 아닙니다.")
table(["설정 항목", "내부망", "외부망"], [
    ["Relay 주소", "61.105.141.21 또는 기존 인증서의 DNS 이름", "기존 공인 주소 또는 인증서의 DNS 이름"],
    ["포트", "61000", "61000"],
    ["접속 IP (선택)", "10.0.0.3", "빈칸"],
], [4.0, 6.5, 6.5])
p("서버 연결을 중지한 뒤 접속 IP를 입력하고 다시 연결합니다. 설정은 저장되며 자동 재접속에도 적용됩니다. 공인/내부 경로 자동 전환은 하지 않으므로 외부망으로 이동할 때에는 접속 IP를 비우세요.")
p("실제 TCP 연결은 접속 IP로 보내고 TLS 인증서는 Relay 주소로 검증합니다. 기존 공인 주소의 인증서 검증이 정상이라면 내부 IP SAN을 추가할 필요가 없습니다. 인증서 신뢰·유효기간 검증과 비밀번호·이메일 인증은 그대로 유지됩니다.")
h("서버와 TARGET 변경 여부")
p("이번 접속 IP 기능에는 Relay 코드 업데이트가 필요 없습니다. 기본 수신 주소는 0.0.0.0이며 서버 방화벽에서 내부망의 TCP 61000을 허용해야 합니다. 운영 서버에서 --bind를 별도로 지정했다면 내부 주소에서도 수신하는지 확인하세요.")
p("HOST와 TARGET은 공인/내부 주소가 달라도 같은 Relay 프로세스에 연결되면 됩니다. 이미 정상 연결된 TARGET 서비스는 갱신할 필요가 없습니다. 접속 IP 옵션은 일반 HOST/TARGET 앱에만 있으며 서비스 관리 UI에는 없습니다.")
h("연결 확인 순서")
code("Test-NetConnection 10.0.0.3 -Port 61000")
bullet("TcpTestSucceeded가 True인지 확인합니다. False이면 LAN/VPN 경로, 서버 수신 주소와 방화벽을 확인합니다.")
bullet("서버 연결 → 이메일 인증 → TARGET 목록 → 원격 화면·입력 순서로 확인합니다. 포트 접근 성공만으로 원격제어 성공을 보장하지는 않습니다.")
h("v0.4.0에서 이어지는 개선")
bullet("주요 동작 버튼을 강조하고 원격 창의 가로·세로·대각선 크기 조절 커서를 표시합니다. 커서 표시에는 HOST와 TARGET 양쪽 v0.4.0 이상이 필요합니다.")
bullet("HOST, TARGET 서비스 관리 창과 Watchdog의 중복 실행을 방지하며, 서버 연결 중지 후 HOST 종료 처리를 보완했습니다.")
p("v0.4.1 클라이언트·서비스 빌드와 인증서 거부 테스트 8개를 통과했습니다. 실제 10.0.0.3 운영망에서의 화면·입력 시험은 별도로 수행해야 합니다.")

page("4. TARGET 서비스 설치와 관리")
h("서비스 설치")
bullet("PCRemoteControl.Target-v0.4.1.exe를 실행하고 UAC 관리자 권한 요청을 승인합니다.")
bullet("Relay 주소, 포트, 표시할 TARGET 이름, 재접속 횟수와 공유 폴더를 확인합니다.")
bullet("설치 / 설정 저장 후 시작을 누릅니다. Windows 서비스는 LocalSystem으로 실행되고 부팅 시 자동 시작합니다.")
bullet("설치 후 서버 등록 정보 복사를 눌러 JSON ID/해시를 Relay의 target-keys.json에 등록하고 Relay를 재시작합니다.")
bullet("관리 창을 닫아도 서비스는 실행됩니다. 같은 EXE를 다시 관리자 권한으로 실행해 설정 변경·시작·중지·제거를 수행합니다.")
diagram(
    ["관리 EXE\n관리자 승인", "Windows 서비스\nLocalSystem", "콘솔 작업 프로세스\n화면·입력"],
    ["설치/설정", "분리 실행"],
    "서비스는 UI를 직접 표시하지 않고 별도 프로세스로 활성 물리 콘솔 세션의 작업을 수행합니다.",
)
h("서비스 운영 범위")
table(
    ["지원", "주의 또는 제외"],
    [
        ["Windows 로그인/잠금 화면과 활성 물리 콘솔", "보안 정책에 따라 Ctrl+Alt+Del 전송을 허용해야 할 수 있습니다."],
        ["로그아웃·콘솔 세션 변경 후 작업 프로세스 재실행", "부팅 전 UEFI/BitLocker 화면, 전원 꺼짐·절전, 연결이 끊긴 별도 RDP 세션은 지원 범위 밖입니다."],
        ["서비스 자동 시작 및 서비스형 파일 공유", "선택한 공유 폴더를 LocalSystem이 읽고 쓸 수 있어야 합니다."],
        ["설정·로그·기기 키 보존 상태의 서비스 제거", "접근 권한 철회는 Relay의 기기 ID/해시 제거와 Relay 재시작으로 별도 처리합니다."],
    ],
    [7.6, 9.4],
)
p("설치 경로는 %ProgramFiles%\\PCRemoteControlService, 설정 및 로그는 %ProgramData%\\PCRemoteControlService입니다. 설정에는 DPAPI LocalMachine으로 보호된 키가 있으므로 설정 폴더를 일반 공유 위치에 복사하지 마세요.")
h("서비스 상태와 로그 확인")
code("""Get-Service PCRemoteControlTarget
Get-Content "$env:ProgramData\\PCRemoteControlService\\service.log" -Tail 50
Restart-Service PCRemoteControlTarget""")

page("5. 공유 폴더와 파일 전송")
h("공유 위치")
table(
    ["TARGET 유형", "기본 공유 폴더", "사용자 지정"],
    [
        ["일반 TARGET", "%LOCALAPPDATA%\\PCRemoteControl\\Files", "TARGET에서 공유 폴더 선택..."],
        ["서비스 TARGET", "%PROGRAMDATA%\\PCRemoteControlService\\Files", "관리 EXE에서 선택 후 설치 / 설정 저장 후 시작"],
    ],
    [3.4, 7.0, 6.6],
)
p("드라이브/공유 루트와 프로그램 설정 또는 서비스 데이터를 포함하는 보호 경로는 선택할 수 없습니다. 서비스형 TARGET의 사용자 지정 폴더에는 LocalSystem 계정의 읽기/쓰기 권한이 필요하며 프로그램은 ACL을 자동으로 변경하지 않습니다.")
h("HOST에서 업로드·다운로드")
diagram(
    ["HOST 파일", "TLS Relay", "TARGET 공유 폴더"],
    ["업로드 →", "→ 저장"],
    "다운로드는 TARGET 공유 폴더에서 선택한 파일을 HOST가 지정한 위치로 저장합니다.",
)
bullet("HOST가 TARGET에 원격접속한 후 파일 업로드 / 다운로드를 누릅니다. 연결 및 파일 전송 협상이 완료되어야 버튼이 활성화됩니다.")
bullet("업로드는 HOST 파일을 선택해 현재 TARGET 폴더에 보냅니다. 같은 이름이 있으면 번호를 붙여 보존합니다.")
bullet("다운로드는 TARGET 폴더/하위 폴더를 더블클릭으로 탐색하고 파일을 선택해 HOST에 저장합니다. 여러 파일은 한 번에 선택할 수 있습니다.")
bullet("최대 파일 크기는 파일당 100 GiB, 블록 크기는 256 KiB이며 최대 4개 요청을 병렬 처리합니다. SHA-256 검증 후 저장을 완료합니다.")
bullet("폴더 전체 재귀 전송이나 연결 중단 후 이어받기는 지원하지 않습니다. 취소·연결 중단 시 미완료 파일은 정리하고 다시 전송해야 합니다.")
callout("파일 전송을 활성화하려면 HOST/TARGET v0.3.6 이상과 Relay의 chunks-v1 지원이 모두 필요합니다. 버튼이 비활성화되면 양쪽 앱과 Relay를 업데이트하고 Relay를 재시작하세요.")

page("6. Watchdog 및 재접속")
h("Watchdog 사용")
p("PCRemoteControl.Watchdog-v0.4.1.exe는 로그인된 Windows 사용자 세션에서 일반 TARGET을 시작·감시합니다. Watchdog가 시작한 TARGET만 복구 대상으로 추적합니다. 로그인 전 실행, 서비스 TARGET 대체, Windows 전원/절전 복구 기능은 아닙니다.")
table(
    ["상황", "동작"],
    [
        ["TARGET 프로세스 비정상 종료", "5초 후 재실행"],
        ["응답 신호 지연", "시작 유예와 응답 대기 시간 후 UI 무응답으로 판단해 복구"],
        ["반복 실패", "5/10/20/40초로 증가하고 최대 60초 간격으로 재시도"],
        ["5분 정상 실행", "연속 실패 횟수 초기화"],
        ["Watchdog 창 닫기", "감시만 종료하며 TARGET 프로세스는 계속 실행"],
        ["TARGET 연결 중지 또는 정상 종료", "자동 복구 대상에서 제외. 사용자 동작으로 다시 시작"],
    ],
    [5.0, 12.0],
)
h("원격 세션 재접속")
p("HOST/TARGET 설정에서 재접속 횟수(기본 3회, 0~10회)를 지정합니다. 두 측의 값이 다르면 더 낮은 횟수를 협상합니다. 끊긴 세션은 재접속 대기 5초 후 시도하며 각 시도에는 최대 20초가 할당됩니다. 성공적으로 세션을 복구하면 횟수가 초기화됩니다. 수동으로 끝낸 세션은 자동 재접속하지 않습니다.")
p("인증된 연결에서 발급된 재개 토큰은 Relay 메모리에 최대 5분 유지됩니다. 이 구간을 넘기거나 Relay가 재시작되면 일반 사용자 인증을 다시 해야 할 수 있습니다. 서비스 TARGET은 등록된 기기 키를 사용해 Relay에 다시 연결합니다.")

page("7. 일반 운영, 보안 및 제한")
h("Relay 운영 명령")
code("""sudo systemctl status pcremote-relay --no-pager
sudo journalctl -u pcremote-relay -n 50 --no-pager
sudo journalctl -u pcremote-relay -f
sudo systemctl restart pcremote-relay""")
p("Relay 재시작은 활성 세션을 종료합니다. 업데이트 전에 환경 설정과 인증서·개인 키를 백업하고, 업데이트 절차는 현재 저장소의 server/install.sh 및 server/UPDATE.md 내용을 확인하세요. 기존 설치 절차에 과거 버전 전용 설정이 있으면 현재 코드와 대조해 적용합니다.")
h("보안 경계")
table(
    ["영역", "운영자가 알아야 할 점"],
    [
        ["인증", "일반 HOST/TARGET은 공유 비밀번호와 이메일 코드를 사용합니다. 서비스 TARGET은 등록된 기기 키로 인증하지만 HOST 인증을 대체하지 않습니다."],
        ["암호화", "HOST-Relay 및 TARGET-Relay 구간은 TLS입니다. Relay에서 메시지가 복호화되므로 Relay 운영자를 신뢰해야 합니다."],
        ["파일 공유", "TARGET에서 선택한 폴더 및 하위 항목만 노출됩니다. 경로 탈출, 링크/정션, Windows 예약 이름 및 불완전한 전송 파일을 제한합니다."],
        ["화면", "‘화면 감추기’ 기능은 제거되었습니다. 원격 접속 중에도 TARGET의 로컬 화면이 표시됩니다."],
        ["로그", "로그 공유 전 비밀번호·기기 키·개인 데이터가 포함되지 않았는지 검토하고, 화면/자격 증명을 전달하지 않습니다."],
    ],
    [3.2, 13.8],
)
h("알려진 한계")
bullet("Fn은 보통 하드웨어/펌웨어에서 처리되므로 일반 원격 키 입력으로 전송할 수 없습니다.")
bullet("HOST로 화면 복사는 현재 표시 중인 이미지 프레임을 복사하며 TARGET 클립보드 동기화가 아닙니다.")
bullet("WebRTC 미디어를 선택하면 두 단말, NAT, 방화벽 및 STUN/TURN 환경이 필요합니다. 연결 실패 시 자동으로 TLS JPEG 모드로 바뀌지 않으며 옵션을 끄고 재연결해야 합니다.")
bullet("서비스형 TARGET은 물리 콘솔 용도입니다. 서비스 정책과 조직의 Windows 보안 정책이 허용하는 범위를 벗어나 로그인 절차를 우회하지 않습니다.")

page("8. 문제 해결과 점검표")
table(
    ["증상", "점검 순서"],
    [
        ["Relay에 연결할 수 없음", "서버 서비스와 TCP 61000 수신, 방화벽/보안 그룹, 입력 주소와 포트 확인"],
        ["인증서 오류", "Relay 주소와 인증서 SAN 일치, 만료일, Windows 신뢰 체인 및 PC 시각 확인"],
        ["비밀번호 또는 이메일 인증 실패", "Relay와 클라이언트 비밀번호 일치, SMTP 설정/수신, 코드 입력 시간 확인"],
        ["HOST 목록에 TARGET이 없음", "TARGET 실행/서비스 상태, 동일 Relay 프로세스 연결, 서비스 기기 키 등록 및 Relay 재시작 확인"],
        ["화면은 보이나 입력이 안 됨", "HOST 화면 포커스, TARGET 화면/보안 정책, 일반 TARGET과 서비스 TARGET 구분 확인"],
        ["파일 전송 버튼 비활성", "HOST 접속 여부, 두 앱 파일 전송 지원, Relay 프로토콜 호환 여부 확인"],
        ["서비스가 목록에 나오지 않음", "관리 창의 서비스 상태 및 service.log, Relay target-keys.json ID/해시 및 파일 권한 확인"],
        ["재접속 후 세션이 끝남", "재시도 횟수, 통신 복구 시간, 재개 토큰 만료, Relay 재시작 여부 확인"],
    ],
    [5.0, 12.0],
)
h("변경 전후 운영 점검")
for item in (
    "Relay 서비스 상태, 인증서 만료일 및 TCP 61000 접근을 확인합니다.",
    "일반 TARGET 또는 서비스 TARGET의 기기 등록과 HOST 인증을 각각 확인합니다.",
    "화면 표시, 키보드·마우스 입력, 모니터 선택 및 수동 연결 종료를 확인합니다.",
    "HOST 클립보드 복사 결과가 현재 TARGET 화면 이미지인지 확인합니다.",
    "파일 업로드/다운로드의 진행률, 충돌 이름, 취소 및 SHA-256 완료 상태를 확인합니다.",
    "서비스를 사용한다면 재부팅 후 자동 시작, 로그인 화면, 로컬 화면 표시 및 복구 경로를 점검합니다.",
):
    bullet(item)
h("문서 및 소스")
p("현재 코드와 추가 운영 정보를 확인할 때는 https://github.com/forlovesea/work/tree/main/PCRemoteControl 및 해당 저장소의 Service/README.md를 기준으로 합니다. 과거 릴리스의 문서나 설정은 현재 서비스에 그대로 복사하지 마세요.")

d.core_properties.title = "PCRemoteControl v0.4.1 설치 실행 관리 매뉴얼"
d.core_properties.subject = "Windows HOST TARGET, TARGET 서비스, Watchdog 및 Linux Relay 운영"
d.core_properties.author = "PCRemoteControl"
d.save(OUTPUT)
print(OUTPUT)
