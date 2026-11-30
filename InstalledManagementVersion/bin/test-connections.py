"""Exercise real parallel PHP processes against isolated databases; no production data."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
import os
import runpy
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.error

root = Path(__file__).resolve().parents[1]
Client = runpy.run_path(str(root / 'bin/test-contact-privacy.py'))['Client']
php = Path(sys.argv[1]).resolve()
with tempfile.TemporaryDirectory(prefix='connections-') as temporary:
    work = Path(temporary)
    for folder in ['public', 'lib']:
        shutil.copytree(root / folder, work / folder)
    (work / 'data').mkdir()
    servers, logs, bases = [], [], []
    try:
        for index in range(4):
            with socket.socket() as listener:
                listener.bind(('127.0.0.1', 0))
                port = listener.getsockname()[1]
            flags = [str(php)]
            if os.name == 'nt':
                flags += ['-d', 'extension_dir=' + str(php.parent / 'ext'), '-d', 'extension=pdo_sqlite']
            flags += ['-d', 'session.save_path=' + str(work), '-S', f'127.0.0.1:{port}', '-t', str(work / 'public')]
            log = (work / f'server-{index}.log').open('w+')
            logs.append(log)
            servers.append(subprocess.Popen(flags, stdout=log, stderr=log))
            bases.append(f'http://127.0.0.1:{port}')
        for base in bases:
            for attempt in range(50):
                try:
                    Client(base).call('api.php?action=session')
                    break
                except urllib.error.URLError:
                    time.sleep(.1)
        admin = Client(bases[0])
        assert admin.login('jjh1234')['can_manage_connections'] is True
        restricted = Client(bases[1])
        assert restricted.login('pantech')['can_manage_connections'] is False
        restricted.call('api.php?action=connections', expected=403)
        restricted.call(payload={'action': 'block_ip', 'ip': '192.0.2.1', 'blocked': True}, expected=403)
        admin.call(payload={'action': 'block_ip', 'ip': '127.0.0.1', 'blocked': True}, expected=422)
        original_csrf = admin.csrf
        admin.csrf = ''
        admin.call(payload={'action': 'block_ip', 'ip': '192.0.2.1', 'blocked': True}, expected=403)
        admin.csrf = original_csrf
        with closing(sqlite3.connect(work / 'data/connections.sqlite')) as db, db:
            db.execute('INSERT INTO connections VALUES (?, ?, ?, ?, ?, ?)',
                       ('a' * 48, '192.0.2.1', 0, int(time.time()), int(time.time()), int(time.time()) + 1000))
        admin.call(payload={'action': 'block_ip', 'ip': '192.0.2.1', 'blocked': True})
        blocked = admin.call('api.php?action=connections')
        assert blocked['blocked_ips'][0]['ip'] == '192.0.2.1'
        assert all(row['ip'] != '192.0.2.1' for row in blocked['connections'])
        admin.call(payload={'action': 'block_ip', 'ip': '192.0.2.1', 'blocked': False})
        # Two independent workers edit the same revision; exactly one may win.
        record = dict(visit_date='2026-12-01', device_name='Door LCD', existing_version='1', upgrade_version='2', rack_count=1, module_counts=[1])
        record_id = admin.call(payload=record, expected=201)['record_id']
        revision = int(admin.call()['records'][0]['revision'])
        def edit(client):
            try:
                client.call(payload=dict(record, action='update_record', id=record_id, revision=revision, upgrade_version='3'))
                return 200
            except AssertionError as error:
                assert error.args[0][0] == 409, error
                return 409
        with ThreadPoolExecutor(2) as pool:
            assert sorted(pool.map(edit, [admin, restricted])) == [200, 409]
        admin.call(payload=dict(record, action='update_record', id=record_id, revision=None), expected=409)
        assert admin.call()['records'][0]['upgrade_version'] == '3'
        # Parallel inserts all survive with unique IDs.
        with ThreadPoolExecutor(2) as pool:
            ids = list(pool.map(lambda client: client.call(payload=record, expected=201)['record_id'], [admin, restricted]))
        assert len(set(ids)) == 2
        # More simultaneous admissions than the limit must never overbook.
        clients = [Client(bases[index % 4]) for index in range(34)]
        def login(client):
            try:
                client.login('pantech')
                return True
            except AssertionError as error:
                assert error.args[0][0] == 429, error
                return False
        with ThreadPoolExecutor(12) as pool:
            admitted = list(pool.map(login, clients))
        overview = admin.call('api.php?action=connections')
        assert overview['login_count'] == 30 and overview['active_count'] == 20
        assert sum(admitted) == 28
        active_before = {row['id']: row['last_active'] for row in overview['connections']}
        admin.call('api.php?action=session')
        assert active_before == {row['id']: row['last_active'] for row in admin.call('api.php?action=connections')['connections']}
        # An idle admitted session cannot perform work until an activity slot opens.
        waiting_id = next(row['id'] for row in overview['connections'] if not row['active'])
        registry = work / 'data/connections.sqlite'
        def session_id(client):
            for handler in client.opener.handlers:
                if hasattr(handler, 'cookiejar'):
                    cookie = next(iter(handler.cookiejar))
                    return (work / ('sess_' + cookie.value)).read_text()
        waiting = next(client for client, ok in zip(clients, admitted) if ok and waiting_id in session_id(client))
        waiting.call(payload=record, expected=429)
        with closing(sqlite3.connect(registry)) as db, db:
            db.execute('UPDATE connections SET last_active = ? WHERE id = (SELECT id FROM connections WHERE last_active > 0 LIMIT 1)', (int(time.time()) - 301,))
        waiting.call(payload=record, expected=201)
        assert admin.call('api.php?action=connections')['active_count'] == 20
        # Revocation persists across workers and frees the login slot.
        admin.call(payload={'action': 'disconnect_session', 'id': waiting_id})
        waiting.call(payload=record, expected=401)
        assert waiting.call('api.php?action=session')['authenticated'] is False
        assert admin.call('api.php?action=connections')['login_count'] == 29
        waiting.login('pantech')
        # Simulate a remotely blocked address in the isolated registry (self-block is guarded).
        with closing(sqlite3.connect(registry)) as db, db:
            db.execute('INSERT INTO blocked_ips VALUES (?, ?)', ('127.0.0.1', int(time.time())))
        waiting.call(payload={'action': 'login', 'password': 'pantech'}, expected=403)
        waiting.call('api.php?action=session', expected=403)
        waiting.call('index.php', expected=403, json_response=False)
        waiting.call('approve-contacts.php', expected=403, json_response=False)
        print('PASS: parallel login 30/activity 20, idle admission, admin permissions, block/unblock, revocation, parallel edits/inserts')
    finally:
        for server in servers:
            server.terminate()
            server.wait(timeout=10)
        for log in logs:
            log.close()
