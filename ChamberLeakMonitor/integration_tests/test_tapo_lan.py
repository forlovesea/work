from contextlib import nullcontext
import pytest
from windows_client import webcam_lan as lan


@pytest.mark.parametrize('ip',['127.0.0.1','8.8.8.8','192.168.0.2:554','192.168.0.2/path',''])
def test_bad_camera(ip):
    with pytest.raises(ValueError):
        lan.tapo_url(ip,'user','secret','stream2')


@pytest.mark.parametrize('stream',['stream1','stream2'])
def test_stream(monkeypatch,stream):
    feed=lan.Feed()
    ip='192.168.1.22'
    url=lan.tapo_url(ip,'a@b','x:#/?',stream)
    assert url==f'rtsp://a%40b:x%3A%23%2F%3F@{ip}:554/{stream}'
    calls=[]
    def connect(target,timeout):
        assert target==(ip,554)
        calls.append(target)
        if len(calls)==1:
            raise OSError()
        return nullcontext()

    class Camera:
        reads=0
        def __init__(self,source,backend,params):
            assert source==url and backend==lan.cv.CAP_FFMPEG
        def isOpened(self):
            return True
        def read(self):
            if self.reads:
                frame=feed.current()
                assert frame[1].startswith(b'\xff\xd8')
                assert frame[2].shape==(720,1280,3)
                feed.stop.set()
                return False,None
            self.reads+=1
            return True,lan.np.zeros((720,1280,3),dtype='uint8')
        def release(self):
            calls.append('release')

    monkeypatch.setattr(lan.socket,'create_connection',connect)
    monkeypatch.setattr(lan.cv,'VideoCapture',Camera)
    monkeypatch.setattr(feed.stop,'wait',lambda seconds:None)
    feed.network(ip,url)
    assert calls==[(ip,554),(ip,554),'release']
    assert feed.current() is None
