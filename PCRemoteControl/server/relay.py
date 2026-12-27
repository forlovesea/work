"""PCRemoteControl relay. Python 3.8+, standard library only."""
import argparse
import asyncio
import hmac
import hashlib
import json
import os
import ssl
import struct
import time
import secrets
import smtplib
from email.message import EmailMessage

AUTH_EMAIL = 'forlovesea@gmail.com'
AUTH_SECONDS = 300

def send_auth_email(code):
    host = os.environ.get('PCREMOTE_SMTP_HOST')
    user = os.environ.get('PCREMOTE_SMTP_USER')
    password = os.environ.get('PCREMOTE_SMTP_PASSWORD')
    sender = os.environ.get('PCREMOTE_SMTP_FROM') or user
    if not all((host, user, password, sender)):
        raise ValueError('SMTP is not configured')
    message = EmailMessage()
    message['Subject'] = 'PCRemoteControl verification code'
    message['From'] = sender
    message['To'] = AUTH_EMAIL
    message.set_content('Your PCRemoteControl verification code: ' + code + '\nExpires in 5 minutes. Do not share this code.')
    with smtplib.SMTP(host, int(os.environ.get('PCREMOTE_SMTP_PORT', '587')), timeout=15) as smtp:
        smtp.starttls(context=ssl.create_default_context())
        smtp.login(user, password)
        smtp.send_message(message)

MAX_MESSAGE = 8 * 1024 * 1024

