"""Team membership, device ownership, and short-lived email approvals."""
import asyncio
import hashlib
import hmac
import re
import secrets
import sqlite3
import time
from urllib.parse import urlsplit


def canonical(value):
    if not isinstance(value, str) or len(value) > 254 or not re.fullmatch(
            r"[a-zA-Z0-9_+.-]+@[a-zA-Z0-9.-]+\.[A-Za-z]{2,63}", value.strip()):
        raise ValueError("Invalid email")
    return value.strip().lower()


class Access:
    def __init__(self, database, members, origin, mail):
        url = urlsplit(origin)
        if url.scheme != 'https' or not url.hostname or url.username or url.password or url.path or url.query or url.fragment:
            raise ValueError('Expected https://relay.example.com:51000 without a trailing slash')
        self.origin, self.mail = origin, mail
        self.members = {canonical(x) for x in members}
        if not self.members:
            raise ValueError('Empty team allowlist')
        self.db = sqlite3.connect(database, timeout=2)
        self.db.execute('CREATE TABLE IF NOT EXISTS devices (id TEXT PRIMARY KEY, owner TEXT NOT NULL, digest TEXT NOT NULL, name TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 1)')
        self.pending = {}
        self.requests = []

    def check_device(self, identity, email, key):
        if not isinstance(key, str) or not re.fullmatch('[0-9a-f]{64}', key):
            raise ValueError('Invalid device credential')
        digest = hashlib.sha256(key.encode()).hexdigest()
        row = self.db.execute('SELECT owner,digest,enabled FROM devices WHERE id=?', (identity,)).fetchone()
        if row and (not row[2] or row[0] != email or not hmac.compare_digest(row[1], digest)):
            raise ValueError('Device authorization denied')
        return digest, bool(row)

    def register(self, identity, email, digest, name):
        with self.db:
            self.db.execute('INSERT INTO devices (id,owner,digest,name) VALUES (?,?,?,?)',
                            (identity, email, digest, name))

    def approve(self, token, code):
        entry = self.pending.pop(token, None)
        if not entry or entry[0] <= time.monotonic() or entry[1].done():
            return False
        if entry[2] and not hmac.compare_digest(code.encode(), entry[2].encode()):
            entry[1].set_result(False)
            return False
        entry[1].set_result(True)
        return True

    async def verify(self, peer, address):
        now = time.monotonic()
        self.requests = [r for r in self.requests if now - r[0] < 60]
        if (len(self.requests) >= 60 or sum(ip == address for _, ip, _, _ in self.requests) >= 15
                or any(email == peer.email and role == peer.role and now - ts < 30 for ts, _, email, role in self.requests)):
            raise ValueError('인증 요청이 많습니다. 1분 뒤 다시 시도하세요.')
        self.requests.append((now, address, peer.email, peer.role))
        token = secrets.token_urlsafe(32)
        enroll = peer.role == "target"
        request = f"{secrets.randbelow(1000000):06}" if enroll else secrets.token_hex(3).upper()
        future = asyncio.get_running_loop().create_future()
        self.pending[token] = (now + 300, future, request if enroll else None)
        try:
            try:
                await asyncio.wait_for(asyncio.to_thread(self.mail, peer.email, peer.role, peer.name,
                    '' if enroll else request, self.origin + '/verify#' + ('pc-' if enroll else '') + token), 25)
            except Exception:
                raise ValueError('인증 메일 발송 실패 · SMTP 설정을 확인하세요.') from None
            await peer.send({'type': 'email_required', 'request': request})
            # A dropped/cancelled client must not leave a usable approval behind.
            closed = asyncio.create_task(peer.reader.read(1))
            try:
                await asyncio.wait([future, closed], timeout=max(0, now + 300 - time.monotonic()),
                                   return_when=asyncio.FIRST_COMPLETED)
                if closed.done() or not future.done() or not future.result() or peer.writer.is_closing():
                    raise ValueError('번호가 다르거나 인증이 만료되었습니다.')
            finally:
                closed.cancel()
                await asyncio.gather(closed, return_exceptions=True)
        finally:
            self.pending.pop(token, None)
            future.cancel()

    async def http(self, prefix, reader, writer):
        # Only two fixed, bodyless routes. Never place approval secrets in HTTP URLs.
        headers = prefix + await asyncio.wait_for(reader.readuntil(b'\r\n\r\n'), 5)
        if len(headers) > 16384:
            return
        lines = headers.decode('latin1').split('\r\n')
        fields = {}
        for line in lines[1:-2]:
            k, sep, v = line.partition(':')
            if not sep or k.lower() in fields:
                return
            fields[k.lower()] = v.strip()
        if fields.get('host', '').lower() != urlsplit(self.origin).netloc.lower():
            return
        nonce = secrets.token_urlsafe(18)
        status, body = '404 Not Found', 'Not found'
        if lines[0] == 'GET /verify HTTP/1.1':
            status, body = '200 OK', PAGE.replace('NONCE', nonce)
        elif lines[0] == 'POST /approve HTTP/1.1' and fields.get('origin') == self.origin:
            valid = self.approve(fields.get('x-team-approval', ''), fields.get('x-team-code', ''))
            status = '200 OK' if valid else '410 Gone'
            body = '승인 완료. 프로그램으로 돌아가세요.' if valid else '번호가 다르거나 만료된 링크입니다. 앱에서 다시 요청하세요.'
        raw = body.encode()
        writer.write((f'HTTP/1.1 {status}\r\nContent-Type: text/html; charset=utf-8\r\n'
                      f'Content-Length: {len(raw)}\r\nCache-Control: no-store\r\nReferrer-Policy: no-referrer\r\n'
                      f"Content-Security-Policy: default-src 'none'; frame-ancestors 'none'; script-src 'nonce-{nonce}'; style-src 'nonce-{nonce}'; connect-src 'self'; base-uri 'none'\r\n"
                      'X-Content-Type-Options: nosniff\r\nConnection: close\r\n\r\n').encode() + raw)
        await asyncio.wait_for(writer.drain(), 5)


