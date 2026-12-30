import sys
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QPushButton, QHBoxLayout, QLabel
from main import Window


class Demo(Window):
    def __init__(self, simulate=True):
        super().__init__()
        self.setWindowTitle("LFP Battery Contact Monitor  |  GUI 테스트 전용")
        self.timer = QTimer(self)
        self.timer.setInterval(2500)
        self.timer.timeout.connect(self.advance)
        controls = QHBoxLayout()
        self.layout().insertLayout(2, controls)
        self.play = QPushButton("▶ 자동 시연")
        self.play.setCheckable(True)
        self.play.toggled.connect(self.run_demo)
        controls.addWidget(self.play)
        for title, value in [('정상','110'), ('충전 차단','010'), ('방전 차단','100'),
                             ('배터리 장애','111'), ('전체 OPEN','000'), ('통신 오류','TIMEOUT')]:
            button = QPushButton(title)
            button.clicked.connect(lambda checked, v=value: self.select(v))
            controls.addWidget(button)
        self.info = QLabel()
        self.layout().insertWidget(3, self.info)
        self.mode.activated.connect(self.stop_demo)
        for button in self.buttons:
            button.clicked.connect(self.stop_demo)
        if simulate:
            self.select('110')

    def stop_demo(self):
        self.play.setChecked(False)

    def select(self, value):
        self.stop_demo()
        self.mode.setCurrentIndex(self.mode.findData(value))

    def run_demo(self, running):
        if running:
            self.play.setText('Ⅱ 일시정지')
            self.advance()
            self.timer.start()
        else:
            self.timer.stop()
            self.play.setText('▶ 자동 시연')
            self.refresh()

    def advance(self):
        self.mode.setCurrentIndex(self.mode.currentIndex() % (self.mode.count()-1) + 1)

    def refresh(self):
        super().refresh()
        if not hasattr(self, 'info'):
            return
        mode = '자동 시연  •  2.5초 간격' if self.play.isChecked() else '수동 테스트'
        self.info.setText(f'{mode}     |     실제 장비 통신 없음     |     이벤트 {len(self.model.rows)}건')


if __name__ == '__main__':
    app = QApplication(sys.argv)
    window = Demo()
    window.show()
    sys.exit(app.exec())

