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
        assert qr==server.shared(True) and qr.startswith('CLM8|') and qr.endswith('|')
        public=auth(qr.split('|')[2])
        private=auth(server.pairing('operator',account('alice','sample-only')).split('|')[2])
        assert (await http.post(base+'enroll',headers=private)).status==401
        private['X-Chamber-Login']=base64.b64encode(b'alice:sample-only').decode()
        owner=auth((await (await http.post(base+'enroll',headers=private)).json())['access_token'])
        phones=[]
        for _ in range(5):
            row=await (await http.post(base+'enroll',headers=public)).json()
            assert row['user']=='guest'
            phones.append(row)
        assert len(set(p['access_token'] for p in phones))==5
        first=auth(phones[0]['access_token'])
        assert (await http.post(base+'logout',headers=first)).status==200
        assert (await http.get(base+'state',headers=first)).status==401
        row=await (await http.post(base+'refresh',headers=auth(phones[1]['refresh_token']))).json()
        guest=auth(row['access_token'])
        for path in ('bench','state','events'):
            assert (await http.get(base+path,headers=guest)).status==200
        body=dict(session_id='example',desired='ON',confirmed=True,reason='test')
        assert (await http.post(base+'bench',headers={**guest,'Idempotency-Key':'0123456789abcdef'},json=body)).status==403
        async with http.ws_connect(base+'ws/state',headers=guest) as ws, http.ws_connect(base+'ws/video',headers=guest) as video:
            await ws.receive_json()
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
