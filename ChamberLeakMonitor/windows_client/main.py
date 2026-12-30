import sys,uuid,time
from PySide6.QtWidgets import (QApplication,QMainWindow,QWidget,QVBoxLayout,QHBoxLayout,
    QLabel,QTabWidget,QPushButton,QComboBox,QMessageBox,QListWidget)
from PySide6.QtCore import QTimer,Qt
from .core import Simulator

class Dashboard(QMainWindow):
    def __init__(self,path='simulation.db',relay=False):
        super().__init__()
        self.setWindowTitle('챔버 누수 감시 v0.0.1   /   SIMULATION')
        self.resize(900,640)
        self.sim=Simulator(path)
        self.bridge=None
        if relay:
            from .link import LocalBridge
            self.bridge=LocalBridge()
            self.bridge.worker.start()
        self.tabs=QTabWidget()
        self.setCentralWidget(self.tabs)
        self.setStyleSheet("""
        QWidget {background:#101b2c;color:#e7eef8;font:15px 'Malgun Gothic'}
        QTabBar::tab {padding:14px 22px;background:#182942}
        QTabBar::tab:selected {color:#61ead7;border-bottom:3px solid #61ead7}
        QPushButton,QComboBox {padding:10px;background:#233953;border-radius:6px}
        QPushButton:hover {background:#36577b}
        QLabel#card {background:#192e46;border-radius:12px;padding:18px;font:bold 24px 'Malgun Gothic'}
        """)
        home=self.page('현장 현황')
        self.connection=QLabel('CHAMBER 01     /     SIMULATION     •     실제 장비 및 서버 연결 안 됨')
        home.addWidget(self.connection)
        self.banner=QLabel()
        home.addWidget(self.banner)
        self.inputs=[]
        for i in range(2):
            row=QHBoxLayout()
            row.addWidget(QLabel(f'누수 센서  S{i+1}'))
            box=QComboBox()
            box.addItems(['UNKNOWN','DRY','WET'])
            box.currentTextChanged.connect(lambda v,i=i:self.change(i,v))
            self.inputs.append(box)
            row.addWidget(box)
            home.addLayout(row)
        self.power=QLabel()
        self.power.setObjectName('card')
        home.addWidget(self.power)
        self.detail=QLabel()
        home.addWidget(self.detail)
        row=QHBoxLayout()
        for title in ['ON','OFF','알람 확인']:
            button=QPushButton(title)
            button.clicked.connect(lambda _,t=title:self.execute(t))
            row.addWidget(button)
        home.addLayout(row)
        home.addStretch()
        video=self.page('실시간 영상')
        self.preview=QLabel()
        self.preview.setAlignment(Qt.AlignCenter)
        video.addWidget(self.preview)
        self.history=QListWidget()
        self.page('알람·제어 이력').addWidget(self.history)
        settings=self.page('설정 및 진단')
        for label,attr,items in [('전력 시험','meter',['UNKNOWN','45.2','0.0','UNAVAILABLE','UNSUPPORTED','STALE','수신 중지']),('제어 응답','fault',['정상','timeout','mismatch']),('카메라','camera',['모의 영상','연결 끊김'])]:
            settings.addWidget(QLabel(label))
            box=QComboBox()
            box.addItems(items)
            setattr(self,attr,box)
            settings.addWidget(box)
        settings.addStretch()
        self.last=time.monotonic()
        self.timer=QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(2000)
        self.meter.currentTextChanged.connect(self.refresh)
        self.refresh()
    def page(self,title):
        w=QWidget()
        self.tabs.addTab(w,title)
        layout=QVBoxLayout(w)
        layout.setContentsMargins(30,26,30,26)
        layout.setSpacing(18)
        return layout
    def change(self,i,v):
        self.sim.sensor(i,v)
        self.refresh()
    def execute(self,t):
        if t=='알람 확인':self.sim.ack()
        elif QMessageBox.question(self,'모의 제어',f'시험 출력을 {t}으로 변경할까요?')==QMessageBox.Yes:
            result=self.sim.command(str(uuid.uuid4()),t,self.fault.currentText())
            self.statusBar().showMessage(result,5000)
        self.refresh()
    def closeEvent(self,event):
        self.timer.stop()
        if self.bridge:self.bridge.stop.set()
        self.sim.db.close()
        super().closeEvent(event)
    def refresh(self):
        s=self.sim
        v=self.meter.currentText()
        if self.bridge:
            self.connection.setText('SIMULATION   /   로컬 Relay   '+self.bridge.status)
            self.bridge.offer(s.sensors,v)
        if v in ['45.2','0.0']:
            self.last=time.monotonic()
            s.meter(float(v))
        elif v!='수신 중지':s.meter(None,v)
        elif time.monotonic()-self.last>=10 and s.watts is not None:s.meter(None,'STALE')
        alarm=list(s.db.execute('select sensor,ack from alarms'))
        self.banner.setStyleSheet('font:bold 22px "Malgun Gothic";color:'+('#ff7777' if alarm else '#6ce0d2' if s.sensors==['DRY']*2 else '#ffca75'))
        self.banner.setText('   '.join(f'S{i+1} 누수 경보 '+('확인됨' if ack else '미확인') for i,ack in alarm) or ('정상' if s.sensors==['DRY']*2 else '센서 확인 필요'))
        watts='--' if s.watts is None else f'{s.watts:.1f}'
        self.power.setText(f'출력   {s.output}                 {watts} W      /      {s.quality}')
        self.detail.setText(f'마지막 유효값    {s.last if s.last is not None else "--"} W     {s.observed or ""}')
        self.preview.setText('SIMULATION   /   '+(time.strftime('%H:%M:%S') if self.camera.currentIndex()==0 else '신호 없음'))
        self.history.clear()
        self.history.addItems(['    '.join(r) for r in s.db.execute('select * from history order by rowid desc limit 1000')])

if __name__=='__main__':
    app=QApplication(sys.argv)
    window=Dashboard(relay='--relay' in sys.argv)
    window.show()
    sys.exit(app.exec())
