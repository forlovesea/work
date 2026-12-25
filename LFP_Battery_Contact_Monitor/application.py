import sys
from pathlib import Path
from PySide6.QtCore import QLockFile, QDir, QSettings
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (QApplication, QComboBox, QPushButton, QLabel, QSpinBox,
                               QCheckBox, QHBoxLayout, QMessageBox)
from serial.tools.list_ports import comports
from gui_demo import Demo
from transport import Reader
from protocol import normalize

VERSION = 'V1.0.0'


class MonitorWindow(Demo):
    def __init__(self):
        super().__init__(simulate=False)
        self.worker = None
        self.setWindowTitle('LFP Battery Contact Monitor ' + VERSION)
        self.setWindowIcon(QIcon(str(Path(__file__).with_name('signal.ico'))))
        self.resize(1020, 780)
        self.layout().setSpacing(8)
        self.settings = QSettings('LFP', 'BatteryContactMonitor')
        self.sim_widgets = [self.layout().itemAt(2).layout().itemAt(i).widget()
                            for i in range(self.layout().itemAt(2).layout().count())]
        self.sim_widgets += [self.layout().itemAt(4).widget(), self.mode]
        self.sim = QCheckBox('시뮬레이션')
        self.sim.toggled.connect(self.switch)
        self.port = QComboBox()
        self.port.setMinimumWidth(110)
        scan = QPushButton('새로고침')
        scan.clicked.connect(self.scan)
        self.baud = QComboBox()
        self.baud.addItems(['9600','19200','38400','57600','115200'])
        self.baud.setCurrentText(str(self.settings.value('baud', '9600')))
        self.slave = QSpinBox()
        self.slave.setRange(1, 247)
        self.slave.setValue(self.settings.value('slave', 1, type=int))
        self.retry = QCheckBox('자동 재연결')
        self.retry.setChecked(self.settings.value('retry', True, type=bool))
        self.link = QPushButton('연결')
        self.link.clicked.connect(self.connect_or_stop)
        self.invert = [QCheckBox(f'접점 {i+1} 반전') for i in range(3)]
        for i, box in enumerate(self.invert):
            box.setChecked(self.settings.value(f'invert{i}', False, type=bool))
        self.options = [self.port, scan, self.baud, self.slave, self.retry, *self.invert]
        for index, widgets in enumerate([
            [self.sim, self.port, scan, self.baud, QLabel('8N1   ID'), self.slave, self.retry, self.link],
            [*self.invert, QLabel('Modbus RTU   •   FC02   /   100 ms   /   Timeout 1 s')]
        ], 1):
            row = QHBoxLayout()
            for widget in widgets:
                row.addWidget(widget)
            self.layout().insertLayout(index, row)
        self.scan()
        self.switch(False)

    def scan(self):
        last = self.port.currentText() or self.settings.value('port', '')
        self.port.clear()
        self.port.addItems(sorted(p.device for p in comports()))
        self.port.setCurrentIndex(self.port.findText(last))
        self.port.setPlaceholderText('포트 선택' if self.port.count() else '포트 없음')

    def switch(self, simulation):
        self.stop_demo()
        for widget in self.sim_widgets:
            widget.setVisible(simulation)
        for widget in [*self.options, self.link]:
            widget.setEnabled(not simulation)
        self.select('110' if simulation else 'DISCONNECTED')
        if not simulation:
            self.refresh()
            self.info.setText('모듈 연결 후 포트를 선택하세요. 입력 읽기 전용입니다.')

    def connect_or_stop(self):
        if self.worker:
            self.worker.stop.set()
            self.link.setEnabled(False)
            self.banner.setText('연결 해제 중')
            self.display_state('DISCONNECTED', None)
            return
        if not self.port.currentText():
            QMessageBox.information(self, '포트 선택', '포트를 새로고침하고 COM 포트를 선택하세요.')
            return
        self.flags = [b.isChecked() for b in self.invert]
        for i, flag in enumerate(self.flags):
            self.settings.setValue(f'invert{i}', flag)
        port, baud = self.port.currentText(), self.baud.currentText()
        for key, val in dict(port=port, baud=baud, slave=self.slave.value(),
                             retry=self.retry.isChecked()).items():
            self.settings.setValue(key, val)
        for widget in [self.sim, *self.options]:
            widget.setEnabled(False)
        self.link.setText('연결 해제')
        self.banner.setText(f'REAL   •   {port}   CONNECTING')
        self.info.setText('첫 응답 대기 중')
        self.display_state('CONNECTING', 'REAL')
        self.worker = Reader(port, int(baud), self.slave.value(), self.retry.isChecked())
        self.worker.sample.connect(self.on_sample)
        self.worker.finished.connect(self.finished_reading)
        self.worker.start()

    def on_sample(self, status, raw, tx, ok):
        if not self.worker or self.worker.stop.is_set():
            return
        value = normalize(raw, self.flags) if raw >= 0 else status
        state = 'CONNECTED' if raw >= 0 else ('RECONNECTING • 3초 후 재시도' if self.worker.retry else 'ERROR')
        self.banner.setText(f'REAL   •   {self.worker.port}   {state}')
        bits = normalize(raw) if raw >= 0 else '---'
        if self.model.last != ('REAL', value):
            self.display_state(value, 'REAL', raw if raw >= 0 else None)
        self.info.setText(f'송신 {tx}    정상 응답 {ok}    원시 접점 1·2·3   {bits}    이벤트 {len(self.model.rows)}건')

    def finished_reading(self):
        stopped = self.worker.stop.is_set()
        self.worker.deleteLater()
        self.worker = None
        for widget in [self.sim, *self.options, self.link]:
            widget.setEnabled(True)
        self.link.setText('연결')
        if stopped:
            self.switch(False)

    def closeEvent(self, event):
        self.timer.stop()
        if self.worker:
            self.worker.stop.set()
            if not self.worker.wait(1200):
                event.ignore()
                self.worker.finished.connect(self.close)
                return
        event.accept()


if __name__ == '__main__':
    app = QApplication(sys.argv)
    lock = QLockFile(QDir.tempPath() + '/LFPBatteryContactMonitor.lock')
    if not lock.tryLock(0):
        QMessageBox.warning(None, 'LFP', '프로그램이 이미 실행 중이거나 잠금 파일을 만들 수 없습니다.')
        sys.exit(1)
    window = MonitorWindow()
    window.show()
    sys.exit(app.exec())

