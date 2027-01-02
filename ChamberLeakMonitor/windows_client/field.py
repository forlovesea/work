"""Mixed bench: virtual leak inputs, physical P110M telemetry. No pump writes."""
import asyncio
from contextlib import suppress
from datetime import datetime,timezone
import queue
import sqlite3
import threading
import time
import uuid

from kasa import Discover
from .probe import read


def utc():
    return datetime.now(timezone.utc).isoformat(timespec='milliseconds').replace('+00:00','Z')


class Incidents:
    def __init__(self,path):
        self.path=path
        self.db=sqlite3.connect(path)
        self.db.executescript("""
          pragma journal_mode=WAL;
          create table if not exists leaks(id integer primary key,sensor text,opened text,ack text,recovered text,closed text);
          create unique index if not exists active on leaks(sensor) where recovered is null;
          create table if not exists readings(ts text,watts real,quality text,output text);
          create table if not exists audit(ts text,detail text);
          create table if not exists bench(id text primary key,desired text,result text);
          update bench set result='UNKNOWN' where result='PENDING';
        """)
        from .journal import initialize
        initialize(self.db)
        self.state=['UNKNOWN','UNKNOWN']
        self.inputs=self.state.copy()
        self.since=[0,0]

    def sample(self,p):
        with self.db:
            self.db.execute('insert into readings values(?,?,?,?)',(utc(),p['watts'],p['meter_quality'],p['output']))
            self.db.execute('delete from readings where rowid <= (select max(rowid) from readings)-43200')

    def recent(self):
        return list(self.db.execute('select ts,watts,quality,output from readings order by rowid desc limit 300'))[::-1]

    def log(self,detail):
        self.db.execute('insert into audit values(?,?)',(utc(),detail))

    def request(self,i,state,now):
        if state not in ('UNKNOWN','DRY','WET'):
            raise ValueError()
        if self.inputs[i]!=state:
            self.inputs[i]=state
            self.since[i]=now

    def tick(self,now):
        changes=[]
        for i,value in enumerate(self.inputs):
            if self.state[i]==value or now-self.since[i]<{'UNKNOWN':0,'WET':.3,'DRY':3}[value]:
                continue
            name=f'S{i+1}'
            with self.db:
                if value=='WET':
                    self.db.execute('insert or ignore into leaks(sensor,opened) values(?,?)',(name,utc()))
                if value=='DRY':
                    self.db.execute('update leaks set recovered=? where sensor=? and recovered is null',(utc(),name))
                self.log(f'SIM {name} {value}')
            self.state[i]=value
            changes.append((name,value))
        return changes

    def open(self):
        return list(self.db.execute('select id,sensor,opened,ack,recovered from leaks where closed is null order by id desc'))

    def acknowledge(self,key):
        with self.db:
            if self.db.execute('update leaks set ack=? where id=? and ack is null',(utc(),key)).rowcount:
                self.log(f'SIM #{key} ACK')

    def close(self,key):
        with self.db:
            if self.db.execute('update leaks set closed=? where id=? and ack is not null and recovered is not null and closed is null',(utc(),key)).rowcount:
                self.log(f'SIM #{key} CLOSED')

    def reserve(self,key,target,actor=None,owner=None,reason=None):
        with self.db:
            ok=self.db.execute("insert or ignore into bench values(?,?,'PENDING')",(key,target)).rowcount
            if ok:
                if actor:
                    from .journal import append
                    context='S1 '+self.state[0]+' / S2 '+self.state[1]+' / 경보 '+(','.join('#'+str(r[0]) for r in self.open()) or '없음')
                    append(self.db,key,actor,owner,reason,context)
                self.log(f'BENCH {key} {target} PENDING')
        return bool(ok)

    def finish(self,key,result):
        with self.db:
            self.db.execute('update bench set result=? where id=?',(result,key))
            self.log(f'BENCH {key} {result}')


def check_model(device):
    if device.model.split('(')[0].strip().upper()!='P110M':
        raise ValueError('model')


async def bench_once(device,target,allowed,record=None):
    if target not in ('ON','OFF') or not allowed():
        return 'REJECTED'
    initial=await read(device)
    check_model(device)
    if initial[0]=='UNKNOWN' or not allowed():
        return 'REJECTED'
    if initial[0]!=target:
        # python-kasa 0.7.7 SmartDevice.set_state defaults to three retries.
        await device.protocol.query({'set_device_info':{'device_on':target=='ON'}},retry_count=0)
    result=await read(device)
    if record is not None:record(*result)
    if result[0]=='UNKNOWN':
        return 'UNKNOWN'
    return 'SUCCEEDED' if result[0]==target else 'FAILED'


from .shutdown import AsyncWorker


class Plug(AsyncWorker):
    def __init__(self,ip,user,password):
        self.stop=threading.Event()
        self.permit=threading.Event()
        self.commands=queue.Queue(1)
        self.results=queue.Queue()
        self.sample=('UNKNOWN',None,'UNKNOWN',0,None,None)
        self.error=''
        self.worker=threading.Thread(target=asyncio.run,args=(self.supervise(self.run,ip,user,password),),daemon=True)
        self.worker.start()

    def snapshot(self):
        output,w,q,at,observed,last=self.sample
        if at and time.monotonic()-at>=10:
            output,w,q='UNKNOWN',None,'STALE'
        return dict(output=output,watts=w,meter_quality=q,meter_observed_at=observed,
                    last_watts=last,quality='UNKNOWN' if output=='UNKNOWN' else 'VALID')

    def record(self,output,w,q):
        _,_,_,_,observed,last=self.sample
        if q=='VALID':
            observed,last=utc(),w
        self.sample=(output,w,q,time.monotonic(),observed,last)

    async def run(self,ip,user,password):
        device=None
        identity=None
        deadline=0
        try:
            while not self.stop.is_set():
                try:
                    key,target,expires=self.commands.get_nowait()
                except queue.Empty:
                    key=None
                if key:
                    result='EXPIRED'
                    if device and time.monotonic()<expires:
                        def allowed():
                            return self.permit.is_set() and not self.stop.is_set() and time.monotonic()<expires
                        try:
                            result=await asyncio.wait_for(bench_once(device,target,allowed,self.record),expires-time.monotonic())
                        except Exception:
                            result='UNKNOWN'
                    if result!='SUCCEEDED':self.record('UNKNOWN',None,'UNAVAILABLE')
                    self.results.put((key,result))
                    deadline=0
                if time.monotonic()<deadline:
                    await asyncio.sleep(.1)
                    continue
                deadline=time.monotonic()+2
                try:
                    if not device:
                        device=await asyncio.wait_for(Discover.discover_single(ip,username=user,password=password,timeout=4),8)
                    if device is None:
                        raise ConnectionError()
                    sample=await asyncio.wait_for(read(device),5)
                    check_model(device)
                    if device.device_id in (None,'','None') or identity not in (None,device.device_id):
                        raise ValueError()
                    identity=device.device_id
                    self.record(*sample)
                    self.error=''
                except Exception as exc:
                    self.permit.clear()
                    self.record('UNKNOWN',None,'UNAVAILABLE')
                    self.error='모델·기기 확인 필요' if isinstance(exc,ValueError) else type(exc).__name__
                    if device:
                        with suppress(Exception):
                            await asyncio.wait_for(device.disconnect(),2)
                    device=None
                    deadline=time.monotonic()+3
        finally:
            if device:
                with suppress(Exception):
                    await asyncio.wait_for(device.disconnect(),2)
