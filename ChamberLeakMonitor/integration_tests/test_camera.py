import os
import time

import pytest

from windows_client.camera import address


@pytest.mark.parametrize('host',['127.0.0.1','169.254.1.1','8.8.8.8','224.0.0.1','host:554','::1'])
def test_reject_non_lan(host):
    with pytest.raises(ValueError):
        address(host,'user','password',1)


def test_lan():
    url=address('192.168.1.2','user@home','a:b@/c',2)
    assert url.host()=='192.168.1.2'
    assert url.password()=='a:b@/c'
    assert url.path()=='/stream2'


def test_preview_expiry(tmp_path):
    os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
    from PySide6.QtGui import QImage
    from PySide6.QtMultimedia import QVideoFrame
    from windows_client.main import QApplication,Dashboard,Station
    app=QApplication.instance() or QApplication([])
    window=Dashboard(str(tmp_path/'camera.db'))
    try:
        window.station=Station('localhost:11443','test')
        window.camera.setCurrentIndex(2)
        window.refresh()
        assert window.station.latest[1] is None
        window.source.active=True
        image=QImage(640,360,QImage.Format_RGB32)
        image.fill(0xffabcdef)
        window.source.update(QVideoFrame(image))
        window.refresh()
        assert window.station.latest[1].startswith(b'\xff\xd8')
        window.source.last=time.monotonic()-3
        window.refresh()
        assert window.station.latest[1] is None
        assert window.station.latest[0]['camera']['state']=='OFFLINE'
        window.stop_camera()
        assert window.source.current() is None
    finally:
        window.close()
        app.processEvents()
