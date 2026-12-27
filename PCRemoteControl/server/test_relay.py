import asyncio
import json
import struct
import hashlib
import unittest
from unittest.mock import patch
from relay import Relay, read_message, send_auth_email

class MailTests(unittest.TestCase):
    def test_smtp_uses_tls_and_fixed_recipient(self):
        settings = dict(PCREMOTE_SMTP_HOST='smtp.example.com', PCREMOTE_SMTP_USER='sender@example.com', PCREMOTE_SMTP_PASSWORD='test-secret')
        with patch.dict('os.environ', settings, clear=True), patch('relay.smtplib.SMTP') as smtp:
            send_auth_email('012345')
            client = smtp.return_value.__enter__.return_value
            client.starttls.assert_called_once()
            client.login.assert_called_once_with('sender@example.com', 'test-secret')
            message = client.send_message.call_args[0][0]
            self.assertEqual(message['To'], 'forlovesea@gmail.com')
            self.assertIn('012345', message.get_content())
            self.assertLess([call[0] for call in client.mock_calls].index('starttls'), [call[0] for call in client.mock_calls].index('login'))

    def test_missing_smtp_configuration_fails_closed(self):
        with patch.dict('os.environ', {}, clear=True), patch('relay.smtplib.SMTP') as smtp:
            with self.assertRaises(ValueError):
                send_auth_email('012345')
            smtp.assert_not_called()

