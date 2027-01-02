import asyncio
import base64
import aiohttp
import pytest
from windows_client.local_tls import LocalTLS
from windows_client.preferences import account


def test_shared():
    server=LocalTLS('127.0.0.1',0)
    try:
        asyncio.run(exercise(server))
    finally:
        server.close()


async def exercise(server):
    base=f'https://127.0.0.1:{server.port}/mobile/v1/'
    def auth(token):
        return {'Authorization':'Bearer '+token}
    async with aiohttp.ClientSession(connector=aiohttp.TCPConnector(ssl=server.context)) as http:
        qr=server.shared(True)
        assert qr.startswith('CLM9|') and qr.endswith('|shared')
        public=auth(qr.split('|')[2])
        private=auth(server.pairing('operator',account('alice','sample-only')).split('|')[2])
        assert (await http.post(base+'enroll',headers=private)).status==401
        private['X-Chamber-Login']=base64.b64encode(b'alice:sample-only').decode()
        owner=auth((await (await http.post(base+'enroll',headers=private)).json())['access_token'])
        phones=[]
        for i in range(5):
            if i:public=auth(server.shared(True).split('|')[2])
            row=await (await http.post(base+'enroll',headers=public)).json()
            assert row['user']=='guest'
            phones.append(row)
            assert (await http.post(base+'enroll',headers=public)).status==401
        assert len(set(p['access_token'] for p in phones))==5
        first=auth(phones[0]['access_token'])
        assert (await http.post(base+'logout',headers=first)).status==200
        assert (await http.get(base+'state',headers=first)).status==401
        row=await (await http.post(base+'refresh',headers=auth(phones[1]['refresh_token']))).json()
        guest=auth(row['access_token'])
        for path in ('bench','state','events'):
            assert (await http.get(base+path,headers=guest)).status==200
        body=dict(session_id='example',desired='ON',confirmed=True,reason='test',manual=True,author='tester')
        assert (await http.post(base+'bench',headers={**guest,'Idempotency-Key':'0123456789abcdef'},json=body)).status==409
        async with http.ws_connect(base+'ws/state',headers=guest) as ws, http.ws_connect(base+'ws/video',headers=guest) as video:
            await ws.receive_json()
            from windows_client.station import Station
            from windows_client.core import utc
            from windows_client.webcam_lan import encode_frame
            import numpy as np
            import uuid
            st=Station('127.0.0.1',server.token)
            image=np.random.default_rng(1).integers(0,256,(540,960,3),dtype=np.uint8)
            jpeg=encode_frame(image)[1].tobytes()
            assert len(jpeg)<=262144
            async with http.ws_connect(f'https://127.0.0.1:{server.port}/station/v1/ws/state',
                                       headers=auth(server.token)) as station:
                async def push(output,result=None,sensor='DRY'):
                    power=dict(output=output,watts=7.2 if output=='ON' else 0.0,quality='VALID',
                               meter_quality='VALID',meter_observed_at=utc(),last_watts=7.2)
                    st.offer([sensor,'DRY'],power,jpeg)
                    await station.send_json(dict(status=st.latest[0],events=list(st.pending.values()),
                                                 bench=True,result=result))
                    st.pending.clear()
                    reply=await station.receive_json(timeout=5)
                    assert reply['video']
                    await station.send_bytes(jpeg)
                    assert await video.receive_bytes(timeout=5)==jpeg
                    while True:
                        msg=await ws.receive_json(timeout=5)
                        if msg.get('online') and msg['data']['state_seq']==st.seq:break
                    assert msg['data']['power']['watts']==power['watts']
                    return reply.get('command')
                assert not await push('ON')
                output='ON'
                for desired in ('OFF','ON'):
                    info=await (await http.get(base+'bench',headers=guest)).json()
                    assert info['user']=='guest' and info['samples'] and info['can_'+desired.lower()] and not info['can_'+output.lower()]
                    body.update(session_id=st.sid,desired=desired)
                    headers={**guest,'Idempotency-Key':str(uuid.uuid4())}
                    assert (await http.post(base+'bench',headers=headers,json=body)).status==202
                    cmd=await push(output)
                    assert cmd['actor']=='guest' and cmd['desired']==desired and cmd['generation']
                    output=desired
                    assert not await push(output,dict(command_id=cmd['command_id'],state='SUCCEEDED'))
                    assert (await (await http.get(base+'bench',headers=guest)).json())['last']['state']=='SUCCEEDED'
                assert not await push('OFF',sensor='WET')
                assert (await ws.receive_json(timeout=5))['type']=='incident'
                async def submit(**changes):
                    return (await http.post(base+'bench',headers={**guest,'Idempotency-Key':str(uuid.uuid4())},json={**body,**changes})).status
                assert await submit(reason='  ')==422
                assert await submit(author='')==422
                assert await submit(manual=False)==422
                assert await submit()==202
                command=await push('OFF',sensor='WET')
                assert command['desired']=='ON' and 'tester' in command['username']
                from windows_client.field import Incidents
                db=Incidents(server.phones.parent/'log.sqlite')
                key=command['command_id']
                db.reserve(key,'ON',command['username'],command['owner'],'test')
                db.finish(key,'SUCCEEDED')
                db.db.close()
                async def logs():
                    return (await (await http.get(base+'journal',headers=guest)).json())['items']
                entry=(await logs())[0]
                change=dict(id=key,revision=entry['revision'],reason='changed',author='tester')
                assert (await http.post(base+'journal',headers=auth(phones[3]['access_token']),json=change)).status==409
                assert (await http.post(base+'journal',headers=guest,json=change)).status==200
                assert (await http.post(base+'journal',headers=guest,json=change)).status==409
                assert [r['reason'] for r in await logs()]==['changed','test']
            server.shared(False)
            for stream in (ws,video):
                async def closed():
                    async for _ in stream:pass
                await asyncio.wait_for(closed(),6)
        assert (await http.get(base+'bench',headers=guest)).status==401
        assert (await http.get(base+'bench',headers=owner)).status==200
        assert server.shared(True)!=qr
        assert (await http.post(base+'enroll',headers=public)).status==401
        assert (await http.post(base+'refresh',headers=auth(row['refresh_token']))).status==401
        assert (await http.get(base+'state',headers=auth(phones[-1]['access_token']))).status==401
