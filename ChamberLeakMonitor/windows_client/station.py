"""Single-port Windows publisher for local TLS and Ubuntu Relay."""
import queue
import asyncio, json, re, time, uuid
from threading import Event, Thread, Lock
import aiohttp
from .core import utc


from .shutdown import AsyncWorker


class Station(AsyncWorker):
    def __init__(self, host, token, context=True):
        if not re.fullmatch(r'[a-zA-Z0-9.-]+(:[0-9]{1,5})?',host) or not token:
            raise ValueError()
        self.host=host
        self.feed=None
        self.personal=False
        self.invites=queue.Queue(1)
        self.invite_ready=False
        self.url='wss://'+host+'/station/v1/ws/state'
        self.context=context
        self.token=token
        self.stop=Event()
        self.status='연결 대기'
        self.lock=Lock()
        self.latest=None
        self.pending={}
        self.wet=[False,False]
        self.sid=str(uuid.uuid4())
        self.seq=0
        self.bench=False
        self.blockers={}
        self.incoming=queue.Queue(1)
        self.result=None
        self.connected=False
        self.worker=Thread(target=self.run,daemon=True)

    def offer(self,sensors,power,frame):
        with self.lock:
            self.seq+=1
            base=dict(v=1,device_id='CHAMBER_01',session_id=self.sid,ts=utc())
            probes={}
            for i,state in enumerate(sensors):
                key=f'S{i+1}'
                probes[key]=dict(state=state,raw={'DRY':1,'WET':0}.get(state,1))
                if state in ('DRY','WET') and (state=='WET')!=self.wet[i]:
                    self.wet[i]=state=='WET'
                    eid=str(uuid.uuid4())
                    self.pending[eid]=dict(**base,event_id=eid,type='LEAK_DETECTED' if self.wet[i] else 'LEAK_CLEARED',
                        sensor_id=key,severity='CRITICAL' if self.wet[i] else 'INFO',source_seq=self.seq,
                        source_quality='VALID',snapshot_pending=False)
            self.latest=(dict(**base,state_seq=self.seq,mode='simulator',sensors=probes,
                sensor_link='ONLINE',power=power,
                camera=dict(state='ONLINE' if frame else 'OFFLINE',fps=1 if frame else 0),
                capabilities=dict(real_power_enabled=False,allow_remote_on=False,power_meter=True)),frame)

    def run(self):
        try:asyncio.run(self.supervise(self.loop))
        finally:
            self.connected=False
            self.invite_ready=False

    async def loop(self):
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as client:
            media_tasks=[]
            try:
                await self.publish(client,media_tasks)
            finally:
                for task in media_tasks:task.cancel()
                await asyncio.gather(*media_tasks,return_exceptions=True)

    async def publish(self,client,media_tasks):
        while not self.stop.is_set():
            try:
                async with client.ws_connect(self.url,ssl=self.context,headers={'Authorization':'Bearer '+self.token},
                                             heartbeat=12,max_msg_size=4096) as ws:
                    self.connected=True
                    last=0
                    while not self.stop.is_set():
                        with self.lock:
                            pair=self.latest
                            events=list(self.pending.values())[:20]
                        if not pair or last==pair[0]['state_seq']:
                            await asyncio.sleep(.1)
                            continue
                        state,frame=pair
                        report=self.result
                        packet=dict(media_v=1,status=state,events=events,bench=self.bench,result=report,blocks=self.blockers)
                        request=None
                        if self.invite_ready and not self.invites.empty():
                            role,expiry,reply=self.invites.get_nowait()
                            if time.monotonic()<expiry:
                                request=reply
                                packet['invite']=role
                        sent=time.monotonic()
                        await ws.send_json(packet)
                        result=await ws.receive_json(timeout=6)
                        if self.feed and hasattr(self.feed,'link'):
                            self.feed.link.rtt=(time.monotonic()-sent)*1000
                            self.feed.link.check=time.monotonic()
                        if result['seq']!=state['state_seq']:raise ValueError()
                        if result.get('media_v')==1 and not media_tasks:
                            from .visual import media
                            media_tasks.extend(asyncio.create_task(media(self,client,lane)) for lane in ('live','photo'))
                        self.personal=result.get('personal_v')==1
                        self.invite_ready=bool(result.get('invite_generation'))
                        if self.invite_ready:self.shared_generation=result['invite_generation']
                        if request is not None:request.put(result.get('code'))
                        if self.result is report:self.result=None
                        if 'command' in result and self.bench and not self.incoming.full():
                            self.incoming.put_nowait(result['command'])
                        last=result['seq']
                        with self.lock:
                            for key in result['stored']:self.pending.pop(key,None)
                        if frame and result['video']:await ws.send_bytes(frame)
                        self.status=f'WSS 수신 확인 · {last}'
            except (aiohttp.ClientError,asyncio.TimeoutError,ValueError,TypeError,KeyError,OSError):
                self.invite_ready=False
                self.connected=False
                self.status='연결 끊김 · 서버 주소, 인증서 및 station 토큰 확인 · 재시도 중'
                await asyncio.sleep(3)
