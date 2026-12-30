"""Optional loopback simulation bridge, latest state only."""
from queue import Empty,Full,Queue
from threading import Thread,Event
import httpx

class LocalBridge:
    def __init__(self,client=None):
        self.queue=Queue(maxsize=1)
        self.stop=Event()
        self.client=client
        self.status='연결 대기'
        self.worker=Thread(target=self.run,daemon=True)
    def offer(self,sensors,meter):
        if meter=='수신 중지':return
        try:self.queue.get_nowait()
        except Empty:pass
        self.queue.put_nowait(dict(s1=sensors[0],s2=sensors[1],meter=meter))
    def run(self):
        client=self.client or httpx.Client(base_url='http://127.0.0.1:8765',timeout=1.5,trust_env=False)
        try:
            while not self.stop.is_set():
                try:params=self.queue.get(timeout=.25)
                except Empty:continue
                try:
                    response=client.post('/simulate',params=params)
                    response.raise_for_status()
                    self.status='연결됨   /   revision '+str(response.json()['revision'])
                except (httpx.HTTPError,ValueError,KeyError):
                    self.status='연결 끊김'
        finally:
            if not self.client:client.close()
