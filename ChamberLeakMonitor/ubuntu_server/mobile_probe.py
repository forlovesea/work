"""Test the mobile API with temporary users and no production store or broker."""
import asyncio
import http.client
import ipaddress
import json
import os
from pathlib import Path
import socket
import ssl
import sys
import tempfile
from contextlib import AsyncExitStack

import uvicorn
import websockets

from app.lab import laboratory
from app.mobile import PREFIX, USERS, issue
from app.relay import uid, utc


def check(ok, message):
    if not ok:
        raise RuntimeError(message)


def fixture(name):
    path = Path(__file__).resolve().parents[1]/'protocol'/'fixtures'/(name+'.json')
    return json.loads(path.read_text(encoding='utf8'))[0]


async def exercise(folder, address, context, direct=None):
    phones = folder/'phones'
    station_key = uid()
    app = laboratory(phones,station_key)
    port = 11443
    options = {}
    if direct:
        port, options = direct
    server = uvicorn.Server(uvicorn.Config(
        app, host='127.0.0.1', port=port if direct else 8765,
        log_level='error', access_log=False, **options))
    task = asyncio.create_task(server.serve())
    try:
        for _ in range(120):
            if server.started:
                break
            await asyncio.sleep(.05)
        check(server.started, 'Temporary Relay did not start')

        def request(path, token, expected, method, payload=None, key=None):
            conn = http.client.HTTPSConnection(address, port, timeout=5, context=context)
            try:
                raw = socket.create_connection(('127.0.0.1',port),timeout=5)
                conn.sock = context.wrap_socket(raw,server_hostname=address)
                headers = {'Authorization':'Bearer '+token} if token else {}
                if key:
                    headers.update({'Idempotency-Key':key,'Content-Type':'application/json'})
                conn.request(method,path,body=payload,headers=headers)
                response = conn.getresponse()
                check(response.status == expected, f'{method} {path}: HTTP {response.status}, expected {expected}')
                body = response.read()
                return json.loads(body) if expected in (200,202) else None
            finally:
                conn.close()

        async def api(path, token=None, expected=200, method='GET'):
            return await asyncio.to_thread(request, path, token, expected, method)

        await api(PREFIX+'/state',expected=401)
        if not direct:
            for path in ('/readyz','/api/v1/devices','/openapi.json','/api/v1/devices/CHAMBER_01/power/commands'):
                await api(path,expected=404)
            print('Nginx blocked non-mobile routes PASS')
        async with AsyncExitStack() as stack:
            clients = []
            sessions = []
            for user in USERS:
                code = issue(phones,user)
                session = await api(PREFIX+'/enroll',code,200,'POST')
                check(session['user']==user,'Wrong account')
                if not clients:
                    await api(PREFIX+'/enroll',code,401,'POST')
                token = session['access_token']
                state = await api(PREFIX+'/state',token)
                ws = await stack.enter_async_context(websockets.connect(
                    f'wss://{address}:{port}{PREFIX}/ws/state',host='127.0.0.1',port=port,
                    server_hostname=address,ssl=context,proxy=None,close_timeout=2,open_timeout=5,
                    additional_headers={'Authorization':'Bearer '+token}))
                check(json.loads(await asyncio.wait_for(ws.recv(),5))==state,'Snapshot mismatch')
                clients.append(ws)
                sessions.append(session)
            print('Enrollment, HTTPS and WSS 5/5 PASS')
            status = fixture('status')
            status.update(ts=utc(),session_id=uid(),state_seq=1,mode='simulator')
            status['power']['meter_observed_at']=utc()
            event = dict(fixture('event'),event_id=uid(),ts=utc(),session_id=status['session_id'])
            async def connect(path,token):
                return await stack.enter_async_context(websockets.connect(
                    f'wss://{address}:{port}{path}',host='127.0.0.1',port=port,
                    server_hostname=address,ssl=context,proxy=None,close_timeout=2,open_timeout=5,
                    additional_headers={'Authorization':'Bearer '+token}))
            videos=[await connect(PREFIX+'/ws/video',s['access_token']) for s in sessions]
            source=await connect('/station/v1/ws/state',station_key)
            jpeg=(Path(__file__).parent/'tests'/'fixture.jpg').read_bytes()
            clock=asyncio.get_running_loop().time
            timing={'state':[], 'incident':[], 'jpeg':[]}
            previous={}
            repeats=0

            async def receive_state(ws, expected, start, first):
                nonlocal repeats
                pending={'state','incident'} if first else {'state'}
                while pending:
                    msg=json.loads(await ws.recv())
                    kind=msg['type']
                    if kind=='heartbeat':
                        continue
                    if kind=='state':
                        prior=previous.get(ws)
                        data=msg.get('data')
                        revision=msg['revision']
                        check(msg.get('online') is True and isinstance(data,dict),'Station offline')
                        if prior:
                            check(revision>prior['revision'],'Non-increasing state revision')
                            # Relay.tick can republish the same payload on transition to online.
                            if data==prior['data']:
                                previous[ws]=msg
                                repeats+=1
                                continue
                    check(kind in pending,'Unexpected or duplicate message')
                    if kind=='state':
                        check(data==expected,
                              f"Status mismatch: expected seq={expected['state_seq']}, "
                              f"received seq={data.get('state_seq')}, revision={revision}, "
                              f"fields={sorted(k for k in expected.keys() | data.keys() if expected.get(k)!=data.get(k))}")
                        previous[ws]=msg
                    else:
                        check(msg['data']['event_id']==event['event_id'],'Wrong event')
                    timing[kind].append((clock()-start)*1000)
                    pending.remove(kind)

            async def receive_video(ws,start):
                check(await ws.recv()==jpeg,'JPEG mismatch')
                timing['jpeg'].append((clock()-start)*1000)

            for seq in range(1,6):
                status.update(state_seq=seq,ts=utc())
                status['power']['meter_observed_at']=utc()
                start=clock()
                await source.send(json.dumps(dict(status=status,events=[event])))
                async def publish():
                    ack=json.loads(await asyncio.wait_for(source.recv(),4))
                    check(ack==dict(seq=seq,stored=[event['event_id']],video=True),'Station ACK mismatch')
                    frame_start=clock()
                    await source.send(jpeg)
                    await asyncio.gather(*(receive_video(v,frame_start) for v in videos))
                await asyncio.wait_for(asyncio.gather(publish(),*(
                    receive_state(ws,status,start,seq==1) for ws in clients)),6)
            print(f'Repeated online snapshots excluded: {repeats}')
            for kind,values in timing.items():
                print(f'Loopback {kind}: n={len(values)} max={max(values):.2f} ms')
            print('Single TLS port: station + 5 state + 5 video, 25 JPEG deliveries PASS')
            for s in sessions:
                events=await api(PREFIX+'/events',s['access_token'])
                check(len(events['items'])==1 and events['items'][0]['event_id']==event['event_id'],'History mismatch')
            print('Live state, incident and history 5/5 PASS')
            async def cycle(seq,report=None):
                status.update(state_seq=seq,ts=utc())
                status['power']['meter_observed_at']=utc()
                await source.send(json.dumps(dict(status=status,events=[],bench=True,result=report)))
                ack=json.loads(await asyncio.wait_for(source.recv(),4))
                if ack['video']:
                    await source.send(jpeg)
                return ack.get('command')
            check(await cycle(6) is None,'Unexpected command')
            route=PREFIX+'/bench'
            key=uid()
            payload=json.dumps(dict(desired='OFF',session_id=status['session_id'],
                                    confirmed=True,reason='isolated mock test'))
            async def submit(index,expected):
                return await asyncio.to_thread(request,route,sessions[index]['access_token'],
                                               expected,'POST',payload,key)
            for i in range(1,5):
                await submit(i,403)
            order=await submit(0,202)
            check((await submit(0,202))==order,'Repeated request mismatch')
            cmd=await cycle(7)
            check(cmd and cmd['command_id']==order['command_id'],'Command delivery failed')
            check(await cycle(8) is None,'Repeated command')
            check(await cycle(9,dict(command_id=cmd['command_id'],state='REJECTED')) is None,'Unexpected resend')
            summary=await api(route,sessions[0]['access_token'])
            check(summary['last']['state']=='REJECTED' and summary['samples'],'Test result missing')
            print('Bench TLS: 4 viewers denied, operator delivered once, local rejection and history PASS')
            await asyncio.sleep(1)
            old=sessions[0]
            fresh=await api(PREFIX+'/refresh',old['refresh_token'],200,'POST')
            await api(PREFIX+'/refresh',old['refresh_token'],401,'POST')
            await api(PREFIX+'/state',old['access_token'],401)
            await api(PREFIX+'/logout',fresh['access_token'],200,'POST')
            await api(PREFIX+'/state',fresh['access_token'],401)
            issue(phones,USERS[1],revoke=True)
            await api(PREFIX+'/state',sessions[1]['access_token'],401)
            await asyncio.wait_for(clients[1].wait_closed(),6)
            await asyncio.wait_for(videos[1].wait_closed(),6)
            check(videos[1].close_code==1008,'Revoked video still open')
            check(clients[1].close_code==1008,'Revoked WS not closed by policy')
            await api(PREFIX+'/state',sessions[2]['access_token'])
            print('Rotation, logout, lost phone isolation PASS')
    finally:
        server.should_exit=True
        await task


if __name__=='__main__':
    check(sys.platform=='linux' and os.geteuid()!=0 and len(sys.argv)==3 and
          os.readlink('/proc/self/ns/net')==sys.argv[2] and
          [n for _,n in socket.if_nameindex()]==['lo'],'Run bash deploy/step10-mobile-tls.sh')
    with tempfile.TemporaryDirectory() as tmp:
        asyncio.run(exercise(Path(tmp),str(ipaddress.IPv4Address(sys.argv[1])),ssl.create_default_context()))
    print('STEP 10 MOBILE TLS PASS')
