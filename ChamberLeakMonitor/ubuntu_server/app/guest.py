"""Volatile, control-enabled sessions for a shared LAN QR or one-use Relay invitation. Owned by the TLS loop."""
import secrets
import time
from fastapi import HTTPException
from .setup import digest
from .mobile import ACCESS


class Guests:
    def __init__(self):
        self.code=secrets.token_urlsafe(24)
        self.generation=secrets.token_hex(16)
        self.rows={}

    def matches(self,header):
        return secrets.compare_digest(header.encode(),('Bearer '+self.code).encode())

    def access(self,header):
        if not header.startswith('Bearer '):return False
        row=self.rows.get(digest(header[7:]))
        return bool(row and row[0]>time.time())

    def tag(self,header):
        return self.rows[digest(header[7:])][3]

    def logout(self,header):
        self.rows.pop(digest(header[7:]),None)

    def grant(self,header,enroll):
        now=int(time.time())
        self.rows={k:r for k,r in self.rows.items() if r[2]>now}
        if enroll:
            if not self.matches(header):return None
            if len(self.rows)>=256:raise HTTPException(429)
            until=now+86400
            tag=secrets.token_hex(6)
        else:
            if not header.startswith('Bearer '):return None
            value=digest(header[7:])
            key=next((k for k,r in self.rows.items() if r[1]==value),None)
            if not key:return None
            until,tag=self.rows.pop(key)[2:]
        access,refresh=secrets.token_urlsafe(32),secrets.token_urlsafe(32)
        expiry=min(now+ACCESS,until)
        self.rows[digest(access)]=(expiry,digest(refresh),until,tag)
        return dict(user='guest',access_token=access,refresh_token=refresh,
                    expires_in=expiry-now,refresh_until=until)


class Invitations(Guests):
    def __init__(self):
        super().__init__()
        self.pending={}

    def issue(self):
        now=time.monotonic()
        self.pending={k:t for k,t in self.pending.items() if t>now}
        if len(self.pending)>=256:raise ValueError()
        code=secrets.token_urlsafe(24)
        self.pending[digest('Bearer '+code)]=now+600
        return code

    def matches(self,header):
        return self.pending.pop(digest(header),0)>time.monotonic()
