"""Short-lived access, with revocable persistent registration for field users."""
import re
import argparse
import asyncio
import json
import os
import secrets
import time
from contextlib import suppress
from pathlib import Path

from fastapi import Header, HTTPException, WebSocket, WebSocketDisconnect

from .setup import digest

USERS = ('operator', 'viewer2', 'viewer3', 'viewer4', 'viewer5')
PREFIX = '/mobile/v1'
ACCESS = 900
REFRESH = 30 * 86400


FOREVER=253402300799


def issue(directory, user, revoke=False, *, personal=None, name=None):
    if user not in USERS:
        raise ValueError('Unknown user')
    directory.mkdir(mode=0o700, exist_ok=True)
    if personal is not None:
        if not isinstance(personal,str) or not re.fullmatch('[A-Za-z0-9_-]{32}',personal) or not isinstance(name,str) or not re.fullmatch('[A-Za-z0-9_.-]{1,32}',name):
            raise ValueError('Invalid personal registration')
        try:
            existing=json.loads((directory/user).read_text())
        except FileNotFoundError:
            existing={}
        if existing.get('personal') and existing.get('enrollment')==digest(personal) and existing.get('name')==name:
            return personal
    code = personal or secrets.token_urlsafe(24)
    record = dict(epoch=secrets.token_hex(16), until=int(time.time())+600,
                  enrollment=None if revoke else digest(code))
    if personal:record.update(personal=True,name=name,until=FOREVER)
    path = directory / user
    temp = directory / (user + '.' + secrets.token_hex(8))
    with os.fdopen(os.open(temp, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), 'w') as f:
        json.dump(record, f)
    os.replace(temp, path)
    return None if revoke else code


class Sessions:
    def __init__(self, directory, store):
        self.directory = directory
        self.store = store
        self.lock = asyncio.Lock()
        self.field=False
        self.rows = {}
        self.guests = None  # enabled only by the local Windows TLS gateway

    def registration(self, user):
        try:
            return json.loads((self.directory / user).read_text())
        except (OSError, ValueError):
            return {}

    def identify(self, header, kind='access'):
        if not header.startswith('Bearer ') or not 20 < len(header) < 128:
            raise HTTPException(401)
        if kind=='access' and self.guests and self.guests.access(header):return 'guest'
        value = digest(header[7:])
        now = time.time()
        for user in USERS:
            row = self.rows.get(user, {})
            if (row.get(kind) == value and row[kind+'_until'] > now and
                    self.registration(user).get('epoch') == row['epoch']):
                return user
        raise HTTPException(401)

    async def grant(self, header, enroll):
        async with self.lock:
            if self.guests:
                result=self.guests.grant(header,enroll)
                if result:return result
            now = int(time.time())
            if enroll:
                if not header.startswith('Bearer ') or not 20 < len(header) < 128:
                    raise HTTPException(401)
                code = digest(header[7:])
                for user in USERS:
                    reg = self.registration(user)
                    if reg.get('enrollment') == code and reg['until'] > now and (
                            reg.get('personal') or self.rows.get(user, {}).get('epoch') != reg['epoch']):
                        break
                else:
                    raise HTTPException(401)
                epoch, expiry = reg['epoch'], now+REFRESH
            else:
                user = self.identify(header, 'refresh')
                prev = self.rows[user]
                epoch, expiry = prev['epoch'], prev['refresh_until']
            access, refresh = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
            persistent=self.field or self.registration(user).get('personal')
            if persistent:
                expiry=FOREVER
                # Retain the device credential if the response is lost during sleep.
                if not enroll:refresh=header[7:]
            row = dict(epoch=epoch, access=digest(access), refresh=digest(refresh),
                       access_until=min(now+ACCESS, expiry), refresh_until=expiry)
            extra={}
            if persistent:
                if self.field:
                    old={} if enroll else prev
                    row['binding']=old.get('binding') or secrets.token_hex(16)
                    if old.get('fcm'):
                        row.update(fcm=old['fcm'],push_since=old['push_since'])
                    extra['binding']=row['binding']
                monitor=secrets.token_urlsafe(32)
                row.update(monitor=digest(monitor),monitor_until=expiry)
                extra.update(monitor_token=monitor,server_ms=int(time.time()*1000))
            await self.store.save(('mobile', user, row))
            self.rows[user] = row
            return dict(user=user, access_token=access, refresh_token=refresh,
                        expires_in=row['access_until']-now, refresh_until=expiry,**extra)


