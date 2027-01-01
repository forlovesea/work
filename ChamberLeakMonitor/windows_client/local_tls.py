"""Short-lived, private LAN test service. No global trust or firewall changes."""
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
from cryptography import x509
from cryptography.hazmat.primitives import hashes,serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID,ExtendedKeyUsageOID
from ubuntu_server.app.lab import laboratory
from ubuntu_server.app.mobile import issue,USERS


def certificate(folder,ip):
    now=datetime.datetime.now(datetime.timezone.utc)
    key=ec.generate_private_key(ec.SECP256R1())
    name=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,'Chamber LAN test')])
    cert=(x509.CertificateBuilder().subject_name(name).issuer_name(name)
          .public_key(key.public_key()).serial_number(x509.random_serial_number())
          .not_valid_before(now-datetime.timedelta(minutes=5))
          .not_valid_after(now+datetime.timedelta(hours=24))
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
    return pem,private,base64.b64encode(cert.public_bytes(serialization.Encoding.DER)).decode()


class LocalTLS:
    def __init__(self,ip,port=11443):
        addr=ipaddress.IPv4Address(ip)
        if not any(addr in ipaddress.ip_network(n) for n in ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16','127.0.0.0/8')):
            raise ValueError('private network required')
        self.ip=ip
        self.temp=tempfile.TemporaryDirectory(prefix='chamber-lan-')
        folder=Path(self.temp.name)
        self.phones=folder/'phones'
        self.token=secrets.token_urlsafe(32)
        pem,private,self.der=certificate(folder,ip)
        self.context=ssl.create_default_context(cafile=str(pem))
        self.socket=socket.socket()
        try:
            self.socket.bind((ip,port))
            self.port=self.socket.getsockname()[1]
            backend=laboratory(self.phones,self.token)

            async def restricted(scope,receive,send):
                if scope['type']!='lifespan':
                    path=scope['path']
                    station=path=='/station/v1/ws/state' and scope['client'][0]==ip
                    if not station and path not in {
                        '/mobile/v1/'+suffix for suffix in ('enroll','refresh','logout','state','events','bench','ws/state','ws/video')}:
                        if scope['type']=='websocket':
                            return await send({'type':'websocket.close','code':1008})
                        await send({'type':'http.response.start','status':404,'headers':[]})
                        return await send({'type':'http.response.body','body':b''})
                await backend(scope,receive,send)

            config=uvicorn.Config(restricted,host=ip,port=self.port,ws='websockets-sansio',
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

    def _issue(self,user,revoke=False):
        # Serialize replacement with the relay's synchronous registration reads.
        async def update():
            return issue(self.phones,user,revoke)
        return asyncio.run_coroutine_threadsafe(update(),self.loop).result(timeout=3)

    def pairing(self,user):
        return '|'.join(('CLM6',self.ip,self._issue(user),self.der))

    def revoke(self,user):
        self._issue(user,True)

    def close(self):
        self.server.should_exit=True
        self.thread.join(4)
        self.socket.close()
        self.temp.cleanup()
