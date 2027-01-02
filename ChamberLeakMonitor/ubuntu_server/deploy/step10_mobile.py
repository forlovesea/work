"""One-time loopback-only upgrade from the initial Chamber Relay release."""
import argparse
import hashlib
import http.client
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time

APP = Path('/opt/chamber-relay/ubuntu_server/app')
ENV = Path('/etc/chamber-relay/relay.env')
SOURCE = Path(__file__).resolve().parents[1] / 'app'
BACKUPS = Path('/var/backups/chamber-relay')
SETTING = b'MOBILE_DIR=/var/lib/chamber-relay/mobile'
OLD = 'a790799dea1d8761055de0b5a7e3af5ae2bbce158127b2ee8a3b35592b3133d3'
PREVIOUS_MOBILE = '9b91044be6f27576c4dbfecb01256fc3cb66d43e9a837bad778c5caf2bede673'  # Windows-only guest hooks require no upgrade on Ubuntu.
NEW = {'main.py': '5263ec8029eaf3be30bbf3b3c253660cf3393ec1e81ee2781378701303eb4c9a',
       'mobile.py': '4e9c09568bfc341b14ebf043028f263886d6d187e01b6f77bb912cfd5bc3dfc8'}


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def checksum(data):
    return hashlib.sha256(data.replace(b'\r\n', b'\n')).hexdigest()


def atomic(path, data, mode):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        temp = Path(f.name)
        try:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
            os.chmod(temp, mode)
        except BaseException:
            f.close()
            temp.unlink()
            raise
    try:
        os.replace(temp, path)
    finally:
        if temp.exists():
            temp.unlink()


def request(path):
    conn = http.client.HTTPConnection('127.0.0.1', 8765, timeout=2)
    try:
        conn.request('GET', path)
        res = conn.getresponse()
        return res.status, res.read()
    finally:
        conn.close()


def verify(enabled):
    status, body = request('/readyz')
    require(status == 200 and json.loads(body).get('ok') is True, 'Relay /readyz not ready')
    require(request('/api/v1/devices')[0] == 401, 'Legacy auth check failed')
    expected = 401 if enabled else 404
    for endpoint in ('state', 'events'):
        require(request('/mobile/v1/'+endpoint)[0] == expected, 'Mobile route check failed')
    print('Ready 200; legacy 401; mobile anonymous', expected, flush=True)


def restart(enabled):
    subprocess.run(['/usr/bin/systemctl','restart','chamber-relay.service'],check=True,timeout=60)
    for _ in range(30):
        time.sleep(1)
        try:
            verify(enabled)
            return
        except (OSError, http.client.HTTPException, ValueError, RuntimeError):
            pass
    raise RuntimeError('Relay readiness/authentication checks failed after restart')


def deploy(app, env, source, backups, apply=False):
    data = {name:(source/name).read_bytes() for name in NEW}
    for name, content in data.items():
        require(checksum(content) == NEW[name], 'Unexpected source version: '+name)
    main = app/'main.py'
    mobile = app/'mobile.py'
    require(not any(p.is_symlink() for p in (main,mobile,env)), 'Unexpected symlink')
    original = main.read_bytes()
    settings = env.read_bytes()
    lines = [line.strip() for line in settings.splitlines()]
    if checksum(original)==NEW['main.py'] and mobile.exists() and checksum(mobile.read_bytes()) in (NEW['mobile.py'],PREVIOUS_MOBILE,'80cce93d49a2419a96a76fed2dadca31f3e0924cb0b7d27d94cc7ab71704adde','efda62a5b05d1dd4dbefb8643e348d1f7b4f8d84169277ccb39c4a22db3aee1c') and SETTING in lines:
        verify(True)
        print('Already installed; no changes')
        return
    require(checksum(original)==OLD and not mobile.exists(), 'Different installation detected; stopped')
    require(not any(line.startswith(b'MOBILE_DIR') for line in lines), 'MOBILE_DIR already configured')
    for key in (b'CONTROL', b'REMOTE_ON'):
        require([line for line in lines if line.startswith(key+b'=')]==[key+b'=no'],
                'Expected disabled power control')
    verify(False)
    print('Source and installed version match. Only chamber-relay will restart.')
    if not apply:
        print('CHECK PASS (no changes)')
        return
    backups.mkdir(mode=0o700, parents=True, exist_ok=True)
    backup = Path(tempfile.mkdtemp(prefix='before-mobile-', dir=backups))
    atomic(backup/'main.py', original, 0o600)
    atomic(backup/'relay.env', settings, 0o600)
    print('Protected backup:', backup, flush=True)
    try:
        atomic(mobile, data['mobile.py'], 0o644)
        atomic(main, data['main.py'], 0o644)
        atomic(env, settings+b'\n'+SETTING+b'\n', 0o600)
        restart(True)
    except BaseException:
        print('Update failed; restoring original Relay files', flush=True)
        atomic(main, original, 0o644)
        atomic(env, settings, 0o600)
        if mobile.exists():
            mobile.unlink()
        restart(False)
        print('Rollback verified', flush=True)
        raise
    print('STEP 10 MOBILE LOCAL PASS')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply',action='store_true')
    args=parser.parse_args()
    require(os.geteuid()==0,'Use sudo')
    import fcntl
    with open('/run/chamber-mobile-upgrade.lock','a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        deploy(APP,ENV,SOURCE,BACKUPS,args.apply)
