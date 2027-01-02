import asyncio
import base64
from windows_client.preferences import account
import json
import ssl
import time
from contextlib import AsyncExitStack

import aiohttp
import cv2
import numpy
import pytest
from windows_client.local_tls import LocalTLS,USERS
from windows_client.station import Station
from windows_client.core import utc


def test_private_only():
    with pytest.raises(ValueError):
        LocalTLS('0.0.0.0')


def test_local_tls():
    local=LocalTLS('127.0.0.1',0)
    addr=f'{local.ip}:{local.port}'
    st=Station(addr,local.token,local.context)
    try:
        st.worker.start()
        asyncio.run(run(local,addr,st))
    finally:
        st.stop.set()
        st.worker.join(3)
        local.close()


async def run(local,addr,st):
    base=f'https://{addr}/mobile/v1/'
    async with AsyncExitStack() as stack:
        http=await stack.enter_async_context(aiohttp.ClientSession(connector=aiohttp.TCPConnector(ssl=local.context)))
        assert (await http.get(f'https://{addr}/readyz')).status==404
        with pytest.raises(aiohttp.ClientConnectorCertificateError):
            await http.get(base+'state',ssl=ssl.create_default_context())
        states=[]
        cameras=[]
        for user in USERS:
            password='시험암호:1234'+user
            record=account('id_'+user,password)
            raw=local.pairing(user,record)
            q=cv2.QRCodeEncoder_create().encode(raw)
            assert len(q)>0
            version,ip,code,der,name=raw.split('|')
            assert version=='CLM7' and name=='id_'+user and password not in raw
            assert der==local.der and ip==local.ip
            auth={'Authorization':'Bearer '+code}
            assert (await http.post(base+'enroll',headers=auth)).status==401
            for value in ('wrong:'+password,name+':incorrect'):
                auth['X-Chamber-Login']=base64.b64encode(value.encode()).decode()
                assert (await http.post(base+'enroll',headers=auth)).status==401
            auth['X-Chamber-Login']=base64.b64encode((name+':'+password).encode()).decode()
            response=await http.post(base+'enroll',headers=auth)
            grant=await response.json()
            assert grant['user']==user
            grant=await (await http.post(base+'enroll',headers=auth)).json()
            assert grant['user']==user
            auth={'Authorization':'Bearer '+grant['access_token']}
            for group,path in [(states,'state'),(cameras,'video')]:
                group.append(await stack.enter_async_context(http.ws_connect(base+'ws/'+path,headers=auth)))
            assert not (await states[-1].receive_json())['online']
        image=cv2.imencode('.jpg',numpy.zeros((240,320,3),dtype='uint8'))[1].tobytes()
        st.offer(['WET','DRY'],dict(output='ON',watts=7.2,quality='VALID',
            meter_quality='VALID',meter_observed_at=utc(),last_watts=7.2),image)
        async def check(sock,cam):
            received=set()
            while len(received)<2:
                msg=await sock.receive_json()
                if msg['type']=='state' and msg.get('online') is False and msg.get('data') is None:continue
                if msg['type']=='state':
                    assert msg['data']['power']['watts']==7.2
                    received.add('state')
                if msg['type']=='incident':
                    assert msg['data']['sensor_id']=='S1'
                    received.add('incident')
            assert await cam.receive_bytes()==image
        await asyncio.wait_for(asyncio.gather(*(check(s,c) for s,c in zip(states,cameras))),6)
        local.revoke(USERS[-1])
        assert (await http.get(base+'state',headers=auth)).status==401
        assert not st.pending
        record=account('alice','sample-only')
        code=local.pairing('operator',record).split('|')[2]
        trial={'Authorization':'Bearer '+code,'X-Chamber-Login':base64.b64encode(b'wrong:sample-only').decode()}
        for _ in range(5):
            assert (await http.post(base+'enroll',headers=trial)).status==401
        trial['X-Chamber-Login']=base64.b64encode(b'alice:sample-only').decode()
        assert (await http.post(base+'enroll',headers=trial)).status==401
        for _ in range(2):
            prior=local.pairing('operator',record).split('|')[2]
            assert local.pairing('operator',record).split('|')[2]==prior
            local.revoke('operator')
            old={**trial,'Authorization':'Bearer '+prior}
            assert (await http.post(base+'enroll',headers=old)).status==401


def test_lan_restart(tmp_path):
    from windows_client.preferences import Settings
    import urllib.request,json
    settings=Settings(tmp_path/'settings.dat')
    settings.update('operator','alice','sample-only')
    row=settings.data['accounts']['operator']
    row['lan_code']='X'*32
    settings.save(accounts=settings.data['accounts'])
    for attempt in range(2):
        server=LocalTLS('127.0.0.1',0,settings=Settings(settings.path))
        try:
            if not attempt:
                cert=server.der
                headers={'Authorization':'Bearer '+row['lan_code'],'X-Chamber-Login':base64.b64encode(b'alice:sample-only').decode()}
            else:
                assert server.der==cert
                headers={'Authorization':'Bearer '+token}
            endpoint=f'https://127.0.0.1:{server.port}/mobile/v1/'+('refresh' if attempt else 'enroll')
            req=urllib.request.Request(endpoint,data=b'',headers=headers)
            with urllib.request.build_opener(urllib.request.ProxyHandler({}),urllib.request.HTTPSHandler(context=server.context)).open(req,timeout=5) as res:
                token=json.load(res)['refresh_token']
        finally:server.close()
