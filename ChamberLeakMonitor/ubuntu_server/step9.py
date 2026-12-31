"""Isolated MQTT TLS -> temporary Relay -> five WebSocket clients."""
import asyncio
import getpass
import json
import os
import secrets
import socket
import ssl
import sys
import tempfile
import time
from contextlib import AsyncExitStack
from pathlib import Path
import httpx
import paho.mqtt.client as mqtt
import uvicorn
import websockets
from app.broker import PREFIX
from app.main import API, DEV, create
from app.relay import Relay, uid, utc
from app.setup import digest

ROOT = Path(__file__).resolve().parent
CA = '/etc/mosquitto/certs/chamber-ca.crt'


def check(ok, message):
    if not ok:
        raise RuntimeError(message)


def fixture(name):
    return json.loads((ROOT.parent/'protocol'/'fixtures'/(name+'.json')).read_text(encoding='utf8'))[0]


class Peer:
    def __init__(self, user, password, topics, callback):
        self.user = user
        self.topics = topics
        self.loop = asyncio.get_running_loop()
        self.ready = asyncio.Event()
        self.error = 'timeout'
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,
            client_id='step9-'+user, protocol=mqtt.MQTTv311, reconnect_on_failure=False)
        self.client.username_pw_set(user, password)
        self.client.tls_set_context(ssl.create_default_context(cafile=CA))
        self.client.on_connect = self.connected
        self.client.on_subscribe = self.subscribed
        self.client.on_message = lambda c,u,m: self.loop.call_soon_threadsafe(
            callback, m.topic[len(PREFIX):], json.loads(m.payload))

    def finish(self, error):
        self.error = error
        self.loop.call_soon_threadsafe(self.ready.set)

    def connected(self, client, userdata, flags, code, props):
        if code.is_failure:
            self.finish(str(code))
        else:
            client.subscribe([(PREFIX+t,1) for t in self.topics])

    def subscribed(self, client, userdata, mid, codes, props):
        ok = len(codes)==len(self.topics) and all(c.value==1 for c in codes)
        self.finish('' if ok else 'SUBACK failure')

    async def start(self):
        await asyncio.to_thread(self.client.connect, '127.0.0.1', 8883, 15)
        self.client.loop_start()
        await asyncio.wait_for(self.ready.wait(), 8)
        check(not self.error, self.user+' '+self.error)
        print(self.user, 'TLS / CONNECT / SUBACK PASS')

    def send(self, topic, data):
        return self.client.publish(PREFIX+topic,json.dumps(data),qos=1,retain=False).rc==0

    async def close(self):
        self.client.disconnect()
        await asyncio.to_thread(self.client.loop_stop)


class Link:
    connected=True

    def __init__(self, relay):
        self.relay=relay
        self.incoming=asyncio.Queue()
        self.acks=asyncio.Queue()

    def receive(self,topic,data):
        self.incoming.put_nowait((topic,data))

    def ack(self,topic,data):
        self.acks.put_nowait(data)

    async def pump(self):
        while True:
            topic,data=await self.incoming.get()
            check(await self.relay.ingest(topic,data),'Rejected '+topic)

    def send(self,topic,data):
        check(topic=='event/ack','Unexpected outgoing topic')
        return self.receiver.send(topic,data)

    def publish(self,topic,data):
        check(topic in ('status','event'),'Unexpected station topic')
        check(self.station.send(topic,data),'MQTT publish failed')


async def read_until(ws, predicate):
    while True:
        message=json.loads(await ws.recv())
        if predicate(message):
            return message


