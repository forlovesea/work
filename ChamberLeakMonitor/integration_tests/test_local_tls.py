import asyncio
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
            raw=local.pairing(user)
            q=cv2.QRCodeEncoder_create().encode(raw)
            assert len(q)>0
            _,ip,code,der=raw.split('|')
            assert der==local.der and ip==local.ip
            auth={'Authorization':'Bearer '+code}
            response=await http.post(base+'enroll',headers=auth)
            grant=await response.json()
            assert grant['user']==user
            assert (await http.post(base+'enroll',headers=auth)).status==401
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
        for _ in range(12):
            # Reissuing an operator code invalidates its predecessor immediately.
            prior=local.pairing('operator').split('|')[2]
            local.pairing('operator')
            old={'Authorization':'Bearer '+prior}
            assert (await http.post(base+'enroll',headers=old)).status==401
