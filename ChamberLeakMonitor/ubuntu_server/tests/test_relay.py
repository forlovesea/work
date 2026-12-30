import asyncio,copy,json,socket,struct,time
from contextlib import AsyncExitStack
from pathlib import Path
import httpx,uvicorn,websockets
from app.main import create,DEV,API
from app.relay import Relay,utc,uid
from app.setup import provision,digest

def sample(name):
    return json.loads((Path(__file__).resolve().parents[2]/'protocol'/'fixtures'/(name+'.json')).read_text(encoding='utf8'))[0]

class Bus:
    connected=True
    def __init__(self):self.messages=[]
    def send(self,t,d):
        self.messages.append((t,d))
        return True

def auth(t):return {'Authorization':'Bearer '+t}

async def receive(sock,kind):
    while True:
        msg=json.loads(await asyncio.wait_for(sock.recv(),3))
        if msg['type']==kind:return msg

async def run(path):
    tokens=provision(path/'accounts')
    bus=Bus()
    relay=Relay(str(path/'db'),True,True)
    app=create((relay,{digest(t):n for n,t in tokens.items()},bus))
    sock=socket.socket()
    sock.bind(('127.0.0.1',0))
    base='127.0.0.1:'+str(sock.getsockname()[1])
    server=uvicorn.Server(uvicorn.Config(app,log_level='error',ws_per_message_deflate=False,ws_max_size=1048576))
    task=asyncio.create_task(server.serve(sockets=[sock]))
    try:
        for _ in range(100):
            if server.started:break
            await asyncio.sleep(.03)
        assert server.started
        s=sample('status')
        s.update(ts=utc(),mode='hardware')
        s['power']['meter_observed_at']=utc()
        s['capabilities'].update(real_power_enabled=True,allow_remote_on=True)
        assert await relay.ingest('status',s)
        assert not await relay.ingest('status',s)
        async with AsyncExitStack() as stack:
            async def ws(route,t):
                return await stack.enter_async_context(websockets.connect('ws://'+base+route,
                    additional_headers=auth(t),proxy=None,compression=None))
            client=await stack.enter_async_context(httpx.AsyncClient(base_url='http://'+base,trust_env=False))
            assert (await client.get(DEV+'/state')).status_code==401
            states=[]
            videos=[]
            for user,t in tokens.items():
                if user=='station':continue
                st=await ws(API+'/ws/state',t)
                states.append(st)
                assert (await receive(st,'state'))['data']['power']['watts']==45.2
                result=await client.post(DEV+'/video/sessions',headers=auth(t))
                result.raise_for_status()
                lease=result.json()
                videos.append(await ws(lease['viewer_ws_url'],lease['token']))
            assert len(states)==len(videos)==5 and len(bus.messages)==1
            pub=await ws(API+'/ws/video/publish/'+relay.stream,tokens['station'])
            image=(Path(__file__).parent/'fixture.jpg').read_bytes()
            event=dict(sample('event'),ts=utc())
            for n in range(5):
                await asyncio.sleep(.21)
                frame=struct.pack('!QQ',n,int(time.time()*1000))+image
                await pub.send(frame)
                if n==2:
                    start=time.perf_counter()
                    assert await relay.ingest('event',event)
                    received=await asyncio.gather(*(receive(x,'incident') for x in states))
                    assert all(m['data']['event_id']==event['event_id'] for m in received)
                    print('5 incident receipts ms',round(1000*(time.perf_counter()-start),2))
                    assert await relay.ingest('event',event) and len(relay.events)==1
                frames=await asyncio.wait_for(asyncio.gather(*(v.recv() for v in videos)),3)
                assert all(f==frame for f in frames)
            print('video 5 x 5 frames, bytes per JPEG',len(image))
            s=copy.deepcopy(s)
            s.update(ts=utc(),state_seq=1)
            s['power'].update(watts=0.0,meter_observed_at=utc())
            assert await relay.ingest('status',s)
            for x in states:assert (await receive(x,'state'))['data']['power']['watts']==0
            async def control(user,key,target):
                return await client.post(DEV+'/power/commands',
                    headers={**auth(tokens[user]),'Idempotency-Key':key},
                    json=dict(desired=target,reason='fixture',confirmed=True))
            assert (await control('viewer2','a','OFF')).status_code==403
            assert (await control('operator','b','ON')).status_code==409
            res=await asyncio.gather(*(control('operator','c','OFF') for _ in range(5)))
            assert all(x.status_code==202 for x in res)
            assert sum(t=='power/cmd' for t,_ in bus.messages)==1
            assert (await control('operator','d','OFF')).status_code==409
            ack=dict(sample('power_ack'),ts=utc(),command_id=res[0].json()['command_id'])
            assert await relay.ingest('power/ack',ack)
            for x in states:assert (await receive(x,'command_result'))['data']['state']=='SUCCEEDED'
            assert (await client.post(API+'/incidents/'+event['event_id']+'/ack',
                headers=auth(tokens['operator']))).status_code==200
            assert relay.state['sensors']['S2']['state']=='WET'
            relay.live-=21
            assert relay.snapshot()['data']['power']['watts'] is None
    finally:
        server.should_exit=True
        await task

def test_five_users(tmp_path):
    asyncio.run(run(tmp_path))

def test_slow_viewer():
    relay=Relay(':memory:')
    slow=asyncio.Queue(1)
    fast=asyncio.Queue(1)
    relay.sessions={'slow':{'queue':slow},'fast':{'queue':fast}}
    for i in range(1000):
        relay.fanout(i)
        assert fast.get_nowait()==i
    assert slow.qsize()==1 and slow.get_nowait()==999
    relay.store.pool.shutdown()

def test_stale_and_timeout(tmp_path):
    async def check():
        r=Relay(str(tmp_path/'stale.db'),True)
        await r.start()
        r.broker=Bus()
        s=sample('status')
        s.update(ts=utc(),mode='hardware')
        s['power']['meter_observed_at']=utc(-11)
        s['capabilities']['real_power_enabled']=True
        assert await r.ingest('status',s)
        p=r.snapshot()['data']['power']
        assert p['watts'] is None and p['meter_quality']=='STALE' and p['output']=='ON'
        from app.main import Command
        c=await r.command('operator','test',Command(desired='OFF',reason='test',confirmed=True))
        c['expires_at']=utc(-1)
        ack=dict(sample('power_ack'),ts=utc(),command_id=c['command_id'])
        assert await r.ingest('power/ack',ack)
        assert r.commands[c['command_id']]['state']=='UNKNOWN'
        await r.store.close()
    asyncio.run(check())

def test_restart(tmp_path):
    async def check():
        db=str(tmp_path/'persistent.db')
        r=Relay(db)
        await r.start()
        await r.store.save(('command','test',dict(state='PENDING')))
        await r.store.close()
        r=Relay(db)
        await r.start()
        assert r.commands['test']['state']=='UNKNOWN' and r.pending is None
        await r.store.close()
    asyncio.run(check())
