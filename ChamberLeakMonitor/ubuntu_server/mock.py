"""Loopback simulation only. No hardware adapter or network credentials."""
import asyncio,json,uuid,time
from contextlib import asynccontextmanager
from datetime import datetime,timezone
from pathlib import Path
from typing import Literal
from fastapi import FastAPI,Header,HTTPException,WebSocket
from pydantic import BaseModel,Field
from windows_client.core import Simulator,utc

base='/api/v1'
device=base+'/devices/CHAMBER_01'
sample=json.loads((Path(__file__).parents[1]/'protocol/fixtures/status.json').read_text())[0]
class Control(BaseModel):
    desired:Literal['ON','OFF']
    reason:str=Field(min_length=1,max_length=200)
    confirmed:Literal[True]

def create():
    sim=None
    @asynccontextmanager
    async def lifespan(app):
        nonlocal sim
        sim=Simulator()
        try:
            yield
        finally:
            sim.db.close()
    api=FastAPI(title='Chamber local simulator',lifespan=lifespan)
    pending={}
    cache={}
    revision=0
    def snapshot():
        age=(datetime.now(timezone.utc)-datetime.fromisoformat(sim.observed.replace('Z','+00:00'))).total_seconds() if sim.observed else 0
        if age>=10 and sim.quality=='VALID':sim.meter(None,'STALE')
        power=dict(output=sim.output,quality='VALID',watts=sim.watts,meter_quality=sim.quality,meter_observed_at=sim.observed,last_watts=sim.last)
        sensors={f'S{i+1}':dict(state=v,raw=int(v!='WET')) for i,v in enumerate(sim.sensors)}
        return dict(v=1,revision=revision,data=dict(sample,state_seq=revision,ts=utc(),power=power,sensors=sensors,mode='simulator',camera=dict(state='OFFLINE',fps=0)))
    @api.get('/healthz')
    @api.get('/readyz')
    async def ready():
        return dict(v=1,mode='simulator',database=sim.db.execute('select 1').fetchone()[0])
    @api.get(base+'/devices')
    async def devices():return dict(v=1,devices=['CHAMBER_01'])
    @api.get(device+'/state')
    async def state():return snapshot()
    @api.post('/simulate')
    async def inject(s1:Literal['UNKNOWN','DRY','WET'],s2:Literal['UNKNOWN','DRY','WET'],meter:Literal['45.2','0.0','UNKNOWN','UNAVAILABLE','UNSUPPORTED','STALE']):
        nonlocal revision
        for i,v in enumerate((s1,s2)):
            if v!=sim.sensors[i]:sim.sensor(i,v)
        if meter in ('45.2','0.0'):sim.meter(float(meter))
        else:sim.meter(None,meter)
        revision+=1
        return snapshot()
    @api.get(device+'/incidents')
    async def incidents():
        return dict(v=1,items=[dict(sensor=i+1,ack=bool(a)) for i,a in sim.db.execute('select * from alarms')])
    @api.post(base+'/incidents/{sensor}/ack')
    async def acknowledge(sensor:int):
        with sim.db:
            if not sim.db.execute('update alarms set ack=1 where sensor=?',(sensor-1,)).rowcount:raise HTTPException(404)
        return dict(v=1,ack=True)
    @api.get(device+'/events')
    async def events():
        return dict(v=1,items=list(sim.db.execute('select * from history order by rowid desc limit 100')))
    @api.post(device+'/power/commands',status_code=202)
    async def submit(body:Control,idempotency_key:str=Header(min_length=1),x_mock_role:str=Header('viewer')):
        if x_mock_role not in ('operator','admin'):raise HTTPException(403)
        if not body.reason.strip():raise HTTPException(422)
        if idempotency_key in cache:
            prior,response=cache[idempotency_key]
            if prior!=body:raise HTTPException(409)
            return response
        if body.desired=='ON' and sim.sensors!=['DRY']*2:raise HTTPException(409)
        key=str(uuid.uuid4())
        response=dict(v=1,command_id=key,state='PENDING')
        cache[idempotency_key]=(body,response)
        pending[key]=(body.desired,time.monotonic()+10)
        return response
    @api.post('/simulate/readback/{key}')
    async def finish(key:str,fault:Literal['normal','mismatch','timeout']='normal'):
        nonlocal revision
        if key not in pending:raise HTTPException(404)
        target,deadline=pending.pop(key)
        result=sim.command(key,target,fault,time.monotonic()>=deadline)
        revision+=1
        return dict(v=1,state=result,command_id=key)
    @api.get(device+'/power/commands/{key}')
    async def query(key:str):
        row=sim.db.execute('select result from commands where id=?',(key,)).fetchone()
        if not row and key not in pending:raise HTTPException(404)
        return dict(v=1,state=row[0] if row else 'EXPIRED' if time.monotonic()>=pending[key][1] else 'PENDING',command_id=key)
    @api.websocket('/ws')
    async def stream(ws:WebSocket):
        await ws.accept()
        try:
            while True:
                await ws.send_json(dict(type='state',**snapshot()))
                await asyncio.sleep(1)
        except (OSError,RuntimeError):return
    return api
app=create()
