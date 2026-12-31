from contextlib import ExitStack
import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
from app.mobile import issue,USERS,PREFIX
from app.main import create
from app.relay import Relay
from app.setup import digest

def bearer(token):
    return {'Authorization':'Bearer '+token}

def server(tmp):
    return TestClient(create((Relay(str(tmp/'db')),{digest('legacy'):'operator'},None),
                             mobile_dir=tmp/'phones'))

def test_five_phones(tmp_path):
    with server(tmp_path) as c, ExitStack() as stack:
        assert c.get(PREFIX+'/state',headers=bearer('legacy')).status_code==401
        for user in USERS:
            code=issue(tmp_path/'phones',user)
            session=c.post(PREFIX+'/enroll',headers=bearer(code)).raise_for_status().json()
            assert session['user']==user
            assert c.post(PREFIX+'/enroll',headers=bearer(code)).status_code==401
            auth=bearer(session['access_token'])
            assert c.get('/api/v1/devices',headers=auth).status_code==401
            assert c.get(PREFIX+'/events',headers=auth).status_code==200
            ws=stack.enter_context(c.websocket_connect(PREFIX+'/ws/state',headers=auth))
            assert ws.receive_json()==c.get(PREFIX+'/state',headers=auth).json()

def test_rotate_revoke_and_restart(tmp_path):
    code=issue(tmp_path/'phones','operator')
    with server(tmp_path) as c:
        session=c.post(PREFIX+'/enroll',headers=bearer(code)).json()
    with server(tmp_path) as c:
        assert c.post(PREFIX+'/enroll',headers=bearer(code)).status_code==401
        old=bearer(session['refresh_token'])
        new=c.post(PREFIX+'/refresh',headers=old).raise_for_status().json()
        assert c.post(PREFIX+'/refresh',headers=old).status_code==401
        assert c.get(PREFIX+'/state',headers=bearer(session['access_token'])).status_code==401
        access=bearer(new['access_token'])
        with c.websocket_connect(PREFIX+'/ws/state',headers=access) as ws:
            assert ws.receive_json()['type']=='state'
            issue(tmp_path/'phones','operator',True)
            assert c.get(PREFIX+'/state',headers=access).status_code==401
            with pytest.raises(WebSocketDisconnect):ws.receive_json()
        assert c.post(PREFIX+'/refresh',headers=bearer(new['refresh_token'])).status_code==401

def test_logout(tmp_path):
    with server(tmp_path) as c:
        code=issue(tmp_path/'phones','viewer2')
        data=c.post(PREFIX+'/enroll',headers=bearer(code)).json()
        assert c.post(PREFIX+'/logout',headers=bearer(data['access_token'])).status_code==200
        assert c.post(PREFIX+'/refresh',headers=bearer(data['refresh_token'])).status_code==401
        assert c.post(PREFIX+'/enroll',headers=bearer(code)).status_code==401
