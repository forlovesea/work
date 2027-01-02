"""Real Windows publisher against the isolated Ubuntu ASGI app over TLS."""
import asyncio
import socket
import ssl
import uuid

import aiohttp
import uvicorn
from ubuntu_server.app.field_gateway import initialize,gateway
from ubuntu_server.app.mobile import issue
from windows_client.local_tls import certificate
from windows_client.station import Station
from windows_client.core import utc


def test_field_wss(tmp_path):
    asyncio.run(run(tmp_path))


async def run(folder):
    initialize(folder)
    ip='127.0.0.1'
    pem,key,_=certificate(folder,ip)
    tls=ssl.create_default_context(cafile=str(pem))
    sock=socket.socket()
    sock.bind((ip,0))
    addr=f'{ip}:{sock.getsockname()[1]}'
    api=f'https://{addr}/mobile/v1/'
    server=uvicorn.Server(uvicorn.Config(gateway(folder),ssl_certfile=str(pem),ssl_keyfile=str(key),
        log_level='error',access_log=False,ws='websockets-sansio',timeout_graceful_shutdown=2))
    task=asyncio.create_task(server.serve(sockets=[sock]))
    st=Station(addr,(folder/'station.key').read_text(),tls)
    try:
        for _ in range(100):
            if server.started:break
            await asyncio.sleep(.05)
        assert server.started
        async with aiohttp.ClientSession(connector=aiohttp.TCPConnector(ssl=tls)) as http:
            code=issue(folder/'phones','operator')
            grant=await (await http.post(api+'enroll',headers={'Authorization':'Bearer '+code})).json()
            auth={'Authorization':'Bearer '+grant['access_token']}
            async with http.ws_connect(api+'ws/state',headers=auth) as phone:
                assert not (await phone.receive_json())['online']
                st.worker.start()
                st.bench=True
                async def offer(s1):
                    st.offer([s1,'DRY'],dict(output='ON',watts=7.2,quality='VALID',
                        meter_quality='VALID',meter_observed_at=utc(),last_watts=7.2),None)
                    while True:
                        msg=await phone.receive_json(timeout=6)
                        if msg.get('online') and msg['data']['state_seq']==st.seq:break
                await offer('DRY')
                from windows_client.webcam_lan import Feed
                import numpy as np
                import cv2 as cv
                import time
                st.feed=Feed()
                image=np.random.default_rng(7).integers(0,256,(1440,2560,3),dtype=np.uint8)
                async with http.ws_connect(api+'ws/video',headers={**auth,'X-Chamber-Media':'pull'},max_msg_size=8388608) as camera:
                    for kind,width in [('640',640),('photo',2560)]:
                        for _ in range(12):
                            st.feed.frame=(time.monotonic(),b'',image)
                            await camera.send_str(kind)
                            raw=await camera.receive_bytes(timeout=8)
                            if raw:break
                            await asyncio.sleep(.15)
                        assert raw
                        assert cv.imdecode(np.frombuffer(raw,np.uint8),1).shape[1]==width
                for state,kind in [('WET','LEAK_DETECTED'),('DRY','LEAK_CLEARED')]:
                    await offer(state)
                    msg=await phone.receive_json(timeout=6)
                    assert msg['type']=='incident' and msg['data']['type']==kind
                cmd=dict(session_id=st.sid,desired='OFF',reason='simulated command',confirmed=True,manual=True)
                reply=await http.post(api+'bench',headers={**auth,'Idempotency-Key':str(uuid.uuid4())},json=cmd)
                assert reply.status==202
                await offer('DRY')
                order=await asyncio.to_thread(st.incoming.get,True,5)
                assert order['desired']=='OFF' and order['username'].endswith('operator')
                st.result=dict(command_id=order['command_id'],state='SUCCEEDED')
                await offer('DRY')
                await offer('DRY')
                assert (await (await http.get(api+'bench',headers=auth)).json())['last']['state']=='SUCCEEDED'
                assert st.incoming.empty() and not st.pending
    finally:
        st.stop.set()
        if st.worker.is_alive():await asyncio.to_thread(st.worker.join,4)
        server.should_exit=True
        await task
        sock.close()
