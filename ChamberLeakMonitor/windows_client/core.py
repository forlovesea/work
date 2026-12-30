from datetime import datetime,timezone
import sqlite3,json,uuid
from pathlib import Path
from jsonschema import Draft202012Validator
from protocol.wire import Receiver

def utc():
    return datetime.now(timezone.utc).isoformat().replace('+00:00','Z')

class SerialState:
    def __init__(self):
        self.rx=Receiver()
        self.validator=Draft202012Validator(json.loads((Path(__file__).parents[1]/'protocol/schemas/uart.v1.json').read_text()))
        self.session=str(uuid.uuid4())
        self.frame=self.last=None
        self.degraded=False

    def update(self,chunk,now):
        for f in self.rx.feed(chunk):
            if not self.validator.is_valid(f):continue
            if self.frame:
                delta=(f['seq']-self.frame['seq'])%2**32
                elapsed=(f['uptime_ms']-self.frame['uptime_ms'])%2**32
                if f==self.frame:continue
                if f['type']=='boot' or elapsed>=2**31 and f['seq']<self.frame['seq']:
                    self.session=str(uuid.uuid4())
                elif not 0<delta<2**31:continue
                elif delta>1:self.degraded=True
                elif f['type']=='status':self.degraded=False
            self.degraded |= f['overflow']
            self.frame,self.last=f,now
            yield f

    def states(self,now):
        if self.last is None or now-self.last>=5:return ['UNKNOWN']*2
        return [self.frame[k]['state'] for k in ('s1','s2')]

class Simulator:
    def __init__(self,path=':memory:'):
        self.db=sqlite3.connect(path)
        self.db.executescript("""
        pragma journal_mode=WAL;
        create table if not exists history(ts text, detail text);
        create table if not exists commands(id text primary key,result text);
        create table if not exists alarms(sensor integer primary key,ack integer);
        """)
        self.sensors=['UNKNOWN']*2
        self.output='OFF'
        self.watts=self.last=self.observed=None
        self.quality='UNKNOWN'
    def log(self,msg):
        self.db.execute('insert into history values(?,?)',(utc(),msg))
    def sensor(self,i,value):
        with self.db:
            self.sensors[i]=value
            self.log(f'S{i+1} {value}')
            if value=='WET':self.db.execute('insert or ignore into alarms values(?,0)',(i,))
            if value=='DRY':self.db.execute('delete from alarms where sensor=?',(i,))
    def ack(self):
        with self.db:
            self.db.execute('update alarms set ack=1')
            self.log('알람 확인')
    def meter(self,w,q='VALID'):
        if q=='VALID':
            self.last=w
            self.observed=utc()
        self.watts=w if q=='VALID' else None
        self.quality=q
    def command(self,key,target,fault='',expired=False):
        with self.db:
            old=self.db.execute('select result from commands where id=?',(key,)).fetchone()
            if old:return old[0]
            if expired:result='EXPIRED'
            elif target not in ('ON','OFF') or target=='ON' and (self.sensors!=['DRY']*2 or self.db.execute('select 1 from alarms').fetchone()):result='REJECTED'
            elif fault=='timeout':result='UNKNOWN'
            elif fault=='mismatch':result='FAILED'
            else:
                self.output=target
                result='SUCCEEDED' if self.output==target else 'FAILED'
            self.db.execute('insert into commands values(?,?)',(key,result))
            self.log(f'{target} / {result}')
            return result
