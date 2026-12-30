import sys
from PySide6.QtWidgets import (QApplication, QWidget, QLabel, QPushButton, QComboBox,
    QVBoxLayout, QHBoxLayout, QPlainTextEdit, QFileDialog, QMessageBox)
from monitor import Monitor, STATES, export, indicator
from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QPainter, QPixmap, QColor, QIcon


COLORS = {'장애(Fault)': '#ff606b', '보호(차단)': '#ffbe42', '정상': '#45e3a0'}


CARD_NAMES = ('충전 차단', '방전 차단', '배터리 장애')


def traffic_light(active, color):
    pixmap = QPixmap(172, 124)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.scale(2, 2)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor('#09121e'))
    painter.drawRoundedRect(1, 1, 80, 60, 12, 12)
    font = painter.font()
    font.setPixelSize(11)
    font.setBold(True)
    painter.setFont(font)
    for index, label in enumerate(('OPEN', 'CLOSE')):
        y = 8 + 26 * index
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(color if label == active else '#304052'))
        painter.drawEllipse(9, y, 20, 20)
        if label == active:
            painter.setBrush(QColor(255, 255, 255, 160))
            painter.drawEllipse(13, y+3, 6, 5)
        painter.setPen(QColor(color if label == active else '#8194a9'))
        painter.drawText(34, y+14, label)
    painter.end()
    icon = QIcon(pixmap)
    icon.addPixmap(pixmap, QIcon.Disabled)
    return icon


class Window(QWidget):
    def __init__(self):
        super().__init__()
        self.model = Monitor()
        self.setWindowTitle('LFP Battery Contact Monitor')
        self.resize(920, 560)
        self.setStyleSheet("""
            QWidget {background:#101923;color:#e2ecf6;font:14px 'Malgun Gothic'}
            QPushButton,QComboBox,QPlainTextEdit {background:#1b2b3c;padding:10px;border:1px solid #38516b;border-radius:6px}
            QPushButton:hover {border-color:#66ccff}
            QPlainTextEdit {font:14px Consolas}
        """)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24,24,24,24)
        layout.setSpacing(14)
        layout.addWidget(QLabel('48V LFP   /   BATTERY CONTACT MONITOR'))
        self.banner = QLabel()
        layout.addWidget(self.banner)
        self.mode = QComboBox()
        self.mode.addItem('연결 안 됨', 'DISCONNECTED')
        for bits, title in STATES.items():
            self.mode.addItem(f'{bits}    {title}', bits)
        for error in ['TIMEOUT', 'CRC ERROR', 'DISCONNECT']:
            self.mode.addItem(error, error)
        layout.addWidget(QLabel('시뮬레이션 시나리오 선택'))
        layout.addWidget(self.mode)
        self.status = QLabel()
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        cards = QHBoxLayout()
        layout.addLayout(cards)
        self.buttons = []
        for i in range(3):
            button = QPushButton()
            button.setMinimumHeight(112)
            button.setIconSize(QSize(86, 62))
            button.clicked.connect(lambda checked, index=i: self.toggle(index))
            self.buttons.append(button)
            cards.addWidget(button)
        layout.addWidget(QLabel('이벤트 기록    /    시뮬레이션 중 접점 버튼을 누르면 OPEN과 CLOSE가 전환됩니다.'))
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(2000)
        layout.addWidget(self.log)
        save = QPushButton('CSV 저장')
        save.clicked.connect(self.save)
        layout.addWidget(save)
        self.mode.currentIndexChanged.connect(self.refresh)
        self.refresh()

    def toggle(self, i):
        bits = list(self.mode.currentData())
        bits[i] = '0' if bits[i] == '1' else '1'
        self.mode.setCurrentIndex(self.mode.findData(''.join(bits)))

    def refresh(self):
        value = self.mode.currentData()
        active = self.mode.currentIndex() > 0
        self.banner.setText('SIMULATION   •   가상 입력' if active else 'DISCONNECTED')
        self.banner.setStyleSheet('background:#ffad48;color:#121923;padding:8px;font-weight:bold' if active else '')
        self.display_state(value, 'SIMULATION' if active else None)

    def display_state(self, value, source, raw=None):
        valid = value in STATES
        color = '#97aabe' if not valid or value == '000' else (
            '#fc727a' if value[2] == '1' else '#53dfaf' if value == '110' else '#ffad48')
        self.status.setText(STATES.get(value, 'UNKNOWN  /  '+value))
        self.status.setStyleSheet(f'font:bold 23px "Malgun Gothic";color:{color}')
        for i, name in enumerate(CARD_NAMES):
            state = ('CLOSE' if value[i]=='1' else 'OPEN') if valid else 'UNKNOWN'
            alarm = indicator(value, i)
            color = COLORS.get(alarm, '#acbdcf')
            self.buttons[i].setIcon(traffic_light(state, color))
            self.buttons[i].setStyleSheet(f'color:{color};border-bottom:3px solid {color};font-size:16px')
            self.buttons[i].setText(f'접점 {i+1}  {name}\n{alarm}')
            self.buttons[i].setAccessibleName(f'접점 {i+1} {name} {state} {alarm}')
            self.buttons[i].setEnabled(valid and source == 'SIMULATION')
        start = len(self.model.rows)
        self.model.update(source, value, raw)
        for row in self.model.rows[start:]:
            state = '' if row[3] in ('SYSTEM', 'COMM') else row[5]
            self.log.appendPlainText(f'{row[1]}   {row[2]}   {row[3]:6}   {row[8]}   {state}   {row[7]}')

    def save(self):
        path, _ = QFileDialog.getSaveFileName(self, 'CSV 저장', 'events.csv', 'CSV (*.csv)')
        if path:
            try:
                export(path, self.model.rows)
            except OSError as exc:
                QMessageBox.warning(self, '저장 실패', str(exc))


if __name__ == '__main__':
    app = QApplication(sys.argv)
    window = Window()
    window.show()
    sys.exit(app.exec())

