"""Private LAN field service. No global trust or firewall changes."""
import asyncio
import base64
import datetime
import ipaddress
import os
from pathlib import Path
import secrets
import socket
import ssl
import tempfile
import threading
import time

import uvicorn
from uvicorn.protocols.websockets.websockets_sansio_impl import WebSocketsSansIOProtocol
from websockets.exceptions import InvalidState
from .preferences import derive
from .guest import Guests
from ubuntu_server.app.setup import digest
from cryptography import x509
from cryptography.hazmat.primitives import hashes,serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID,ExtendedKeyUsageOID
from ubuntu_server.app.lab import laboratory
from ubuntu_server.app.mobile import issue,USERS


class LanSocket(WebSocketsSansIOProtocol):
    def shutdown(self):
        try:
            super().shutdown()
        except InvalidState:
            # Peer initiated a close while Uvicorn was stopping the server.
            if self.conn.state.name not in ('CLOSING','CLOSED'):raise
            self.transport.close()


def certificate(folder,ip,settings=None):
    if settings:
        saved=settings.data.get('lan_tls',{}).get(ip)
        if saved:
            pem,private=folder/'lan.pem',folder/'lan.key'
            pem.write_bytes(saved['pem'].encode())
            private.write_bytes(saved['key'].encode())
            return pem,private,saved['der']
    now=datetime.datetime.now(datetime.timezone.utc)
    key=ec.generate_private_key(ec.SECP256R1())
    name=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,'Chamber LAN test')])
    cert=(x509.CertificateBuilder().subject_name(name).issuer_name(name)
          .public_key(key.public_key()).serial_number(x509.random_serial_number())
          .not_valid_before(now-datetime.timedelta(minutes=5))
          .not_valid_after(now+datetime.timedelta(days=3650))
          .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.IPv4Address(ip))]),False)
          .add_extension(x509.BasicConstraints(ca=False,path_length=None),True)
          .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]),False)
          .sign(key,hashes.SHA256()))
    pem=folder/'lan.pem'
    private=folder/'lan.key'
    pem.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    with os.fdopen(os.open(private,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'wb') as f:
        f.write(key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,
                                  serialization.NoEncryption()))
    der=base64.b64encode(cert.public_bytes(serialization.Encoding.DER)).decode()
    if settings:
        settings.save(lan_tls={**settings.data.get('lan_tls',{}),ip:dict(pem=pem.read_text(),key=private.read_text(),der=der)})
    return pem,private,der


