import asyncio,copy,json,os,time,uuid
from datetime import datetime,timezone
from pathlib import Path
from fastapi import HTTPException
from jsonschema import Draft202012Validator
from .store import Store

DEVICE='CHAMBER_01'
SCHEMAS=Path(__file__).resolve().parents[2]/'protocol'/'schemas'
VALIDATORS={t:Draft202012Validator(json.loads((SCHEMAS/(n+'.v1.json')).read_text()))
            for t,n in [('event','event'),('status','status'),('power/ack','power_ack')]}

def utc(seconds=0):
    return datetime.fromtimestamp(time.time()+seconds,timezone.utc).isoformat().replace('+00:00','Z')

def epoch(value):
    if not isinstance(value,str) or not value.endswith('Z'):raise ValueError('UTC required')
    return datetime.fromisoformat(value[:-1]+'+00:00').timestamp()

def uid():return str(uuid.uuid4())

class Relay:
    def __init__(self,db,controls=False,remote_on=False):
        self.store=Store(db)
        self.controls=controls
        self.remote_on=remote_on
        self.lock=asyncio.Lock()
        self.listeners=set()
        self.sessions={}
        self.stream=None
        self.publisher=None
        self.broker=None
        self.live=0
        self.rev=0
        self.state=None
        self.pending=None
        self.retired=set()

    async def start(self):
        await self.store.run(self.store.connect)
        self.events=await self.store.all('event')
        self.commands=await self.store.all('command')
        self.tokens=await self.store.all('push')
        self.deliveries=await self.store.all('delivery')
        for k,c in self.commands.items():
            if c['state']=='PENDING':
                c['state']='UNKNOWN'
                await self.store.save(('command',k,c))
        previous=(await self.store.all('snapshot')).get(DEVICE)
        if previous:
            self.state=previous['data']
            self.rev=previous['revision']+1

    def disconnected(self):
        self.live=0
        self.broadcast(self.snapshot())

    def online(self):
        return bool(self.live and self.state and time.monotonic()-self.live<20)

    def snapshot(self):
        data=copy.deepcopy(self.state)
        online=self.online()
        if data:
            p=data['power']
            if not online:
                data['sensor_link']='OFFLINE'
                for s in data['sensors'].values():s['state']='UNKNOWN'
                p.update(output='UNKNOWN',quality='UNKNOWN')
            if p['meter_quality']=='VALID' and (not online or time.time()-epoch(p['meter_observed_at'])>=10):
                p.update(watts=None,meter_quality='STALE')
        return dict(v=1,type='state',revision=self.rev,device_id=DEVICE,online=online,data=data)

    def broadcast(self,message):
        for q in tuple(self.listeners):
            if q.full():
                self.listeners.discard(q)
                while not q.empty():q.get_nowait()
                q.put_nowait(None)
            else:q.put_nowait(message)

    def send(self,topic,data):
        return bool(self.broker and self.broker.send(topic,data))

    def fanout(self,frame):
        for session in self.sessions.values():
            queue=session['queue']
            if queue is None:continue
            if queue.full():queue.get_nowait()
            queue.put_nowait(frame)

    async def ingest(self,topic,d):
        if d.get('device_id')!=DEVICE or d.get('v')!=1:return False
        json.dumps(d,allow_nan=False)
        if topic in VALIDATORS and not VALIDATORS[topic].is_valid(d):return False
        async with self.lock:
            now=time.time()
            if topic=='event':
                if epoch(d['ts'])>now+3:return False
                k=str(uuid.UUID(d['event_id']))
                if k not in self.events:
                    row=dict(d,ack=False)
                    await self.store.save(('event',k,row))
                    self.events[k]=row
                    self.broadcast(dict(type='incident',data=row))
                self.send('event/ack',dict(v=1,device_id=DEVICE,event_id=k,stored=True))
                return True
            if not -3<=now-epoch(d['ts'])<20:return False
            sid=d.get('session_id')
            if not sid:return False
            if topic=='status':
                if sid in self.retired:return False
                if self.state:
                    old=self.state
                    if sid==old['session_id']:
                        if d['state_seq']<=old['state_seq'] or epoch(d['ts'])<epoch(old['ts']):return False
                    elif epoch(d['ts'])<=epoch(old['ts']):return False
                p=d['power']
                if p['meter_quality']=='VALID':
                    observed=epoch(p['meter_observed_at'])
                    if observed>now+3:return False
                    previous=self.state and self.state['power'].get('meter_observed_at')
                    if previous and observed<epoch(previous):return False
                elif p['meter_observed_at'] is not None:
                    epoch(p['meter_observed_at'])
                await self.store.save(('snapshot',DEVICE,dict(data=d,revision=self.rev+1)))
                if self.state and sid!=self.state['session_id']:
                    self.retired.add(self.state['session_id'])
                    self.sessions.clear()
                    self.stream=None
                self.state=d
                self.live=time.monotonic()
                self.rev+=1
                self.broadcast(self.snapshot())
                return True
            if not self.state or sid!=self.state['session_id']:return False
            if topic=='presence' and (d.get('online') is False or d.get('state')=='offline'):
                self.disconnected()
            elif topic=='power/ack' and self.pending and d['command_id']==self.pending:
                c=self.commands[self.pending]
                if d['desired']!=c['desired']:return False
                if d['state'] not in ('SUCCEEDED','FAILED','UNKNOWN','REJECTED','EXPIRED'):return False
                result=d['state']
                if result=='SUCCEEDED' and (d['observed_output']!=c['desired'] or d['result_code']!='READBACK_MATCH'):
                    result='FAILED'
                if now>=epoch(c['expires_at']):result='UNKNOWN'
                await self.finish(result,d)
            else:return False
            return True

    async def finish(self,result,ack=None):
        k=self.pending
        c=dict(self.commands[k],state=result,readback=ack)
        await self.store.save(('command',k,c))
        self.commands[k]=c
        self.pending=None
        self.broadcast(dict(type='command_result',data=c))

    async def command(self,user,key,body):
        async with self.lock:
            if user!='operator' or not self.controls:raise HTTPException(403)
            for c in self.commands.values():
                if c['actor_id']==user and c['key']==key:
                    if (c['desired'],c['reason'])!=(body.desired,body.reason):raise HTTPException(409)
                    return c
            if not self.online() or not self.broker or not self.broker.connected or time.time()-epoch(self.state['ts'])>=6:raise HTTPException(503)
            s=self.state
            if self.pending or s['mode']!='hardware' or not s['capabilities']['real_power_enabled']:raise HTTPException(409)
            if s['power']['quality']!='VALID' or s['power']['output'] not in ('ON','OFF'):raise HTTPException(409)
            if body.desired=='ON' and not (self.remote_on and s['capabilities']['allow_remote_on']
                    and s['sensor_link']=='ONLINE' and all(v['state']=='DRY' for v in s['sensors'].values())):
                raise HTTPException(409)
            k=uid()
            packet=dict(v=1,device_id=DEVICE,session_id=s['session_id'],command_id=k,
                        desired=body.desired,actor_id=user,reason=body.reason,issued_at=utc(),expires_at=utc(10))
            c=dict(packet,key=key,state='PENDING')
            await self.store.save(('command',k,c))
            self.pending=k
            self.commands[k]=c
            if not self.send('power/cmd',packet):await self.finish('UNKNOWN')
            return self.commands[k]

    def video_request(self,action):
        if self.stream and self.state:
            return self.send('video/request',dict(v=1,device_id=DEVICE,session_id=self.state['session_id'],
                ts=utc(),video_session_id=self.stream,action=action,expires_at=utc(120)))

    def remove(self,k):
        self.sessions.pop(k,None)
        if not self.sessions and self.stream:
            self.video_request('close')
            self.stream=None

    async def tick(self):
        prior=None
        last=time.monotonic()
        while True:
            await asyncio.sleep(.25)
            async with self.lock:
                if self.pending and epoch(self.commands[self.pending]['expires_at'])<=time.time():
                    await self.finish('UNKNOWN')
                for k,x in list(self.sessions.items()):
                    if x['expires']<=time.monotonic():self.remove(k)
                snap=self.snapshot()
                flags=(snap['online'],snap['data'] and snap['data']['power']['meter_quality'])
                if prior and prior!=flags:
                    self.rev+=1
                    self.broadcast(self.snapshot())
                prior=flags
                if time.monotonic()-last>=15:
                    self.broadcast(dict(type='heartbeat',ts=utc()))
                    last=time.monotonic()
