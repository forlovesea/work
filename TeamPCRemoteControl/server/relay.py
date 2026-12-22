"""TeamPCRemoteControl relay. Python 3.10+, standard library only."""
import argparse
import asyncio
import sqlite3
import re
from team_auth import Access, canonical
import json
import os
import ssl
import struct
import time
import secrets
import smtplib
from email.message import EmailMessage

def send_auth_email(email, role, name, request, link):
    host = os.environ.get('TEAMREMOTE_SMTP_HOST')
    user = os.environ.get('TEAMREMOTE_SMTP_USER')
    password = os.environ.get('TEAMREMOTE_SMTP_PASSWORD')
    sender = os.environ.get('TEAMREMOTE_SMTP_FROM') or user
    if not all((host, user, password, sender)):
        raise ValueError('SMTP is not configured')
    message = EmailMessage()
    action = '기기 등록' if role == 'target' else '원격 로그인'
    message['Subject'] = f'[TeamPCRemoteControl] {action} 요청'
    message['From'] = sender
    message['To'] = email
    guide = ('해당 PC의 TARGET 관리 창에 표시된 6자리 번호를 입력하세요.' if role == 'target' else
             f'HOST 화면의 요청 번호가 {request}인지 확인하고 일치할 때만 승인하세요.')
    message.set_content(f'{action} · PC: {name}\n{guide}\n{link}\n'
                        '5분 후 만료됩니다. 타인에게 전달하지 마세요. 요청하지 않았다면 무시하세요.')
    with smtplib.SMTP(host, int(os.environ.get('TEAMREMOTE_SMTP_PORT', '587')), timeout=15) as smtp:
        smtp.starttls(context=ssl.create_default_context())
        smtp.login(user, password)
        smtp.send_message(message)

MAX_MESSAGE = 8 * 1024 * 1024

async def read_message(reader, timeout=35, prefix=None):
    async def read():
        size = struct.unpack('!I', prefix or await reader.readexactly(4))[0]
        if not 0 < size <= MAX_MESSAGE:
            raise ValueError('Invalid message size')
        value = json.loads(await reader.readexactly(size))
        if not isinstance(value, dict):
            raise ValueError('Expected object')
        return value
    return await asyncio.wait_for(read(), timeout)

class Peer:
    def __init__(self, reader, writer):
        self.reader, self.writer = reader, writer
        self.lock = asyncio.Lock()
        self.role = self.id = self.name = self.email = ''
        self.other = None
        self.resume_token = None
        self.reconnect_attempts = 3
        self.file_transfer = None
        self.file_session = None

    async def send(self, value):
        raw = json.dumps(value, separators=(',', ':')).encode()
        if len(raw) > MAX_MESSAGE:
            raise ValueError('Message too large')
        async with self.lock:
            self.writer.write(struct.pack('!I', len(raw)) + raw)
            await asyncio.wait_for(self.writer.drain(), 10)