PAGE = """<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>TeamPCRemoteControl 인증</title>
<style nonce="NONCE">body{background:#101923;color:#edf4ff;font:17px/1.65 system-ui;margin:12vh auto;padding:24px;max-width:480px}
small{color:#5adac5} button{background:#6de4cc;color:#08272b;padding:14px 26px;border:0;border-radius:8px;font:bold 16px system-ui}</style>
<small>TeamPCRemoteControl</small><h1>원격 접속 요청 확인</h1>
<p id="guide">본인이 시작한 요청이고 메일의 요청 번호가 앱에 표시된 번호와 같을 때만 승인하세요. 모르는 요청이면 이 창을 닫으세요.</p>
<input id="code" hidden inputmode="numeric" maxlength="6" placeholder="TARGET의 6자리 번호"> <button id="approve">확인하고 승인</button><p id="result"></p>
<script nonce="NONCE">
const enroll=location.hash.startsWith('#pc-'), code=document.getElementById('code');
if(enroll){code.hidden=false;document.getElementById('guide').textContent='등록할 PC의 TARGET 관리 창에 표시된 번호를 입력하세요. 다른 사람이 알려준 번호를 입력하지 마세요.'}
const token=location.hash.slice(enroll?4:1), button=document.getElementById('approve'), result=document.getElementById('result');
history.replaceState(null,'','/verify');
if(!/^[A-Za-z0-9_-]{43}$/.test(token)){button.disabled=true;result.textContent='메일의 원본 링크를 다시 여세요.'}
button.onclick=async()=>{if(enroll&&!/^[0-9]{6}$/.test(code.value)){result.textContent='6자리 번호를 입력하세요.';return}button.disabled=true;try{let r=await fetch('/approve',{method:'POST',headers:{'X-Team-Approval':token,'X-Team-Code':code.value}});
result.textContent=await r.text()}catch{result.textContent='서버 연결 실패. 다시 시도하세요.';button.disabled=false}};
</script></html>"""
