"""Isolated field gateway with authenticated Windows publisher. Never mounted by app.main:app."""
import asyncio
import json
from fastapi import WebSocket, WebSocketDisconnect, HTTPException
from .main import create
from .bench import Bench
from .setup import digest
from .relay import Relay


def laboratory(phones, station_key, database=':memory:'):
    relay = Relay(database)
    app = create((relay, {}, None), mobile_dir=phones)
    bench = Bench(app,relay)
    app.state.bench=bench
    from .visual import Visual
    visual=Visual()
    viewers = set()
    publisher = None

    @app.websocket('/station/v1/ws/state')
    async def station(ws: WebSocket):
        nonlocal publisher
        auth = ws.headers.get('authorization', '')
        lane=ws.headers.get('x-chamber-media')
        if lane in visual.lanes and digest(auth)==digest('Bearer '+station_key):
            return await visual.lanes[lane].serve(ws)
        if publisher or digest(auth) != digest('Bearer '+station_key):
            return await ws.close(code=1008)
        publisher = ws
        try:
            await ws.accept()
            while True:
                raw = await asyncio.wait_for(ws.receive_text(), 8)
                if len(raw)>32768:
                    return await ws.close(code=1009)
                msg = json.loads(raw)
                data = msg['status']
                if (data['mode']!='simulator' or data['capabilities']['real_power_enabled']
                        or len(msg['events'])>20 or not await relay.ingest('status', data)):
                    return await ws.close(code=1008)
                stored = []
                for event in msg['events']:
                    if event['session_id']!=data['session_id'] or not await relay.ingest('event', event):
                        return await ws.close(code=1008)
                    stored.append(event['event_id'])
                video = bool(viewers) and data['camera']['state']=='ONLINE'
                response=dict(seq=data['state_seq'],stored=stored,video=video)
                if msg.get('media_v')==1:response['media_v']=1
                if hasattr(app.state,'invite'):
                    response['personal_v']=1
                    response['invite_generation']=app.state.invite_generation
                    if 'invite' in msg:
                        try:
                            response['code']=app.state.invite(msg['invite'])
                        except (OSError,ValueError):
                            response['code']=None
                cmd=bench.update(msg)
                if cmd:response['command']=cmd
                await ws.send_json(response)
                if video:
                    frame = await asyncio.wait_for(ws.receive_bytes(), 4)
                    if len(frame)>262144 or not frame.startswith(b'\xff\xd8') or not frame.endswith(b'\xff\xd9'):
                        return await ws.close(code=1008)
                    for q in viewers:
                        if q.full():
                            q.get_nowait()
                        q.put_nowait(frame)
        except WebSocketDisconnect:
            pass
        except (asyncio.TimeoutError, ValueError, KeyError, TypeError, AttributeError, OverflowError):
            await ws.close(code=1008)
        finally:
            bench.disconnect()
            publisher = None
            relay.disconnected()

    @app.websocket('/mobile/v1/ws/video')
    async def watch(ws: WebSocket):
        auth = ws.headers.get('authorization','')
        q = asyncio.Queue(1)
        reader = None
        try:
            app.state.mobile.identify(auth)
            if ws.headers.get('x-chamber-media')=='pull':
                return await visual.watch(ws,app.state.mobile.identify,auth)
            if len(viewers)>=10:
                return await ws.close(code=1013)
            viewers.add(q)
            await ws.accept()
            reader = asyncio.create_task(ws.receive())
            while not reader.done():
                app.state.mobile.identify(auth)
                try:
                    frame = await asyncio.wait_for(q.get(),1)
                except asyncio.TimeoutError:
                    continue
                app.state.mobile.identify(auth)
                await asyncio.wait_for(ws.send_bytes(frame),2)
        except HTTPException:
            await ws.close(code=1008)
        except (WebSocketDisconnect, OSError, asyncio.TimeoutError):
            pass
        finally:
            viewers.discard(q)
            if reader:
                reader.cancel()
                await asyncio.gather(reader,return_exceptions=True)
    return app
