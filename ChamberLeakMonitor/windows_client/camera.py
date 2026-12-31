"""Opt-in LAN RTSP input. Leave credentials out of settings and logs."""
import os
os.environ['QT_LOGGING_RULES'] = 'qt.multimedia.*=false'
import ipaddress
import time
from PySide6.QtCore import QUrl, Qt
from PySide6.QtMultimedia import QMediaPlayer, QVideoSink


def address(host, user, password, stream):
    ip = ipaddress.IPv4Address(host)
    if not any(ip in ipaddress.ip_network(net) for net in
               ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16')):
        raise ValueError()
    if not user or not password or stream not in (1, 2):
        raise ValueError()
    url = QUrl(f'rtsp://{ip}:554/stream{stream}')
    url.setUserName(user)
    url.setPassword(password)
    return url


class Camera:
    def __init__(self, parent):
        self.player = QMediaPlayer(parent)
        self.sink = QVideoSink(parent)
        self.player.setVideoSink(self.sink)
        self.sink.videoFrameChanged.connect(self.update)
        self.stop()

    def start(self, url):
        self.stop()
        self.active = True
        self.player.setSource(url)
        self.player.play()

    def stop(self):
        self.active = False
        self.player.stop()
        self.player.setSource(QUrl())
        self.image = None
        self.last = 0

    def update(self, frame):
        now = time.monotonic()
        if self.active and frame.isValid() and now-self.last >= .15:
            image = frame.toImage()
            if not image.isNull():
                self.image = image.scaled(640, 360, Qt.KeepAspectRatio)
                self.last = now

    def current(self):
        if self.active and time.monotonic()-self.last < 2:
            return self.image