class LocalTLS:
    def __init__(self,ip,port=11443,journal_path=None,settings=None):
        addr=ipaddress.IPv4Address(ip)
        if not any(addr in ipaddress.ip_network(n) for n in ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16','127.0.0.0/8')):
            raise ValueError('private network required')
        self.pending={}
        self.mobile_status='휴대전화 HTTPS 요청 대기'
        self.registrations=0
        self.ip=ip
        self.temp=tempfile.TemporaryDirectory(prefix='chamber-lan-')
        folder=Path(self.temp.name)
        home=settings.path.parent/('lan-'+ip) if settings else folder
        home.mkdir(exist_ok=True)
        self.phones=home/'phones'
        self.settings=settings
        self.token=secrets.token_urlsafe(32)
        pem,private,self.der=certificate(folder,ip,settings)
        self.context=ssl.create_default_context(cafile=str(pem))
        self.socket=socket.socket()
        try:
            self.socket.bind((ip,port))
            self.port=self.socket.getsockname()[1]
            backend=self.backend=laboratory(self.phones,self.token,str(home/"sessions.sqlite") if settings else ":memory:")
            from .journal import mount
            self.names={}
            if settings:
                for user in USERS:
                    record=settings.data['accounts'].get(user,{})
                    if record.get('lan_code'):
                        self.names[user]=record['name']
                        code=issue(self.phones,user,personal=record['lan_code'],name=record['name'])
                        self.pending[('Bearer '+code).encode()]=dict(slot=user,account=record,expires=float('inf'),tries=5,busy=False)
                    elif (self.phones/user).exists():
                        issue(self.phones,user,True)
            if journal_path is None:
                from .field import Incidents
                journal_path=folder/'log.sqlite'
                Incidents(journal_path).db.close()
            mount(backend,journal_path,self.names)

            async def restricted(scope,receive,send):
                if scope['type']!='lifespan':
                    path=scope['path']
                    if path in ('/mobile/v1/enroll','/mobile/v1/refresh') and scope['type']=='http':
                        original_send=send
                        async def track(message):
                            if message['type']=='http.response.start':
                                self.registrations+=1
                                op='등록' if path.endswith('enroll') else '세션 갱신'
                                self.mobile_status=f"휴대전화 {op} HTTP {message['status']} · 누적 {self.registrations}회"
                            await original_send(message)
                        send=track
                    if path=='/mobile/v1/enroll' and scope['type']=='http':
                        if not await self.authenticate(scope['headers']):
                            await send({'type':'http.response.start','status':401,'headers':[]})
                            return await send({'type':'http.response.body','body':b'{}'})
                    station=path=='/station/v1/ws/state' and scope['client'][0]==ip
                    if not station and path not in {
                        '/mobile/v1/'+suffix for suffix in ('enroll','refresh','logout','state','events','bench','journal','ws/state','ws/video')}:
                        if scope['type']=='websocket':
                            return await send({'type':'websocket.close','code':1008})
                        await send({'type':'http.response.start','status':404,'headers':[]})
                        return await send({'type':'http.response.body','body':b''})
                await backend(scope,receive,send)

            config=uvicorn.Config(restricted,host=ip,port=self.port,ws=LanSocket,
                lifespan='on',http='h11',loop='asyncio',log_config=None,access_log=False,
                proxy_headers=False,ssl_certfile=str(pem),ssl_keyfile=str(private),
                timeout_graceful_shutdown=2,ws_per_message_deflate=False,ws_max_size=262144)
            config.load()
            private.unlink()
            self.server=uvicorn.Server(config)
            self.thread=threading.Thread(target=self.serve,daemon=True)
            self.thread.start()
            for _ in range(100):
                if self.server.started:return
                if not self.thread.is_alive():break
                time.sleep(.02)
            self.close()
            raise RuntimeError('TLS startup failed')
        except BaseException:
            self.socket.close()
            self.temp.cleanup()
            raise

    def serve(self):
        async def run():
            self.loop=asyncio.get_running_loop()
            await self.server.serve(sockets=[self.socket])
        asyncio.run(run())

    async def authenticate(self,headers):
        auth=[v for k,v in headers if k==b'authorization']
        credentials=[v for k,v in headers if k==b'x-chamber-login']
        guests=self.backend.state.mobile.guests
        if guests and len(auth)==1 and guests.pending.get(digest(auth[0].decode('latin1')),0)>time.monotonic():return True
        if len(auth)!=1 or len(credentials)!=1 or len(credentials[0])>1024:return False
        row=self.pending.get(auth[0])
        if not row or row['expires']<=time.monotonic() or row['busy'] or row['tries']<=0:return False
        row['tries']-=1
        row['busy']=True
        try:
            name,password=base64.b64decode(credentials[0],validate=True).decode().split(':',1)
            record=row['account']
            if name!=record['name'] or not 8<=len(password)<=128:return False
            check=await asyncio.to_thread(derive,password,record['salt'])
            if self.pending.get(auth[0]) is not row or not secrets.compare_digest(check,record['check']):
                return False
            row['tries']=5
            return True
        except ValueError:
            return False
        finally:
            row['busy']=False

    def _issue(self,user,revoke=False,account=None):
        # Serialize replacement with the relay's synchronous registration reads.
        async def update():
            code=issue(self.phones,user,revoke,personal=None if revoke else account.setdefault('lan_code',secrets.token_urlsafe(24)),
                       name=None if revoke else account['name'])
            self.pending={k:v for k,v in self.pending.items() if v['slot']!=user}
            if not revoke:
                self.names[user]=account["name"]
                self.pending[('Bearer '+code).encode()]=dict(slot=user,account=account,
                    expires=float('inf'),tries=5,busy=False)
            return code
        return asyncio.run_coroutine_threadsafe(update(),self.loop).result(timeout=3)

    def shared(self,enabled):
        async def change():
            sessions=self.backend.state.mobile
            if not enabled:
                sessions.guests=None
                return None
            if sessions.guests is None:sessions.guests=Guests()
            return '|'.join(('CLM9',self.ip,sessions.guests.issue(),self.der,'shared'))
        return asyncio.run_coroutine_threadsafe(change(),self.loop).result(timeout=3)

    def pairing(self,user,account):
        return '|'.join(('CLM7',self.ip,self._issue(user,account=account),self.der,account['name']))

    def revoke(self,user):
        self._issue(user,True)

    def close(self):
        self.server.should_exit=True
        self.thread.join(4)
        self.socket.close()
        if self.thread.is_alive():
            self.server.force_exit=True
            self.thread.join(1)
        if self.thread.is_alive():raise TimeoutError('TLS shutdown timeout')
        self.temp.cleanup()
