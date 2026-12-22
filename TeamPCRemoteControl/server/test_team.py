import asyncio
import json
import secrets
import struct
import tempfile
import unittest
from pathlib import Path
from relay import Relay, read_message
from team_auth import Access

A = 'alice@example.com'
B = 'bob@example.com'
ORIGIN = 'https://relay.example.com:51000'


class TeamTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.mails = []
        self.db = Path(self.temp.name) / 'team.db'
        self.access = Access(self.db, [A, B], ORIGIN, lambda *args: self.mails.append(args))
        self.relay = Relay(self.access)
        self.server = await asyncio.start_server(self.relay.handle, '127.0.0.1', 0)
        self.port = self.server.sockets[0].getsockname()[1]
        self.writers = []

    async def asyncTearDown(self):
        self.server.close()
        await self.server.wait_closed()
        for writer in self.writers:
            writer.close()
        for _ in range(50):
            if not self.relay.peers:
                break
            await asyncio.sleep(.01)
        self.access.db.close()
        self.temp.cleanup()

    async def open(self):
        r, w = await asyncio.open_connection('127.0.0.1', self.port)
        self.writers.append(w)
        return r, w

    async def http(self, token=None, code='', origin=ORIGIN):
        r,w = await self.open()
        request = 'GET /verify' if token is None else 'POST /approve'
        w.write((request + ' HTTP/1.1\r\nHost: relay.example.com:51000\r\nOrigin: ' + origin +
                 '\r\nX-Team-Approval: ' + (token or '') + '\r\nX-Team-Code: ' + code + '\r\n\r\n').encode())
        return await asyncio.wait_for(r.read(), 3)

    async def send(self, pair, message):
        raw = json.dumps(message).encode()
        pair[1].write(struct.pack('!I',len(raw)) + raw)
        await pair[1].drain()

    async def read(self, pair):
        return await read_message(pair[0], 3)

    async def hello(self,email,role='host',identity=None,**extra):
        pair = await self.open()
        await self.send(pair,dict(type='hello',id=identity or secrets.token_hex(16),name='Desktop',
                                  role=role,email=email,file_transfer='chunks-v1',**extra))
        return pair,await self.read(pair)

    async def approved(self,email,role='host',identity=None,**extra):
        pair, first = await self.hello(email,role,identity,**extra)
        self.assertEqual(first['type'],'email_required',first)
        recipient, _, _, number, link = self.mails[-1]
        self.assertEqual(recipient,email.lower())
        token = link.split('#')[1].removeprefix('pc-')
        code = first['request'] if role=='target' else ''
        self.assertEqual(number, '' if code else first['request'])
        self.assertIn(b'200 OK',await self.http(token,code))
        self.assertIn(b'410 Gone',await self.http(token,code))
        answer = await self.read(pair)
        self.assertEqual(answer['type'],'ok',answer)
        return pair, answer['resume_token']

    async def test_isolation_and_control(self):
        a,b='a'*32,'b'*32
        target,_=await self.approved(A,'target',a,enroll=True,device_key='1'*64)
        other,_=await self.approved(B,'target',b,enroll=True,device_key='2'*64)
        host,_=await self.approved(A.upper())
        bob,_=await self.approved(B)
        for client,own,foreign in [(host,a,b),(bob,b,a)]:
            await self.send(client,dict(type='list'))
            self.assertEqual([t['id'] for t in (await self.read(client))['targets']],[own])
            await self.send(client,dict(type='connect',id=foreign))
            self.assertEqual((await self.read(client))['type'],'error')
        await self.send(host,dict(type='connect',id=a))
        paired=await self.read(host)
        self.assertEqual(paired['type'],'paired')
        self.assertEqual((await self.read(target))['file_session'],paired['file_session'])
        for src,dst,msg in [(host,target,dict(type='input',action='monitors')),
                            (target,host,dict(type='frame',data='sample')),
                            (host,target,dict(type='file',session=paired['file_session'],side='request',action='list',id='1'*32))]:
            await self.send(src,msg)
            self.assertEqual(await self.read(dst),msg)
        self.assertIsNone(self.relay.targets[b].other)

    async def test_device_ownership_and_restart(self):
        identity='e'*32
        key='3'*64
        pair,_=await self.approved(A,'target',identity,enroll=True,device_key=key)
        pair[1].close()
        for _ in range(50):
            if not self.relay.targets: break
            await asyncio.sleep(.01)
        self.access.db.close()
        self.access=self.relay.access=Access(self.db,[A,B],ORIGIN,lambda *a:self.fail('unexpected mail'))
        for owner,secret in [(B,key),(A,'4'*64)]:
            _,answer=await self.hello(owner,'target',identity,enroll=True,device_key=secret)
            self.assertEqual(answer['type'],'error')
        _,answer=await self.hello(A,'target',identity,device_key=key)
        self.assertEqual(answer['type'],'ok')
        self.assertNotIn(key.encode(),self.db.read_bytes())

    async def test_mail_scanner_and_invalid_number(self):
        peer,first=await self.hello(A,'target',enroll=True,device_key='1'*64)
        token=self.mails[-1][-1].split('#pc-')[1]
        self.assertIn(b'200 OK',await self.http())
        self.assertIn(b'404',await self.http(token,origin='https://unrelated.example'))
        self.assertIn(token,self.access.pending)
        self.assertIn(b'410',await self.http(token,'wrong'))
        self.assertEqual((await self.read(peer))['type'],'error')
        self.assertFalse(self.relay.targets)

    async def test_resume_rotation(self):
        identity='f'*32
        client,token=await self.approved(A,identity=identity)
        for owner,ident in [(B,identity),(A,'a'*32)]:
            _,result=await self.hello(owner,identity=ident,resume_token=token)
            self.assertEqual(result['type'],'error')
        _,answer=await self.hello(A,identity=identity,resume_token=token)
        self.assertEqual(answer['type'],'ok')
        self.assertNotEqual(answer['resume_token'],token)
        _,result=await self.hello(A,identity=identity,resume_token=token)
        self.assertEqual(result['type'],'error')

    async def test_no_implicit_enrollment(self):
        for args in [dict(email='outsider@example.com'),dict(email=A,role='target',device_key='1'*64),dict(email=A,role='target',enroll=True)]:
            _,answer=await self.hello(**args)
            self.assertEqual(answer['type'],'error')
        self.assertFalse(self.mails)

    async def test_expiration_and_limit(self):
        pair,_=await self.hello(A)
        token,future=next((key,value[1]) for key,value in self.access.pending.items())
        self.access.pending[token]=(0,future,None)
        self.assertIn(b'410',await self.http(token))
        _,answer=await self.hello(A)
        self.assertEqual(answer['type'],'error')
        self.assertEqual(len(self.mails),1)

if __name__=='__main__':
    unittest.main()
