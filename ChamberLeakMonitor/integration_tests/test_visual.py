import numpy as np
import cv2 as cv
import time
from windows_client.webcam_lan import Feed
from windows_client.visual import fit,still,store,Link


def test_photo(tmp_path):
    feed=Feed()
    image=np.zeros((1440,2560,3),np.uint8)
    feed.frame=(time.monotonic(),b'',image)
    data=still(feed)
    assert cv.imdecode(np.frombuffer(data,np.uint8),1).shape==image.shape
    assert fit(image,640).shape==(360,640,3)
    files=[store(data,tmp_path) for _ in range(32)]
    assert not files[1].exists() and files[-1].exists()
    assert len(list(tmp_path.glob('*.jpg')))==30
    feed.stop.set()
    assert not still(feed)


def test_rate():
    link=Link()
    for _ in range(7):link.sample(50000,.2)
    assert link.level==3
    for _ in range(5):link.sample(50000,2)
    assert link.level==0