def mount(app):
    def sessions():
        obj = getattr(app.state, 'mobile', None)
        if obj is None:
            raise HTTPException(404)
        obj.field=hasattr(app.state,'invite')
        return obj

    def observe(header):
        if header.startswith('Monitor '):
            return sessions().identify('Bearer '+header[8:],'monitor')
        return sessions().identify(header)

    @app.post(PREFIX+'/enroll')
    async def enroll(authorization: str = Header('')):
        return await grant(authorization,True)

    @app.post(PREFIX+'/refresh')
    async def refresh(authorization: str = Header(''),push:bool=False,token:str=Header('',alias='X-Chamber-FCM')):
        if not push:return await grant(authorization,False)
        if not getattr(app.state,'fcm',None):raise HTTPException(503)
        if not re.fullmatch('[a-zA-Z0-9_:.-]{20,2048}',token):raise HTTPException(422)
        obj=sessions()
        async with obj.lock:
            user=obj.identify(authorization,'refresh')
            row=dict(obj.rows[user])
            if not row.get('binding'):raise HTTPException(403)
            if row.get('fcm')!=token:
                row.update(fcm=token,push_since=time.time())
                await obj.store.save(('mobile',user,row))
                obj.rows[user]=row
            return {'ok':True}

    async def grant(header,enroll):
        result=await sessions().grant(header,enroll)
        if result.get('binding') and getattr(app.state,'fcm',None):
            result['fcm']=app.state.fcm
        return result

    @app.post(PREFIX+'/logout')
    async def logout(authorization: str = Header('')):
        obj = sessions()
        async with obj.lock:
            user = obj.identify(authorization)
            if user=='guest':
                obj.guests.logout(authorization)
                return {'ok':True}
            row = dict(epoch=obj.rows[user]['epoch'])
            await obj.store.save(('mobile', user, row))
            obj.rows[user] = row
        return {'ok': True}

    @app.get(PREFIX+'/state')
    async def snapshot(authorization: str = Header('')):
        sessions().identify(authorization)
        return app.state.relay.snapshot()

    @app.get(PREFIX+'/events')
    async def events(authorization: str = Header('')):
        observe(authorization)
        rows = sorted(app.state.relay.events.values(), key=lambda e:e['ts'], reverse=True)
        return dict(v=1, items=rows[:100])

    @app.websocket(PREFIX+'/ws/state')
    async def stream(ws: WebSocket):
        auth = ws.headers.get('authorization', '')
        relay = app.state.relay
        q = asyncio.Queue(64)
        reader = None
        try:
            observe(auth)
            if len(relay.listeners) >= 20:
                return await ws.close(code=1013)
            relay.listeners.add(q)
            q.put_nowait(relay.snapshot())
            await ws.accept()
            reader = asyncio.create_task(ws.receive())
            while True:
                if reader.done():
                    if reader.result()['type'] != 'websocket.disconnect':
                        await ws.close(code=1008)
                    return
                observe(auth)
                try:
                    msg = await asyncio.wait_for(q.get(), 2)
                except asyncio.TimeoutError:
                    continue
                if msg is None:
                    return await ws.close(code=1013)
                observe(auth)
                if msg['type'] in ('state','incident','heartbeat'):
                    await asyncio.wait_for(ws.send_json(msg), 3)
        except HTTPException:
            with suppress(WebSocketDisconnect, OSError, RuntimeError):
                await ws.close(code=1008)
        except (asyncio.TimeoutError, WebSocketDisconnect, OSError):
            pass
        finally:
            relay.listeners.discard(q)
            if reader is not None:
                reader.cancel()
                await asyncio.gather(reader,return_exceptions=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('user', choices=USERS)
    parser.add_argument('--revoke', action='store_true')
    args = parser.parse_args()
    print(issue(Path(os.environ['MOBILE_DIR']), args.user, args.revoke) or 'Revoked')