async def read_message(reader, timeout=35):
    async def read():
        size = struct.unpack('!I', await reader.readexactly(4))[0]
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
        self.role = self.id = self.name = ''
        self.other = None
        self.media = None
        self.resume_token = None
        self.reconnect_attempts = 3
        self.clipboard = None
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
    def __init__(self, password, mail_sender=send_auth_email, target_keys=None):
        self.password = password
        self.mail_sender = mail_sender
        self.mail_times = {}
        self.last_mail = float('-inf')

        self.resumes = {}
        self.targets = {}
        self.peers = set()
        self.failures = {}
        self.target_keys = target_keys or {}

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
        if len(self.peers) >= 256:
            writer.close()
            return
        self.peers.add(p)
        operation = 'handshake'
        try:
            now = time.monotonic()
            self.failures = {ip: entry for ip, entry in self.failures.items() if now - entry[1] < 60}
            if self.failures.get(address, (0, 0))[0] >= 10:
                await p.send({'type': 'error', 'message': 'Too many attempts; wait 60 seconds.'})
                return
            hello = await read_message(reader, 10)
            # A separately provisioned device key authenticates only a TARGET service.
            # HOSTs always retain password + email verification.
            device_key = hello.get('device_key')
            device_authenticated = False
            if device_key is not None:
                target_id = hello.get('id')
                expected = self.target_keys.get(target_id) if isinstance(target_id, str) else None
                device_authenticated = (hello.get('type') == 'hello' and hello.get('role') == 'target' and
                    isinstance(device_key, str) and len(device_key) == 64 and
                    isinstance(expected, str) and hmac.compare_digest(
                        hashlib.sha256(device_key.encode('utf-8')).hexdigest(), expected))
                if not device_authenticated:
                    count = self.failures.get(address, (0, now))[0]
                    self.failures[address] = (count + 1, now)
                    await p.send({'type': 'error', 'message': 'Device authentication failed'})
                    return
            password = hello.get('password')
            if not device_authenticated and (not isinstance(password, str) or not hmac.compare_digest(password.encode(), self.password.encode())):
                count = self.failures.get(address, (0, now))[0]
                self.failures[address] = (count + 1, now)
                await p.send({'type': 'error', 'message': 'Authentication failed'})
                return
            p.role = hello.get('role')
            p.media = hello.get('media')
            p.clipboard = hello.get('clipboard')
            p.file_transfer = hello.get('file_transfer')
            if hello.get('type') != 'hello' or p.role not in ('target', 'host'):
                raise ValueError('Invalid hello')
            identity = hello.get('id', '')
            if not isinstance(identity, str) or len(identity) > 80:
                raise ValueError('Invalid peer identity')
            p.id = identity
            attempts = hello.get('reconnect_attempts', 3)
            if not isinstance(attempts, int) or isinstance(attempts, bool) or not 0 <= attempts <= 10:
                raise ValueError('Invalid reconnect attempts')
            p.reconnect_attempts = attempts
            self.resumes = {key: value for key, value in self.resumes.items() if value[2] > now}
            resume = hello.get('resume_token')
            resumed = False
            if resume is not None and not device_authenticated:
                entry = self.resumes.get(resume) if isinstance(resume, str) else None
                if not entry or entry[:2] != (p.role, p.id):
                    await p.send({'type': 'error', 'message': 'Session resumption expired or invalid; authenticate again.'})
                    return
                old = entry[3]
                if old in self.peers:
                    old.writer.close()
                    await self.detach(old)
                    if self.targets.get(old.id) is old:
                        del self.targets[old.id]
                p.resume_token = resume
                resumed = True
            if not device_authenticated and not resumed:
                operation = 'email verification'
                await self.verify_email(p, reader, address)
            operation = 'target registration'
            if p.role == 'target':
                p.id, p.name = hello.get('id'), hello.get('name')
                if not isinstance(p.id, str) or not 1 <= len(p.id) <= 80 or not isinstance(p.name, str) or not 1 <= len(p.name) <= 80:
                    raise ValueError('Invalid target identity')
                if p.id in self.targets:
                    await p.send({'type': 'error', 'message': 'Target ID already online'})
                    return
                self.targets[p.id] = p
            if not device_authenticated and isinstance(p.id, str) and 1 <= len(p.id) <= 80:
                p.resume_token = p.resume_token or secrets.token_urlsafe(32)
                # Bound in-memory bearer credential, refreshed while connected; five
                # minutes to recover after loss. Password is still checked above.
                if len(self.resumes) >= 512:
                    oldest = min(self.resumes, key=lambda key: self.resumes[key][2])
                    del self.resumes[oldest]
                self.resumes[p.resume_token] = (p.role, p.id, time.monotonic() + 300, p)
            await p.send({'type': 'ok', 'resume_token': p.resume_token})
            await self.messages(p, reader)
        except asyncio.IncompleteReadError as exc:
            if exc.partial:
                self.log_disconnect(p, operation, exc)
        except (OSError, ValueError, TypeError, asyncio.TimeoutError) as exc:
            self.log_disconnect(p, operation, exc)
        finally:
            if self.targets.get(p.id) is p:
                del self.targets[p.id]
            await self.detach(p)
            self.peers.discard(p)
            writer.close()
            try:
                await writer.wait_closed()
            except (OSError, asyncio.TimeoutError):
                pass

    async def verify_email(self, p, reader, address):
        now = time.monotonic()
        self.mail_times = {ip: ts for ip, ts in self.mail_times.items() if now - ts < 60}
        if address in self.mail_times or now - self.last_mail < 5:
            await p.send({'type': 'error', 'message': 'Email request limit; wait 60 seconds.'})
            raise ValueError('Email request limit')
        self.mail_times[address] = self.last_mail = now
        code = '{:06d}'.format(secrets.randbelow(1000000))
        try:
            await asyncio.wait_for(asyncio.get_running_loop().run_in_executor(None, self.mail_sender, code), 25)
        except Exception:
            await p.send({'type': 'error', 'message': 'Verification email could not be sent. Check server SMTP settings.'})
            raise ValueError('Email delivery failed')
        await p.send({'type': 'email_required', 'email': AUTH_EMAIL, 'expires_in': AUTH_SECONDS})
        operation = 'email verification'
        verification = await read_message(reader, AUTH_SECONDS)
        supplied = verification.get('code')
        if verification.get('type') != 'verify_email' or not isinstance(supplied, str) or not hmac.compare_digest(supplied.encode(), code.encode()):
            await p.send({'type': 'error', 'message': 'Email verification failed. Reconnect to request a new code.'})
            raise ValueError('Email verification failed')

    async def messages(self, p, reader):
        operation = 'client message'
        try:
            while True:
                m = await read_message(reader)
                kind = m.get('type')
                operation = kind if isinstance(kind, str) and kind in (
                    'ping', 'list', 'connect', 'disconnect', 'frame', 'input', 'rtc', 'file'
                ) else 'unsupported'
                if kind == 'ping':
                    if p.resume_token and p.resume_token in self.resumes:
                        entry = self.resumes[p.resume_token]
                        if entry[3] is p:
                            self.resumes[p.resume_token] = (p.role, p.id, time.monotonic() + 300, p)
                    await p.send({'type': 'pong'})
                elif kind == 'list' and p.role == 'host':
                    await p.send({'type': 'targets', 'targets': [
                        {'id': t.id, 'name': t.name, 'state': 'busy' if t.other else 'ready'}
                        for t in self.targets.values()]})
                elif kind == 'connect' and p.role == 'host':
                    t = self.targets.get(m.get('id'))
                    if p.other or not t or t.other:
                        await p.send({'type': 'error', 'message': 'Target unavailable or busy'})
                        continue
                    p.other, t.other = t, p
                    media = 'webrtc-v1' if p.media == t.media == 'webrtc-v1' else 'relay-jpeg'
                    attempts = min(p.reconnect_attempts, t.reconnect_attempts)
                    files = 'chunks-v1' if p.file_transfer == t.file_transfer == 'chunks-v1' else None
                    clipboard = 'text-png-v1' if files and p.clipboard == t.clipboard == 'text-png-v1' else None
                    p.file_session = t.file_session = secrets.token_hex(16) if files else None
                    await p.send({'type': 'paired', 'id': t.id, 'name': t.name, 'media': media, 'reconnect_attempts': attempts, 'file_transfer': files, 'file_session': p.file_session, 'clipboard': clipboard})
                    await t.send({'type': 'paired', 'media': media, 'reconnect_attempts': attempts, 'file_transfer': files, 'file_session': p.file_session, 'clipboard': clipboard})
                elif kind == 'disconnect':
                    await self.detach(p, 'requested')
                    await p.send({'type': 'ended', 'reason': 'requested'})
                elif kind == 'frame' and p.role == 'target' and p.other:
                    await p.other.send(m)
                elif kind == 'input' and p.role == 'host' and p.other:
                    await p.other.send(m)
                elif kind == 'clipboard' and p.other:
                    if (not p.file_session or m.get('session') != p.file_session or
                            not (p.clipboard == p.other.clipboard == 'text-png-v1')):
                        continue
                    data = m.get('data')
                    if (m.get('format') not in ('text', 'png') or not isinstance(data, str)
                            or not 0 < len(data) <= 6990508 or not data.isascii()):
                        continue
                    await p.other.send(dict(type='clipboard', session=p.file_session, format=m['format'], data=data))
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
                elif kind == 'rtc' and p.other:
                    action = m.get('action')
                    session = m.get('session')
                    if not isinstance(session, str) or len(session) != 32 or any(c not in '0123456789abcdef' for c in session):
                        raise ValueError('Invalid WebRTC session')
                    if action == 'offer' and p.role == 'host':
                        description = m.get('description')
                        if not isinstance(description, str) or not 1 <= len(description) <= 128 * 1024:
                            raise ValueError('Invalid WebRTC offer')
                    elif action == 'answer' and p.role == 'target':
                        description = m.get('description')
                        if not isinstance(description, str) or not 1 <= len(description) <= 128 * 1024:
                            raise ValueError('Invalid WebRTC answer')
                    elif action == 'candidate':
                        candidate = m.get('candidate')
                        if (not isinstance(candidate, dict) or
                                not isinstance(candidate.get('candidate'), str) or
                                not 1 <= len(candidate['candidate']) <= 4096):
                            raise ValueError('Invalid WebRTC candidate')
                    else:
                        raise ValueError('Unsupported WebRTC operation')
                    await p.other.send(m)
                else:
                    # Late frames/input after disconnect are harmless and discarded.
                    if kind not in ('frame', 'input', 'file', 'clipboard'):
                        raise ValueError('Unsupported operation')
        except asyncio.IncompleteReadError as exc:
            if exc.partial:
                self.log_disconnect(p, operation, exc)
        except (OSError, ValueError, TypeError, asyncio.TimeoutError) as exc:
            self.log_disconnect(p, operation, exc)

    @staticmethod
    def log_disconnect(peer, operation, error):
        role = peer.role if peer.role in ('target', 'host') else 'unknown'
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
    parser.add_argument('--port', type=int, default=61000)
    parser.add_argument('--cert', required=True)
    parser.add_argument('--key', required=True)
    args = parser.parse_args()
    if 55000 <= args.port <= 60000:
        parser.error('55000-60000 is reserved for the existing smartphone RemoteControl.')
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(args.cert, args.key)
    keys_path = os.environ.get('PCREMOTE_TARGET_KEYS_FILE')
    keys = {}
    if keys_path:
        with open(keys_path, encoding='utf-8-sig') as source:
            keys = json.load(source)
        if (not isinstance(keys, dict) or len(keys) > 256 or any(
                not isinstance(k, str) or not 1 <= len(k) <= 80 or
                not isinstance(v, str) or len(v) != 64 or any(c not in '0123456789abcdef' for c in v)
                for k, v in keys.items())):
            raise ValueError('Invalid target key hash configuration')
    relay = Relay(os.environ.get('PCREMOTE_PASSWORD', 'jjh1234'), target_keys=keys)
    server = await asyncio.start_server(relay.handle, args.bind, args.port, ssl=context, ssl_handshake_timeout=10)
    print('PCRemoteControl TLS relay listening on port', args.port, flush=True)
    async with server:
        await server.serve_forever()

if __name__ == '__main__':
    asyncio.run(main())
