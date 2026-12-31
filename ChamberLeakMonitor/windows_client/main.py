import sys,uuid,time
from PySide6.QtWidgets import (QApplication,QMainWindow,QWidget,QVBoxLayout,QHBoxLayout,
    QLabel,QTabWidget,QPushButton,QComboBox,QMessageBox,QListWidget)
from PySide6.QtCore import QTimer,Qt
from .core import Simulator
from .station import Station
from .camera import Camera,address
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QLineEdit
from PySide6.QtGui import QImage,QPainter,QColor,QFont
from PySide6.QtCore import QBuffer,QIODevice

class Dashboard(QMainWindow):
    def __init__(self,path='simulation.db',relay=False):
        super().__init__()
        self.setWindowTitle('챔버 누수 감시 v0.0.3   /   SIMULATION')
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
        self.camera.addItem('실제 RTSP · 직접 시작 필요')
        self.source=Camera(self)
        self.camera.currentIndexChanged.connect(lambda _:self.stop_camera())
        self.cam_host=QLineEdit()
        self.cam_host.setPlaceholderText('카메라 사설 IPv4 주소')
        self.cam_user=QLineEdit()
        self.cam_user.setPlaceholderText('카메라 계정')
        self.cam_pass=QLineEdit()
        self.cam_pass.setEchoMode(QLineEdit.Password)
        self.cam_pass.setPlaceholderText('카메라 암호')
        self.stream=QComboBox()
        self.stream.addItems(['stream1','stream2'])
        self.cam_toggle=QPushButton('실제 영상 시작')
        self.cam_toggle.clicked.connect(self.toggle_camera)
        row=QHBoxLayout()
        for w in (self.cam_host,self.cam_user,self.cam_pass,self.stream,self.cam_toggle):row.addWidget(w)
        settings.addLayout(row)
        settings.addStretch()
        net=self.page('WSS')
        net.addWidget(QLabel('격리 시험 전용  /  모의 상태 · 누수 알람 · 시험 영상'))
        self.host=QLineEdit()
        self.host.setPlaceholderText('서버 주소:11443')
        self.secret=QLineEdit()
        self.secret.setPlaceholderText('시험용 station 토큰')
        self.secret.setEchoMode(QLineEdit.Password)
        self.toggle=QPushButton('연결')
        self.toggle.clicked.connect(self.connect_station)
        self.station=None
        self.net_status=QLabel('미연결')
        for widget in (self.host,self.secret,self.toggle,self.net_status):net.addWidget(widget)
        net.addStretch()
        self.last=time.monotonic()
        self.timer=QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(1000)
        self.meter.currentTextChanged.connect(self.refresh)
        self.refresh()
    def stop_camera(self):
        self.source.stop()
        self.cam_toggle.setText('실제 영상 시작')
        self.preview.clear()

    def toggle_camera(self):
        if self.source.active:
            self.stop_camera()
            return
        try:
            url=address(self.cam_host.text().strip(),self.cam_user.text(),self.cam_pass.text(),self.stream.currentIndex()+1)
        except ValueError:
            self.statusBar().showMessage('사설 IPv4 주소와 카메라 계정을 확인하세요',5000)
            return
        if QMessageBox.question(self,'실제 카메라','WSS 연결 시 시험 서버의 영상 시청자에게 실제 영상이 전송됩니다. 시작할까요?')!=QMessageBox.Yes:return
        self.camera.setCurrentIndex(2)
        self.cam_pass.clear()
        self.source.start(url)
        self.cam_toggle.setText('영상 중지')

    def connect_station(self):
        if self.station:
            self.station.stop.set()
            self.station=None
            self.toggle.setText('연결')
            self.net_status.setText('미연결')
            self.connection.setText('SIMULATION / WSS 미연결')
        else:
            try:self.station=Station(self.host.text().strip(),self.secret.text().strip())
            except ValueError:
                self.net_status.setText('주소와 토큰을 확인하세요')
                return
            self.secret.clear()
            self.station.worker.start()
            self.toggle.setText('연결 종료')
        self.host.setEnabled(not self.station)
        self.secret.setEnabled(not self.station)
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
        self.source.stop()
        self.timer.stop()
        if self.station:self.station.stop.set()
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
        live=self.source.current()
        if self.camera.currentIndex()==2:
            if live is None:self.preview.setText('RTSP · 신호 없음')
            else:self.preview.setPixmap(QPixmap.fromImage(live))
        self.history.clear()
        if self.station:
            self.net_status.setText(self.station.status)
            self.connection.setText('SIMULATION  /  '+self.station.status)
            frame=None
            if self.camera.currentIndex()==0:
                image=QImage(640,360,QImage.Format_RGB32)
                image.fill(QColor('#13253b'))
                painter=QPainter(image)
                painter.setPen(QColor('#67eed6'))
                painter.setFont(QFont('Arial',20))
                painter.drawText(image.rect(),Qt.AlignCenter,self.preview.text()+'\n'+'  /  '.join(s.sensors))
                painter.end()
            elif live is not None:
                image=live.copy()
                painter=QPainter(image)
                painter.fillRect(0,0,230,28,QColor('#13253b'))
                painter.setPen(QColor('white'))
                painter.drawText(8,20,'LIVE RTSP / SIM SENSORS')
                painter.end()
            else:image=None
            if image is not None:
                buf=QBuffer()
                buf.open(QIODevice.WriteOnly)
                image.save(buf,'JPEG',78)
                if 0<buf.size()<=262144:frame=bytes(buf.data())
            self.station.offer(s.sensors,dict(output=s.output,quality='VALID',watts=s.watts,
                meter_quality=s.quality,meter_observed_at=s.observed,last_watts=s.last),frame)
        self.history.addItems(['    '.join(r) for r in s.db.execute('select * from history order by rowid desc limit 1000')])

if __name__=='__main__':
    app=QApplication(sys.argv)
    window=Dashboard(relay='--relay' in sys.argv)
    window.show()
    sys.exit(app.exec())