class Relay:
    def __init__(self, access):
        self.access = access
        self.resumes = {}
        self.targets = {}
        self.peers = set()

    async def detach(self, peer, reason="connection_lost"):
        other = peer.other
        peer.other = None
        peer.file_session = None
        if other and other.other is peer:
            other.other = None
            other.file_session = None
            try:
                await other.send({'type': 'ended', 'reason': reason})
            except (OSError, asyncio.TimeoutError):
                other.writer.close()

    async def handle(self, reader, writer):
        p = Peer(reader, writer)
        address = writer.get_extra_info('peername')[0]
        if len(self.peers) >= 288:
            writer.close()
            return
        self.peers.add(p)
        operation = 'handshake'
        try:
            prefix = await asyncio.wait_for(reader.readexactly(4), 10)
            if prefix in (b'GET ', b'POST'):
                operation = 'https'
                await self.access.http(prefix, reader, writer)
                return
            if len(self.peers) > 256 or int.from_bytes(prefix, 'big') > 8192:
                raise ValueError('Handshake limit')
            hello = await read_message(reader, 10, prefix)
            p.role = hello.get('role')
            if hello.get('type') != 'hello' or p.role not in ('host', 'target'):
                raise ValueError('Invalid hello')
            identity, name = hello.get('id'), hello.get('name')
            if not isinstance(identity, str) or not re.fullmatch('[0-9a-f]{32}', identity):
                raise ValueError('Invalid device ID')
            if not isinstance(name, str) or not name.isprintable() or not 1 <= len(name) <= 80:
                raise ValueError('Invalid PC name')
            p.id, p.name = identity, name
            p.email = canonical(hello.get('email'))
            if p.email not in self.access.members:
                raise ValueError('등록된 팀 이메일을 확인하세요.')
            p.file_transfer = hello.get('file_transfer')
            attempts = hello.get('reconnect_attempts', 3)
            if not isinstance(attempts, int) or isinstance(attempts, bool) or not 0 <= attempts <= 10:
                raise ValueError('Invalid reconnect attempts')
            p.reconnect_attempts = attempts
            now = time.monotonic()
            self.resumes = {k:v for k,v in self.resumes.items() if v[2] > now}
            if p.role == 'target':
                operation = 'device authentication'
                digest, known = self.access.check_device(p.id, p.email, hello.get('device_key'))
                if not known:
                    if hello.get('enroll') is not True:
                        raise ValueError('TARGET 관리 창에서 설치 / 인증을 실행하세요.')
                    await self.access.verify(p, address)
                    self.access.register(p.id, p.email, digest, p.name)
                if p.id in self.targets:
                    raise ValueError('Target ID already online')
                self.targets[p.id] = p
            else:
                operation = 'host authentication'
                resume = hello.get('resume_token')
                if resume is None:
                    await self.access.verify(p, address)
                else:
                    entry = self.resumes.get(resume) if isinstance(resume, str) else None
                    if not entry or entry[:2] != (p.email, p.id):
                        raise ValueError('세션이 만료되었습니다. 이메일 인증을 다시 진행하세요.')
                    del self.resumes[resume]
                    old = entry[3]
                    if old in self.peers:
                        old.writer.close()
                        await self.detach(old)
                p.resume_token = secrets.token_urlsafe(32)
                if len(self.resumes) >= 512:
                    del self.resumes[min(self.resumes, key=lambda k:self.resumes[k][2])]
                self.resumes[p.resume_token] = (p.email, p.id, time.monotonic() + 300, p)
            await p.send({'type': 'ok', 'resume_token': p.resume_token})
            await self.messages(p, reader)
        except asyncio.IncompleteReadError as exc:
            if exc.partial:
                self.log_disconnect(p, operation, exc)
        except (OSError, ValueError, TypeError, asyncio.TimeoutError, sqlite3.Error, asyncio.LimitOverrunError) as exc:
            if operation != 'https' and not writer.is_closing():
                reason = str(exc) if type(exc) is ValueError else '인증 처리 실패'
                try:
                    await p.send({'type': 'error', 'message': reason})
                except (OSError, asyncio.TimeoutError):
                    pass
            self.log_disconnect(p, operation, exc)
        finally:
            if self.targets.get(p.id) is p:
                del self.targets[p.id]
            await self.detach(p)
            self.peers.discard(p)
            writer.close()
            try:
                await asyncio.wait_for(writer.wait_closed(), 5)
            except (OSError, asyncio.TimeoutError):
                pass

    async def messages(self, p, reader):
        operation = 'client message'
        try:
            while True:
                m = await read_message(reader)
                if p.writer.is_closing(): return
                kind = m.get('type')
                operation = kind if isinstance(kind, str) and kind in (
                    'ping', 'list', 'connect', 'disconnect', 'frame', 'input', 'file'
                ) else 'unsupported'
                if kind == 'ping':
                    if p.resume_token and p.resume_token in self.resumes:
                        entry = self.resumes[p.resume_token]
                        if entry[3] is p:
                            self.resumes[p.resume_token] = (p.email, p.id, time.monotonic() + 300, p)
                    await p.send({'type': 'pong'})
                elif kind == 'list' and p.role == 'host':
                    await p.send({'type': 'targets', 'targets': [
                        {'id': t.id, 'name': t.name, 'state': 'busy' if t.other else 'ready'}
                        for t in self.targets.values() if t.email == p.email]})
                elif kind == 'connect' and p.role == 'host':
                    t = self.targets.get(m.get('id'))
                    if p.other or not t or t.email != p.email or t.other:
                        await p.send({'type': 'error', 'message': 'Target unavailable or busy'})
                        continue
                    p.other, t.other = t, p
                    media = 'relay-jpeg'
                    attempts = min(p.reconnect_attempts, t.reconnect_attempts)
                    files = 'chunks-v1' if p.file_transfer == t.file_transfer == 'chunks-v1' else None
                    p.file_session = t.file_session = secrets.token_hex(16) if files else None
                    await p.send({'type': 'paired', 'id': t.id, 'name': t.name, 'media': media, 'reconnect_attempts': attempts, 'file_transfer': files, 'file_session': p.file_session})
                    await t.send({'type': 'paired', 'media': media, 'reconnect_attempts': attempts, 'file_transfer': files, 'file_session': p.file_session})
                elif kind == 'disconnect':
                    await self.detach(p, 'requested')
                    await p.send({'type': 'ended', 'reason': 'requested'})
                elif kind == 'frame' and p.role == 'target' and p.other:
                    await p.other.send(m)
                elif kind == 'input' and p.role == 'host' and p.other:
                    await p.other.send(m)
                elif kind == 'file' and p.other:
                    # File traffic is scoped to this authenticated pair and a fresh
                    # per-pair identity. Old packets cannot affect a resumed session.
                    if not p.file_session or m.get('session') != p.file_session:
                        continue
                    expected = 'request' if p.role == 'host' else 'response'
                    request_id = m.get('id')
                    if (m.get('side') != expected or not isinstance(request_id, str) or
                            len(request_id) != 32 or any(c not in '0123456789abcdef' for c in request_id) or
                            len(json.dumps(m, separators=(',', ':')).encode()) > 384 * 1024):
                        raise ValueError('Invalid file transfer packet')
                    if expected == 'request' and m.get('action') not in (
                            'list', 'upload_begin', 'upload_chunk', 'download_begin', 'download_chunk', 'finish', 'cancel'):
                        raise ValueError('Invalid file transfer operation')
                    await p.other.send(m)
                else:
                    # Late frames/input after disconnect are harmless and discarded.
                    if kind not in ('frame', 'input', 'file'):
                        raise ValueError('Unsupported operation')
        except asyncio.IncompleteReadError as exc:
            if exc.partial:
                self.log_disconnect(p, operation, exc)
        except (OSError, ValueError, TypeError, asyncio.TimeoutError) as exc:
            self.log_disconnect(p, operation, exc)

    @staticmethod
    def log_disconnect(peer, operation, error):
        role = peer.role if peer.role in ('target', 'host') else 'unknown'
        if operation == 'https':
            print('HTTPS request closed:', type(error).__name__, flush=True)
            return
        reason = str(error).replace('\n', ' ')[:160]
        print(
            'Relay connection closed role={} operation={} error={}: {}'.format(
                role, operation, type(error).__name__, reason
            ),
            flush=True,
        )

async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bind', default='0.0.0.0')
    parser.add_argument('--port', type=int, default=51000)
    parser.add_argument('--cert', required=True)
    parser.add_argument('--key', required=True)
    args = parser.parse_args()
    if 55000 <= args.port <= 60000:
        parser.error('55000-60000 is reserved for the existing smartphone RemoteControl.')
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(args.cert, args.key)
    os.umask(0o077)
    with open(os.environ['TEAMREMOTE_MEMBERS'], encoding='utf-8-sig') as source:
        members = [line.strip() for line in source if line.strip() and not line.startswith('#')]
    access = Access(os.environ['TEAMREMOTE_DB'], members, os.environ['TEAMREMOTE_ORIGIN'], send_auth_email)
    relay = Relay(access)
    server = await asyncio.start_server(relay.handle, args.bind, args.port, ssl=context, ssl_handshake_timeout=10)
    print('TeamPCRemoteControl TLS relay listening on port', args.port, flush=True)
    async with server:
        await server.serve_forever()

if __name__ == '__main__':
    asyncio.run(main())