class RelayTests(unittest.IsolatedAsyncioTestCase):
    async def device(self, role='target', device_id='service-test', key='a' * 64):
        r, w = await asyncio.open_connection('127.0.0.1', self.port)
        self.writers.append(w)
        await self.send(w, dict(type='hello', role=role, id=device_id, name='Console service', media='relay-jpeg', device_key=key))
        return r, w, await read_message(r, 2)

    async def test_device_key_allows_target_without_email_but_not_host(self):
        self.relay.target_keys['service-test'] = hashlib.sha256(('a' * 64).encode()).hexdigest()
        tr, tw, reply = await self.device()
        self.assertEqual(reply['type'], 'ok')
        self.assertEqual(self.codes, [])
        _, _, rejected = await self.device(role='host')
        self.assertEqual(rejected['type'], 'error')
        hr, hw, reply = await self.peer('host')
        self.assertEqual(reply['type'], 'ok')
        self.assertEqual(len(self.codes), 1)
        await self.send(hw, dict(type='connect', id='service-test'))
        self.assertEqual((await read_message(hr))['media'], 'relay-jpeg')
        await read_message(tr)
        message = dict(type='input', action='key', key=65, down=True, monitor='DISPLAY1', desktop_epoch='epoch1')
        await self.send(hw, message)
        self.assertEqual(await read_message(tr), message)

    async def test_device_keys_fail_closed_for_unknown_wrong_and_revoked_keys(self):
        for keys, device_id, key in [
            ({}, 'service-test', 'a' * 64),
            ({'service-test': hashlib.sha256(('a' * 64).encode()).hexdigest()}, 'service-test', 'b' * 64),
            ({'service-test': hashlib.sha256(('a' * 64).encode()).hexdigest()}, 'other', 'a' * 64),
        ]:
            self.relay.target_keys = keys
            r, _, reply = await self.device(device_id=device_id, key=key)
            self.assertEqual(reply['type'], 'error')
            self.assertEqual(await r.read(), b'')
        self.assertEqual(self.relay.targets, {})
        self.assertEqual(self.codes, [])

    async def asyncSetUp(self):
        self.codes = []
        self.relay = Relay('jjh1234', self.codes.append)
        self.server = await asyncio.start_server(self.relay.handle, '127.0.0.1', 0)
        self.port = self.server.sockets[0].getsockname()[1]
        self.writers = []

    async def asyncTearDown(self):
        for w in self.writers:
            w.close()
        await asyncio.gather(*(w.wait_closed() for w in self.writers), return_exceptions=True)
        self.server.close()
        await self.server.wait_closed()
        await asyncio.sleep(0.05)

    async def send(self, w, value):
        data = json.dumps(value).encode()
        w.write(struct.pack('!I', len(data)) + data)
        await w.drain()

    async def peer(self, role, password='jjh1234', id='test', verify=True, reset_limit=True, media=None, file_transfer=None, clipboard=None):
        if reset_limit:
            self.relay.mail_times.clear()
            self.relay.last_mail = float('-inf')
        r, w = await asyncio.open_connection('127.0.0.1', self.port)
        self.writers.append(w)
        await self.send(w, dict(type='hello', role=role, password=password, id=id, name='Test PC', media=media, file_transfer=file_transfer, clipboard=clipboard))
        reply = await read_message(r, 2)
        if verify and reply['type'] == 'email_required':
            await self.send(w, dict(type='verify_email', code=self.codes[-1]))
            reply = await read_message(r, 2)
        return r, w, reply

    async def resume(self, token, role='host', identity='test', password='jjh1234'):
        r, w = await asyncio.open_connection('127.0.0.1', self.port)
        self.writers.append(w)
        await self.send(w, dict(type='hello', role=role, id=identity, name='Test PC',
                               password=password, resume_token=token, reconnect_attempts=3))
        return r, w, await read_message(r, 2)

    async def test_network_loss_resume_repair_and_explicit_end(self):
        tr, tw, _ = await self.peer('target')
        hr, hw, ok = await self.peer('host')
        await self.send(hw, dict(type='connect', id='test'))
        paired = await read_message(hr)
        self.assertEqual(paired['id'], 'test')
        self.assertEqual(paired['reconnect_attempts'], 3)
        await read_message(tr)
        hw.close()
        await hw.wait_closed()
        self.assertEqual((await read_message(tr))['reason'], 'connection_lost')
        mails = len(self.codes)
        hr2, hw2, resumed = await self.resume(ok['resume_token'])
        self.assertEqual(resumed['type'], 'ok')
        self.assertEqual(len(self.codes), mails)
        await self.send(hw2, dict(type='connect', id='test'))
        self.assertEqual((await read_message(hr2))['type'], 'paired')
        await read_message(tr)
        await self.send(hw2, dict(type='disconnect'))
        self.assertEqual((await read_message(tr))['reason'], 'requested')
        self.assertEqual((await read_message(hr2))['reason'], 'requested')

    async def test_resume_bound_to_role_identity_password_and_expiry(self):
        _, _, ok = await self.peer('host')
        token = ok['resume_token']
        for role, identity, password in [('target', 'test', 'jjh1234'), ('host', 'other', 'jjh1234'), ('host', 'test', 'wrong')]:
            _, _, rejected = await self.resume(token, role, identity, password)
            self.assertEqual(rejected['type'], 'error')
        role, identity, expiry, peer = self.relay.resumes[token]
        self.relay.resumes[token] = (role, identity, 0, peer)
        _, _, rejected = await self.resume(token)
        self.assertEqual(rejected['type'], 'error')
        self.assertEqual(len(self.codes), 1)

    async def test_target_resume_replaces_stale_socket_without_duplicate_id(self):
        _, _, ok = await self.peer('target')
        _, _, resumed = await self.resume(ok['resume_token'], role='target')
        self.assertEqual(resumed['type'], 'ok')
        await asyncio.sleep(0.05)
        self.assertIn('test', self.relay.targets)
        self.assertEqual(len(self.codes), 1)

    async def test_resume_survives_lost_ok_response(self):
        _, _, ok = await self.peer('host')
        _, _, resumed = await self.resume(ok['resume_token'])
        self.assertEqual(resumed['resume_token'], ok['resume_token'])
        _, _, again = await self.resume(ok['resume_token'])
        self.assertEqual(again['type'], 'ok')
        self.assertEqual(len(self.codes), 1)

    async def test_pair_uses_lower_peer_retry_limit(self):
        tr, _, _ = await self.peer('target')
        self.relay.targets['test'].reconnect_attempts = 0
        hr, hw, _ = await self.peer('host')
        await self.send(hw, dict(type='connect', id='test'))
        self.assertEqual((await read_message(hr))['reconnect_attempts'], 0)
        self.assertEqual((await read_message(tr))['reconnect_attempts'], 0)

    async def test_capture_shortcuts_are_forwarded_with_epoch(self):
        tr, _, _ = await self.peer('target')
        hr, hw, _ = await self.peer('host')
        await self.send(hw, dict(type='connect', id='test'))
        await read_message(hr)
        await read_message(tr)
        for shortcut in ['screen', 'window', 'save', 'region']:
            command = dict(type='input', action='capture_shortcut', shortcut=shortcut,
                           monitor='DISPLAY1', desktop_epoch='epoch')
            await self.send(hw, command)
            self.assertEqual(await read_message(tr), command)

    async def test_clipboard_bidirectional_and_session_scoped(self):
        caps = dict(file_transfer='chunks-v1', clipboard='text-png-v1')
        tr, tw, _ = await self.peer('target', **caps)
        hr, hw, _ = await self.peer('host', **caps)
        await self.send(hw, dict(type='connect', id='test'))
        pair = await read_message(hr)
        self.assertEqual(pair['clipboard'], 'text-png-v1')
        self.assertEqual((await read_message(tr))['clipboard'], pair['clipboard'])
        for writer, reader, fmt in [(hw, tr, 'text'), (tw, hr, 'png')]:
            packet = dict(type='clipboard', session=pair['file_session'], format=fmt, data='YWJj')
            await self.send(writer, dict(packet, session='0' * 32))
            await self.send(writer, dict(packet, format='file'))
            await self.send(writer, packet)
            self.assertEqual(await read_message(reader), packet)

    async def file_pair(self):
        tr, tw, _ = await self.peer('target', file_transfer='chunks-v1')
        hr, hw, _ = await self.peer('host', file_transfer='chunks-v1')
        await self.send(hw, dict(type='connect', id='test'))
        hp = await read_message(hr)
        tp = await read_message(tr)
        self.assertEqual(hp['file_transfer'], 'chunks-v1')
        self.assertEqual(hp['file_session'], tp['file_session'])
        return tr, tw, hr, hw, hp['file_session']

    async def test_file_requests_and_chunk_responses_forward_inside_pair(self):
        import base64
        tr, tw, hr, hw, session = await self.file_pair()
        request = dict(type='file', side='request', session=session, id='a' * 32,
                       action='upload_chunk', transfer='b' * 32, offset=0,
                       data=base64.b64encode(bytes(range(256)) * 1024).decode())
        await self.send(hw, request)
        self.assertEqual(await read_message(tr), request)
        response = dict(type='file', side='response', session=session, id='a' * 32,
                        ok=True, result=dict(offset=256 * 1024))
        await self.send(tw, response)
        self.assertEqual(await read_message(hr), response)
        await self.send(hw, dict(type='input', action='release'))
        self.assertEqual((await read_message(tr))['action'], 'release')

    async def test_file_feature_requires_both_peers_and_relay_negotiation(self):
        tr, _, _ = await self.peer('target')
        hr, hw, _ = await self.peer('host', file_transfer='chunks-v1')
        await self.send(hw, dict(type='connect', id='test'))
        self.assertIsNone((await read_message(hr))['file_transfer'])
        self.assertIsNone((await read_message(tr))['file_session'])

    async def test_old_file_session_cannot_write_after_repair(self):
        tr, tw, hr, hw, previous = await self.file_pair()
        await self.send(hw, dict(type='disconnect'))
        await read_message(tr)
        await read_message(hr)
        await self.send(hw, dict(type='connect', id='test'))
        current = (await read_message(hr))['file_session']
        await read_message(tr)
        self.assertNotEqual(current, previous)
        await self.send(hw, dict(type='file', side='request', session=previous, id='a' * 32,
                                action='upload_begin', transfer='b' * 32, name='stale.txt', path='', size=0))
        await self.send(hw, dict(type='ping'))
        self.assertEqual((await read_message(hr))['type'], 'pong')
        await self.send(tw, dict(type='ping'))
        self.assertEqual((await read_message(tr))['type'], 'pong')

    async def test_target_cannot_issue_file_requests_to_host(self):
        tr, tw, hr, _, session = await self.file_pair()
        await self.send(tw, dict(type='file', side='request', session=session, id='a' * 32, action='list', path='', offset=0))
        self.assertEqual((await read_message(hr))['type'], 'ended')
        self.assertEqual(await tr.read(), b'')

    async def test_oversized_file_packet_rejected(self):
        tr, _, hr, hw, session = await self.file_pair()
        await self.send(hw, dict(type='file', side='request', session=session, id='a' * 32,
                                action='upload_chunk', transfer='b' * 32, offset=0, data='x' * (384 * 1024)))
        self.assertEqual((await read_message(tr))['type'], 'ended')
        self.assertEqual(await hr.read(), b'')

    async def test_password_failure_sends_no_mail(self):
        _, _, reply = await self.peer('host', 'wrong')
        self.assertEqual(reply['type'], 'error')
        self.assertEqual(self.codes, [])

    async def test_email_required_before_target_registration(self):
        r, w, reply = await self.peer('target', verify=False)
        self.assertEqual(reply['email'], 'forlovesea@gmail.com')
        self.assertEqual(self.relay.targets, {})
        await self.send(w, dict(type='verify_email', code=self.codes[-1]))
        self.assertEqual((await read_message(r))['type'], 'ok')
        self.assertIn('test', self.relay.targets)

    async def test_wrong_code_and_pre_auth_operations_are_rejected(self):
        for message in [dict(type='verify_email', code='invalid'), dict(type='list'), dict(type='connect', id='test')]:
            r, w, _ = await self.peer('host', verify=False)
            await self.send(w, message)
            self.assertEqual((await read_message(r))['type'], 'error')
            self.assertEqual(await r.read(), b'')

    async def test_code_cannot_be_reused_on_another_connection(self):
        await self.peer('host')
        old_code = self.codes[-1]
        with patch('relay.secrets.randbelow', return_value=(int(old_code) + 1) % 1000000):
            r, w, _ = await self.peer('host', verify=False)
        await self.send(w, dict(type='verify_email', code=old_code))
        self.assertEqual((await read_message(r))['type'], 'error')

    async def test_expired_code_closes_connection(self):
        with patch('relay.AUTH_SECONDS', 0.05):
            r, _, _ = await self.peer('target', verify=False)
            self.assertEqual(await asyncio.wait_for(r.read(), 2), b'')
        self.assertEqual(self.relay.targets, {})

    async def test_mail_rate_limit(self):
        await self.peer('host')
        _, _, reply = await self.peer('host', reset_limit=False)
        self.assertEqual(reply['type'], 'error')
        self.assertEqual(len(self.codes), 1)

    async def test_mail_failure_denies_connection(self):
        def fail(code):
            raise OSError('SMTP unavailable')
        self.relay.mail_sender = fail
        _, _, reply = await self.peer('target')
        self.assertEqual(reply['type'], 'error')
        self.assertEqual(self.relay.targets, {})

    async def test_authentication_and_duplicate_id(self):
        _, _, reply = await self.peer('host', 'wrong')
        self.assertEqual(reply['type'], 'error')
        _, _, reply = await self.peer('target')
        self.assertEqual(reply['type'], 'ok')
        _, _, reply = await self.peer('target')
        self.assertEqual(reply['type'], 'error')

    async def test_pair_frames_input_busy_and_disconnect(self):
        tr, tw, _ = await self.peer('target')
        hr, hw, _ = await self.peer('host')
        r2, w2, _ = await self.peer('host')
        await self.send(hw, dict(type='list'))
        self.assertEqual((await read_message(hr))['targets'][0]['state'], 'ready')
        await self.send(hw, dict(type='connect', id='test'))
        self.assertEqual((await read_message(hr))['type'], 'paired')
        self.assertEqual((await read_message(tr))['type'], 'paired')
        await self.send(w2, dict(type='connect', id='test'))
        self.assertEqual((await read_message(r2))['type'], 'error')
        frame = dict(type='frame', data='AQID')
        await self.send(tw, frame)
        self.assertEqual(await read_message(hr), frame)
        command = dict(type='input', action='key', key=65, down=True)
        await self.send(hw, command)
        self.assertEqual(await read_message(tr), command)
        await self.send(hw, dict(type='disconnect'))
        self.assertEqual((await read_message(tr))['type'], 'ended')
        self.assertEqual((await read_message(hr))['type'], 'ended')
        await self.send(tw, dict(type='ping'))
        self.assertEqual((await read_message(tr))['type'], 'pong')
        await self.send(hw, dict(type='list'))
        self.assertEqual((await read_message(hr))['targets'][0]['state'], 'ready')

    async def test_monitor_selection_uses_existing_relay_messages(self):
        tr, tw, _ = await self.peer('target')
        hr, hw, _ = await self.peer('host')
        await self.send(hw, dict(type='connect', id='test'))
        await read_message(hr)
        await read_message(tr)
        for command in [dict(type='input', action='monitors'),
                        dict(type='input', action='select_monitor', monitor='DISPLAY2'),
                        dict(type='input', action='mouse', monitor='DISPLAY2', x=0.5, y=0.5)]:
            await self.send(hw, command)
            self.assertEqual(await read_message(tr), command)
        catalog = dict(type='frame', monitors=[dict(Id='DISPLAY2', X=-1920, Y=0,
                       Width=1920, Height=1080, Primary=False)],
                       selected_monitor='DISPLAY2', restart_media=True)
        await self.send(tw, catalog)
        self.assertEqual(await read_message(hr), catalog)

    async def test_target_socket_close_removes_listing(self):
        _, tw, _ = await self.peer('target')
        hr, hw, _ = await self.peer('host')
        tw.close()
        await tw.wait_closed()
        await asyncio.sleep(0.05)
        await self.send(hw, dict(type='list'))
        self.assertEqual((await read_message(hr))['targets'], [])

    async def test_media_negotiation_requires_both_peers(self):
        for target_media, host_media, expected in [
            ('webrtc-v1', 'relay-jpeg', 'relay-jpeg'),
            ('relay-jpeg', 'webrtc-v1', 'relay-jpeg'),
            ('relay-jpeg', 'relay-jpeg', 'relay-jpeg'),
            (None, 'webrtc-v1', 'relay-jpeg'),
            ('webrtc-v1', None, 'relay-jpeg'),
            ('webrtc-v1', 'webrtc-v1', 'webrtc-v1'),
        ]:
            target_id = str(len(self.writers))
            tr, tw, _ = await self.peer('target', id=target_id, media=target_media)
            hr, hw, _ = await self.peer('host', media=host_media)
            await self.send(hw, dict(type='connect', id=target_id))
            self.assertEqual((await read_message(hr))['media'], expected)
            self.assertEqual((await read_message(tr))['media'], expected)
            await self.send(hw, dict(type='disconnect'))
            await read_message(hr)
            await read_message(tr)

    async def test_webrtc_signaling_is_forwarded_only_between_paired_roles(self):
        tr, tw, _ = await self.peer('target')
        hr, hw, _ = await self.peer('host')
        await self.send(hw, dict(type='connect', id='test'))
        await read_message(hr)
        await read_message(tr)
        session = '0123456789abcdef0123456789abcdef'
        offer = dict(type='rtc', action='offer', session=session, description='offer sdp')
        await self.send(hw, offer)
        self.assertEqual(await read_message(tr), offer)
        answer = dict(type='rtc', action='answer', session=session, description='answer sdp')
        await self.send(tw, answer)
        self.assertEqual(await read_message(hr), answer)
        candidate = dict(type='rtc', action='candidate', session=session,
                         candidate=dict(candidate='candidate:1 1 UDP 1 192.0.2.1 5000 typ host',
                                        sdpMid='video', sdpMLineIndex=0))
        await self.send(tw, candidate)
        self.assertEqual(await read_message(hr), candidate)

    async def test_invalid_webrtc_signal_logs_reason_without_payload(self):
        tr, tw, _ = await self.peer('target')
        hr, hw, _ = await self.peer('host')
        await self.send(hw, dict(type='connect', id='test'))
        await read_message(hr)
        await read_message(tr)

        with patch('builtins.print') as log:
            await self.send(hw, dict(
                type='rtc', action='offer', session='invalid',
                description='private test description'
            ))
            self.assertEqual(await asyncio.wait_for(hr.read(), 2), b'')
            await asyncio.sleep(0.05)

        output = ' '.join(str(call.args[0]) for call in log.call_args_list)
        self.assertIn('role=host operation=rtc error=ValueError: Invalid WebRTC session', output)
        self.assertNotIn('private test description', output)

    async def test_webrtc_offer_from_target_is_rejected(self):
        tr, tw, _ = await self.peer('target')
        await self.send(tw, dict(type='rtc', action='offer',
                                 session='0123456789abcdef0123456789abcdef',
                                 description='offer sdp'))
        self.assertEqual(await asyncio.wait_for(tr.read(), 2), b'')

    async def test_capture_error_and_large_frame_recovery(self):
        import base64
        tr, tw, _ = await self.peer('target')
        hr, hw, _ = await self.peer('host')
        await self.send(hw, dict(type='connect', id='test'))
        await read_message(hr)
        await read_message(tr)
        failure = dict(type='frame', data='', capture_error='Desktop is locked')
        await self.send(tw, failure)
        self.assertEqual(await read_message(hr), failure)
        # Exercise a payload larger than the stream reader buffer and subsequent recovery.
        frame = dict(type='frame', data=base64.b64encode(bytes(range(256)) * 2048).decode(), nearly_black=False)
        await self.send(tw, frame)
        self.assertEqual(await read_message(hr), frame)
        await self.send(hw, dict(type='input', action='release'))
        self.assertEqual((await read_message(tr))['action'], 'release')
        await self.send(hw, dict(type='ping'))
        self.assertEqual((await read_message(hr))['type'], 'pong')

    async def test_invalid_length_is_closed(self):
        r, w, _ = await self.peer('host')
        w.write(struct.pack('!I', 9 * 1024 * 1024))
        await w.drain()
        self.assertEqual(await asyncio.wait_for(r.read(), 2), b'')

if __name__ == '__main__':
    unittest.main()
