"""Camera transfer independent of alarm and command acknowledgements."""
import asyncio
import threading
import time
from pathlib import Path
import cv2 as cv

WIDTHS=(640,1280,1920,2560)
CHUNK=196608
_capture=threading.Lock()


def fit(image,width):
    h,w=image.shape[:2]
    return image if w<=width else cv.resize(image,(width,round(h*width/w)),interpolation=cv.INTER_AREA)


def encode(image,quality):
    ok,data=cv.imencode('.jpg',image,[cv.IMWRITE_JPEG_QUALITY,quality])
    return data.tobytes() if ok and data.size<=8388608 else b''


def still(feed):
    with _capture:
        if not feed or feed.stop.is_set():return b''
        if feed.main_url:
            cap=cv.VideoCapture(feed.main_url,cv.CAP_FFMPEG,[
                cv.CAP_PROP_OPEN_TIMEOUT_MSEC,4000,cv.CAP_PROP_READ_TIMEOUT_MSEC,3500])
            try:
                ok,image=cap.read()
                if not ok:return b''
            finally:cap.release()
        else:
            frame=feed.current()
            if not frame:return b''
            image=frame[2]
        return b'' if feed.stop.is_set() else encode(image,98)


def store(data,folder):
    if not data:raise ValueError()
    folder.mkdir(parents=True,exist_ok=True)
    name=folder/('Chamber_'+time.strftime('%Y%m%d_%H%M%S')+'_'+str(time.time_ns())+'.jpg')
    name.write_bytes(data)
    for old in sorted(folder.glob('Chamber_*.jpg'))[:-30]:
        if old.stem.split('_')[-1].isdigit():old.unlink()
    return name


class Link:
    def __init__(self):
        self.level=1
        self.good=0
        self.at=0
        self.check=0
        self.rtt=0
        self.rate=0
        self.bars=0

    def sample(self,n,seconds):
        self.at=time.monotonic()
        self.rate=n*8/max(.001,seconds)/1e6
        self.bars=1+sum(seconds<t for t in (.95,.55,.28))
        if seconds>.8:
            self.level=max(0,self.level-1)
            self.good=0
        elif seconds<.42:
            self.good+=1
            if self.good>=3:
                self.level=min(3,self.level+1)
                self.good=0
        else:self.good=0

    def label(self):
        if time.monotonic()-self.at>5:
            if time.monotonic()-self.check>5:return '····  연결 대기'
            bars=1+sum(self.rtt<t for t in (600,250,100))
            return '▂▄▆█'[:bars]+'·'*(4-bars)+f'  응답 {self.rtt:.0f} ms'
        return '▂▄▆█'[:self.bars]+ '·'*(4-self.bars)+f'  {self.rate:.2f} Mbps'


async def media(st,client,lane):
    while not st.stop.is_set():
        try:
            async with client.ws_connect(st.url,ssl=st.context,headers={
                'Authorization':'Bearer '+st.token,'X-Chamber-Media':lane},max_msg_size=128) as ws:
                while not st.stop.is_set():
                    key=await ws.receive_str(timeout=10)
                    feed=st.feed
                    data=b''
                    if feed and key!='ping':
                        if lane=='photo' and key=='photo':
                            data=await asyncio.to_thread(still,feed)
                        elif lane=='live' and key in ('640','1280','1920','2560'):
                            frame=feed.current()
                            if frame:
                                width=min(int(key),feed.limit or WIDTHS[feed.link.level])
                                data=await asyncio.to_thread(lambda:encode(fit(frame[2],width),88))
                        if feed.stop.is_set() or feed is not st.feed:data=b''
                    start=time.monotonic()
                    await ws.send_str(str(len(data)))
                    for i in range(0,len(data),CHUNK):
                        await ws.send_bytes(data[i:i+CHUNK])
                    if await ws.receive_str(timeout=16)!='ok':break
                    if data and lane=='live':feed.link.sample(len(data),time.monotonic()-start)
        except Exception:
            await asyncio.sleep(2)
