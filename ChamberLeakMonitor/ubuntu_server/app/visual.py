"""Bounded, on-demand camera lanes. No image persistence on the gateway."""
import asyncio
from fastapi import HTTPException, WebSocketDisconnect

LIMIT=8*1024*1024
CHUNK=196608


class Lane:
    def __init__(self):
        self.pending={}
        self.queue=asyncio.Queue(12)
        self.active=False

    async def fetch(self,key):
        if not self.active:
            return b''
        if key not in self.pending:
            future=asyncio.get_running_loop().create_future()
            self.pending[key]=future
            self.queue.put_nowait((key,future))
        return await asyncio.wait_for(asyncio.shield(self.pending[key]),17)

    async def serve(self,ws):
        if self.active:
            return await ws.close(code=1008)
        self.active=True
        try:
            await ws.accept()
            while True:
                try:
                    key,future=await asyncio.wait_for(self.queue.get(),3)
                except asyncio.TimeoutError:
                    key,future='ping',None
                await ws.send_text(key)
                async def read():
                    n=int(await ws.receive_text())
                    if not 0<=n<=LIMIT:
                        raise ValueError()
                    buf=bytearray()
                    while len(buf)<n:
                        part=await ws.receive_bytes()
                        if not 0<len(part)<=min(CHUNK,n-len(buf)):
                            raise ValueError()
                        buf.extend(part)
                    if n and not (buf.startswith(b'\xff\xd8') and buf.endswith(b'\xff\xd9')):
                        raise ValueError()
                    return bytes(buf)
                data=await asyncio.wait_for(read(),15)
                await ws.send_text('ok')
                if future:
                    self.pending.pop(key,None)
                    future.set_result(data)
        except (WebSocketDisconnect,OSError,ValueError,asyncio.TimeoutError,RuntimeError,KeyError):
            pass
        finally:
            self.active=False
            for f in self.pending.values():
                if not f.done():f.set_result(b'')
            self.pending.clear()
            while not self.queue.empty():self.queue.get_nowait()


class Visual:
    def __init__(self):
        self.lanes={'live':Lane(),'photo':Lane()}
        self.clients=0

    async def watch(self,ws,identify,auth):
        if self.clients>=10 or identify(auth)=='guest':
            return await ws.close(code=1008)
        self.clients+=1
        try:
            await ws.accept()
            while True:
                key=await asyncio.wait_for(ws.receive_text(),30)
                if key not in ('640','1280','1920','2560','photo') or identify(auth)=='guest':
                    return await ws.close(code=1008)
                lane=self.lanes['photo' if key=='photo' else 'live']
                data=await lane.fetch(key)
                if identify(auth)=='guest':return await ws.close(code=1008)
                await asyncio.wait_for(ws.send_bytes(data),12)
                await asyncio.sleep(.12 if key!='photo' else 1)
        except (HTTPException,WebSocketDisconnect,asyncio.TimeoutError,OSError,RuntimeError,KeyError):
            pass
        finally:
            self.clients-=1
