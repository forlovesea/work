"""Read-only diagnostics. No actuator or MQTT commands."""
import argparse,time,getpass,ipaddress
from urllib.parse import quote
from serial import Serial,SerialException
from serial.tools.list_ports import comports
from .core import SerialState

def serial_monitor(port):
    while True:
        try:
            rx=SerialState()
            with Serial(port,115200,timeout=.2) as stream:
                last=time.monotonic()
                while True:
                    data=stream.read(min(512,max(stream.in_waiting,1)))
                    now=time.monotonic()
                    for frame in rx.update(data,now):
                        print(rx.session,frame['seq'],rx.states(now),'DEGRADED' if rx.degraded else 'ONLINE',rx.rx.errors)
                        last=now
                    if now-last>=5:
                        print('COMM_LOST',rx.states(now))
                        break
        except SerialException:print('DISCONNECTED')
        time.sleep(2)

def camera(host,channel):
    import os
    os.environ['OPENCV_FFMPEG_CAPTURE_OPTIONS']='rtsp_transport;tcp'
    os.environ['OPENCV_LOG_LEVEL']='SILENT'
    os.environ['OPENCV_FFMPEG_LOGLEVEL']='-8'
    import cv2
    from PySide6.QtWidgets import QApplication,QLabel
    from PySide6.QtGui import QImage,QPixmap
    from PySide6.QtCore import QTimer
    import threading,collections
    if not host.is_private or host.is_loopback or host.is_link_local:raise ValueError('LAN only')
    user=quote(getpass.getpass('Camera account: '),safe='')
    secret=quote(getpass.getpass('Camera password: '),safe='')
    url=f'rtsp://{user}:{secret}@{host}:554/stream{channel}'
    frames=collections.deque(maxlen=1)
    stop=threading.Event()
    def worker():
        while not stop.is_set():
            cap=cv2.VideoCapture(url,cv2.CAP_FFMPEG,[cv2.CAP_PROP_OPEN_TIMEOUT_MSEC,4000,cv2.CAP_PROP_READ_TIMEOUT_MSEC,3000])
            try:
                while not stop.is_set() and cap.isOpened():
                    ok,frame=cap.read()
                    if not ok:break
                    frames.append((time.monotonic(),cv2.resize(frame,(960,540))))
            finally:cap.release()
            stop.wait(2)
    app=QApplication([])
    view=QLabel('CONNECTING')
    view.resize(960,540)
    def draw():
        if not frames or time.monotonic()-frames[-1][0]>3:
            view.setText('STALE / OFFLINE')
            return
        _,frame=frames[-1]
        image=QImage(frame.data,960,540,frame.strides[0],QImage.Format_BGR888)
        view.setPixmap(QPixmap.fromImage(image))
    timer=QTimer()
    timer.timeout.connect(draw)
    timer.start(67)
    thread=threading.Thread(target=worker)
    thread.start()
    view.show()
    try:app.exec()
    finally:
        stop.set()
        thread.join()

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    group=parser.add_mutually_exclusive_group()
    group.add_argument('--port')
    group.add_argument('--camera',type=ipaddress.IPv4Address)
    parser.add_argument('--channel',type=int,choices=[1,2],default=2)
    args=parser.parse_args()
    if args.port:serial_monitor(args.port)
    elif args.camera:camera(args.camera,args.channel)
    else:print([item.device for item in comports()])