async def exercise(link, base, tokens, aging):
    async with AsyncExitStack() as stack:
        sockets=[]
        for token in tokens:
            headers={'Authorization':'Bearer '+token}
            ws=await stack.enter_async_context(websockets.connect(
                'ws://'+base+API+'/ws/state',additional_headers=headers,proxy=None))
            sockets.append(ws)
            check(not json.loads(await ws.recv())['online'],'Unexpected prior state')
        api=await stack.enter_async_context(httpx.AsyncClient(base_url='http://'+base,
            headers=headers,trust_env=False))
        session=uid()
        seq=0
        last=None
        observed=None

        async def all_five(predicate,timeout=5):
            return await asyncio.wait_for(asyncio.gather(*(
                read_until(ws,predicate) for ws in sockets)),timeout)

        async def status(a,b,w,quality='VALID'):
            nonlocal seq,last,observed
            seq+=1
            row=fixture('status')
            row.update(ts=utc(),session_id=session,state_seq=seq,mode='simulator')
            row['sensors']={k:dict(state=v,raw=int(v=='DRY')) for k,v in [('S1',a),('S2',b)]}
            if quality=='VALID':
                last,observed=w,row['ts']
            row['power'].update(watts=w,last_watts=last,meter_quality=quality,meter_observed_at=observed)
            link.publish('status',row)
            messages=await all_five(lambda m:m['type']=='state' and m['data']['state_seq']==seq)
            rest=(await api.get(DEV+'/state')).raise_for_status().json()
            for item in messages+[rest]:
                check(item['online'] and item['data']==row,'REST/WS state mismatch')
            print('5/5 + REST',a,b,w,quality)

        async def incident(sensor):
            event=dict(fixture('event'),session_id=session,ts=utc(),sensor_id=sensor,
                       event_id=uid(),source_seq=seq)
            start=time.perf_counter()
            link.publish('event',event)
            await all_five(lambda m:m['type']=='incident' and m['data']['event_id']==event['event_id'])
            elapsed=(time.perf_counter()-start)*1000
            for attempt in range(2):
                if attempt:link.publish('event',event)
                ack=await asyncio.wait_for(link.acks.get(),5)
                check(ack['event_id']==event['event_id'] and ack['stored'],'Missing stored ACK')
            events=(await api.get(DEV+'/events')).raise_for_status().json()['items']
            check(sum(x['event_id']==event['event_id'] for x in events)==1,'Duplicate event')
            print(f'{sensor} incident 5/5 in {elapsed:.2f} ms, stored ACK x2, DB dedup PASS')

        await status('DRY','DRY',45.2)
        await status('WET','DRY',45.2)
        await incident('S1')
        await status('WET','WET',0.0)
        await incident('S2')
        await status('DRY','DRY',None,'UNAVAILABLE')
        await status('DRY','DRY',45.2)
        if aging:
            print('Waiting for meter STALE and device OFFLINE...',flush=True)
            stale=await all_five(lambda m:m['type']=='state' and m['online'] and
                m['data']['power']['meter_quality']=='STALE',14)
            check(all(x['data']['power']['watts'] is None for x in stale),'Stale watts')
            offline=await all_five(lambda m:m['type']=='state' and not m['online'],14)
            check(all(x['data']['power']['output']=='UNKNOWN' for x in offline),'Offline output')
            await status('DRY','DRY',0.0)
            print('STALE / OFFLINE / recovery PASS')


async def run(path,credentials=None,aging=True):
    relay=Relay(str(path/'relay.sqlite'))
    link=Link(relay)
    tokens={secrets.token_urlsafe(32):'viewer'+str(i) for i in range(5)}
    app=create((relay,{digest(k):v for k,v in tokens.items()},link))
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0))
        base='127.0.0.1:'+str(sock.getsockname()[1])
        server=uvicorn.Server(uvicorn.Config(app,log_level='error',access_log=False))
        task=asyncio.create_task(server.serve(sockets=[sock]))
        try:
            for _ in range(150):
                if server.started:break
                await asyncio.sleep(.02)
            check(server.started,'Temporary API startup failed')
            async with AsyncExitStack() as stack:
                if credentials:
                    link.receiver=Peer('relay01',credentials[0],['status','event'],link.receive)
                    link.station=Peer('station01',credentials[1],['event/ack'],link.ack)
                    for peer in (link.receiver,link.station):
                        stack.push_async_callback(peer.close)
                        await peer.start()
                else:
                    class Local:
                        def send(self,topic,data):
                            (link.ack if topic=='event/ack' else link.receive)(topic,data)
                            return True
                    link.receiver=link.station=Local()
                pump=asyncio.create_task(link.pump())
                try:
                    await exercise(link,base,tokens,aging)
                finally:
                    pump.cancel()
                    await asyncio.gather(pump,return_exceptions=True)
                    if not pump.cancelled():pump.result()
        finally:
            server.should_exit=True
            await task


if __name__=='__main__':
    check(sys.platform=='linux' and os.geteuid()!=0,'Use bash deploy/step9.sh')
    check(len(sys.argv)==2 and os.readlink('/proc/self/ns/net')==sys.argv[1] and
          [name for _,name in socket.if_nameindex()]==['lo'],'Isolated namespace required')
    creds=tuple(getpass.getpass(user+' MQTT password: ') for user in ('relay01','station01'))
    check(all(creds),'Missing credential')
    with tempfile.TemporaryDirectory() as tmp:
        asyncio.run(run(Path(tmp),creds))
    print('STEP 9 PASS')
