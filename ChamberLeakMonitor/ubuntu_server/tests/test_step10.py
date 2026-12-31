"""Check the embedded HTTPS/WSS client against a TLS-enabled real ASGI server."""
import asyncio
import datetime
import ipaddress
import socket
import ssl
from pathlib import Path
import uvicorn
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from app.main import create
from app.relay import Relay
from app.setup import digest, provision

def make_certificate(tmp_path):
    key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
    name=x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME,'test')])
    now=datetime.datetime.now(datetime.timezone.utc)
    cert=(x509.CertificateBuilder().subject_name(name).issuer_name(name)
          .public_key(key.public_key()).serial_number(x509.random_serial_number())
          .not_valid_before(now-datetime.timedelta(minutes=1))
          .not_valid_after(now+datetime.timedelta(hours=1))
          .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address('192.0.2.1'))]),False)
          .sign(key,hashes.SHA256()))
    pem=tmp_path/'test.crt'
    pem.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    private=tmp_path/'test.key'
    private.write_bytes(key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,
                                          serialization.NoEncryption()))
    return pem,private

def test_mobile_tls_changed_payload(tmp_path, monkeypatch):
    import pytest
    original = Relay.ingest
    async def with_changed_power(self, topic, data):
        ok = await original(self, topic, data)
        if ok and topic == 'event' and self.state['state_seq'] == 1:
            self.rev += 1
            changed = self.snapshot()
            changed['data']['power']['watts'] = 999
            self.broadcast(changed)
        return ok
    monkeypatch.setattr(Relay, 'ingest', with_changed_power)
    with pytest.raises(RuntimeError, match=r"Status mismatch: .*power"):
        test_mobile_tls(tmp_path)

def test_mobile_tls_transition(tmp_path, monkeypatch):
    # Reproduce the extra online snapshot emitted by Relay.tick between frames.
    original = Relay.ingest
    async def with_transition(self, topic, data):
        ok = await original(self, topic, data)
        if ok and topic == 'event' and self.state['state_seq'] == 1:
            self.rev += 1
            self.broadcast(self.snapshot())
        return ok
    monkeypatch.setattr(Relay, 'ingest', with_transition)
    test_mobile_tls(tmp_path)

def test_mobile_tls(tmp_path):
    from mobile_probe import exercise
    pem,private=make_certificate(tmp_path)
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0))
        port=sock.getsockname()[1]
    asyncio.run(exercise(tmp_path,'192.0.2.1',ssl.create_default_context(cafile=str(pem)),
                         (port,dict(ssl_certfile=str(pem),ssl_keyfile=str(private)))))

def test_local_tls(tmp_path):
    pem,private=make_certificate(tmp_path)
    tokens=provision(tmp_path/'hashes')
    relay=Relay(':memory:')
    app=create((relay,{digest(t):u for u,t in tokens.items()},None))
    source=(Path(__file__).parents[1]/'deploy'/'step10-local.sh').read_text().split("<<'PY'\n")[1].split('\nPY\n')[0]
    compile(source,'step10-local.sh','exec')
    async def run():
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0))
            server=uvicorn.Server(uvicorn.Config(app,log_level='error',ssl_certfile=str(pem),ssl_keyfile=str(private)))
            task=asyncio.create_task(server.serve(sockets=[sock]))
            try:
                for _ in range(100):
                    if server.started:break
                    await asyncio.sleep(.03)
                assert server.started
                code=source.replace('11443',str(sock.getsockname()[1])).replace('sys.argv[1]',"'192.0.2.1'")
                code=code.replace('ssl.create_default_context()','ssl.create_default_context(cafile=ca)')
                code=code.replace("json.loads(Path('/etc/chamber-relay/initial-tokens.json').read_text())",'fixture_tokens')
                await asyncio.to_thread(exec,code,dict(ca=str(pem),fixture_tokens=tokens))
            finally:
                server.should_exit=True
                await task
    asyncio.run(run())
