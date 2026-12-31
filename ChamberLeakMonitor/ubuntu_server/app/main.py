import asyncio,json,os,secrets,struct,time
from contextlib import asynccontextmanager,suppress
from pathlib import Path
from typing import Literal
from fastapi import FastAPI,Header,HTTPException,WebSocket,WebSocketDisconnect,Depends
from pydantic import BaseModel,Field
from .setup import digest
from .mobile import Sessions, mount
from .relay import Relay,DEVICE,uid,utc

API='/api/v1'
DEV=API+'/devices/'+DEVICE

class Command(BaseModel):
    desired:Literal['ON','OFF']
    reason:str=Field(min_length=1,max_length=256)
    confirmed:Literal[True]

class Token(BaseModel):
    token:str=Field(min_length=20,max_length=4096)

def create(test=None, mobile_dir=None):
    @asynccontextmanager
    async def lifespan(app):
        if test:
            r,keys,broker=test
        else:
            keys=json.loads(Path(os.environ['RELAY_KEYS']).read_text())
            r=Relay(os.environ['RELAY_DB'],os.getenv('CONTROL')=='yes',os.getenv('REMOTE_ON')=='yes')
        app.state.relay=r
        app.state.keys=keys
        await r.start()
        directory=mobile_dir if test else os.getenv('MOBILE_DIR')
        app.state.mobile=None
        if directory:
            app.state.mobile=Sessions(Path(directory),r.store)
            app.state.mobile.rows=await r.store.all('mobile')
        if test:r.broker=broker
        elif os.getenv('MQTT_HOST'):
            from .broker import Broker
            r.broker=Broker(r)
        tasks=[asyncio.create_task(r.tick())]
        if not test and os.getenv('GOOGLE_APPLICATION_CREDENTIALS'):
            from .push import worker
            tasks.append(asyncio.create_task(worker(r)))
        app.state.tasks=tasks
        try:yield
        finally:
            for t in tasks:t.cancel()
            await asyncio.gather(*tasks,return_exceptions=True)
            if r.broker and not test:await asyncio.to_thread(r.broker.stop)
            await r.store.close()

    app=FastAPI(title='Chamber Relay',version='0.0.1',lifespan=lifespan,docs_url=None,redoc_url=None)
    mount(app)
    def who(auth):
        if not auth.startswith('Bearer '):return None
        return app.state.keys.get(digest(auth[7:]))
    async def account(authorization:str=Header('')):
        user=who(authorization)
        if not user or user=='station':raise HTTPException(401)
        return user

    @app.get('/healthz')
    async def health():return {'ok':True}

    @app.get('/readyz')
    async def ready():
        r=app.state.relay
        if not r.broker or not r.broker.connected or any(t.done() for t in app.state.tasks):
            raise HTTPException(503)
        await r.store.run(lambda:r.store.execute('SELECT 1').fetchone())
        return {'ok':True,'online':r.online()}

    @app.get(API+'/devices')
    async def devices(user=Depends(account)):
        return dict(v=1,devices=[DEVICE],role=user)

    @app.get(DEV+'/state')
    async def state(user=Depends(account)):return app.state.relay.snapshot()

    @app.get(DEV+'/events')
    @app.get(DEV+'/incidents')
    async def incidents(user=Depends(account)):
        return dict(v=1,items=sorted(app.state.relay.events.values(),key=lambda x:x['ts'],reverse=True)[:100])

    @app.post(API+'/incidents/{key}/ack')
    async def ack(key:str,user=Depends(account)):
        if user!='operator':raise HTTPException(403)
        r=app.state.relay
        async with r.lock:
            if key not in r.events:raise HTTPException(404)
            row=dict(r.events[key],ack=True,ack_by=user,ack_at=utc())
            await r.store.save(('event',key,row))
            r.events[key]=row
            r.broadcast(dict(type='incident',data=row))
            return row

    @app.post(API+'/push/tokens')
    async def register(body:Token,user=Depends(account)):
        r=app.state.relay
        await r.store.save(('push',user,body.token))
        r.tokens[user]=body.token
        return dict(v=1,id=user)

    @app.delete(API+'/push/tokens/{key}')
    async def revoke(key:str,user=Depends(account)):
        if key!=user:raise HTTPException(403)
        r=app.state.relay
        await r.store.save(('push',user,None))
        r.tokens.pop(user,None)
        return dict(v=1)

    @app.post(DEV+'/power/commands',status_code=202)
    async def command(body:Command,idempotency_key:str=Header(min_length=1,max_length=128),user=Depends(account)):
        if not body.reason.strip():raise HTTPException(422)
        return await app.state.relay.command(user,idempotency_key,body)

    @app.get(DEV+'/power/commands/{key}')
    async def result(key:str,user=Depends(account)):
        c=app.state.relay.commands.get(key)
        if not c:raise HTTPException(404)
        return c

    @app.websocket(API+'/ws/state')
    async def states(ws:WebSocket):
        user=who(ws.headers.get('authorization',''))
        r=app.state.relay
        if not user or user=='station' or len(r.listeners)>=20:return await ws.close(code=1008)
        await ws.accept()
        q=asyncio.Queue(64)
        r.listeners.add(q)
        q.put_nowait(r.snapshot())
        async def send():
            while True:
                msg=await q.get()
                if msg is None:return
                await asyncio.wait_for(ws.send_json(msg),3)
        async def receive():
            while True:await ws.receive_text()
        try:await duplex(ws,send(),receive())
        finally:r.listeners.discard(q)

    @app.post(DEV+'/video/sessions')
    async def open_video(user=Depends(account)):
        r=app.state.relay
        if not r.online():raise HTTPException(503)
        for k,x in list(r.sessions.items()):
            if x['user']==user:r.remove(k)
        if len(r.sessions)>=5:raise HTTPException(429)
        key=uid()
        token=secrets.token_urlsafe(32)
        if not r.stream:
            r.stream=uid()
            if not r.video_request('open'):
                r.stream=None
                raise HTTPException(503)
        r.sessions[key]=dict(user=user,token=digest(token),expires=time.monotonic()+120,queue=None)
        return dict(v=1,session_id=key,token=token,expires_at=utc(120),viewer_ws_url=API+'/ws/video/view/'+key)

    @app.delete(DEV+'/video/sessions/{key}')
    async def close(key:str,user=Depends(account)):
        r=app.state.relay
        if r.sessions.get(key,{}).get('user')!=user:raise HTTPException(404)
        r.remove(key)
        return dict(v=1)

    @app.websocket(API+'/ws/video/view/{key}')
    async def view(ws:WebSocket,key:str):
        r=app.state.relay
        s=r.sessions.get(key)
        auth=ws.headers.get('authorization','')
        if (not s or s['queue'] is not None or not auth.startswith('Bearer ')
            or digest(auth[7:])!=s['token'] or s['expires']<=time.monotonic()):
            return await ws.close(code=1008)
        q=s['queue']=asyncio.Queue(1)
        async def frames():
            while key in r.sessions:
                try:frame=await asyncio.wait_for(q.get(),1)
                except asyncio.TimeoutError:continue
                if key in r.sessions:await asyncio.wait_for(ws.send_bytes(frame),2)
        async def leases():
            while key in r.sessions:
                if await ws.receive_text()!='lease':return
                if key not in r.sessions or s['expires']<=time.monotonic():return
                s['expires']=time.monotonic()+120
                r.video_request('renew')
        try:
            await ws.accept()
            await duplex(ws,frames(),leases())
        finally:r.remove(key)

    @app.websocket(API+'/ws/video/publish/{key}')
    async def publish(ws:WebSocket,key:str):
        r=app.state.relay
        if who(ws.headers.get('authorization',''))!='station' or key!=r.stream or r.publisher==key:
            return await ws.close(code=1008)
        r.publisher=key
        seq=-1
        last=0
        try:
            await ws.accept()
            while key==r.stream:
                b=await asyncio.wait_for(ws.receive_bytes(),10)
                if key!=r.stream:break
                if not 20<=len(b)<=1048576 or b[16:18]!=b'\xff\xd8' or b[-2:]!=b'\xff\xd9':break
                n,ms=struct.unpack('!QQ',b[:16])
                now=time.monotonic()
                if n<=seq or not -3000<=time.time()*1000-ms<=3000 or now-last<.16:continue
                seq,last=n,now
                r.fanout(b)
        except (WebSocketDisconnect,asyncio.TimeoutError,KeyError):pass
        finally:
            if r.publisher==key:r.publisher=None
            with suppress(RuntimeError,OSError,WebSocketDisconnect):await ws.close()
    return app

async def duplex(ws,*coros):
    tasks=[asyncio.create_task(c) for c in coros]
    try:await asyncio.wait(tasks,return_when=asyncio.FIRST_COMPLETED)
    finally:
        for task in tasks:task.cancel()
        await asyncio.gather(*tasks,return_exceptions=True)
        with suppress(RuntimeError,OSError,WebSocketDisconnect):await ws.close()

app=create()
