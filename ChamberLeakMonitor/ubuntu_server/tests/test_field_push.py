import asyncio
import json
import time
from types import SimpleNamespace
from fastapi.testclient import TestClient
from app.field_gateway import gateway,initialize
from app.field_push import deliver,options
from app.mobile import USERS,issue
from app.relay import utc,uid


def test_config(tmp_path):
    info={'project_info':dict(project_id='demo',project_number='123'),
          'client':[dict(client_info=dict(android_client_info=dict(package_name='kr.chamber.monitor'),
                        mobilesdk_app_id='app'),api_key=[dict(current_key='key')])]}
    (tmp_path/'google-services.json').write_text(json.dumps(info))
    (tmp_path/'service-account.json').write_text(json.dumps(dict(project_id='demo',type='service_account',private_key='secret')))
    assert options(tmp_path)==dict(project='demo',sender='123',app='app',key='key')


def test_push(tmp_path):
    initialize(tmp_path)
    app=gateway(tmp_path)
    def auth(token):return {'Authorization':'Bearer '+token}
    with TestClient(app) as c:
        app.state.fcm={'project':'demo'}
        tokens=[]
        for i,u in enumerate(USERS):
            code=issue(tmp_path/'phones',u)
            grant=c.post('/mobile/v1/enroll',headers=auth(code)).json()
            assert grant['fcm']==app.state.fcm
            token='testFCM_'+str(i)*30
            def register(value):
                return c.post('/mobile/v1/refresh?push=true',headers={**auth(value),'X-Chamber-FCM':token})
            assert register(grant['access_token']).status_code==401
            assert register(grant['refresh_token']).json()=={'ok':True}
            new=c.post('/mobile/v1/refresh',headers=auth(grant['refresh_token'])).json()
            assert new['binding']==grant['binding']
            tokens.append(new)
        sessions=app.state.mobile
        class Memory:
            async def save(self,*rows):pass
        event=dict(type='LEAK_DETECTED',event_id=uid(),sensor_id='S1',ts=utc())
        relay=SimpleNamespace(events={event['event_id']:event},deliveries={},store=Memory())
        sent=[]
        retry={}
        def send(token,data):
            if token.endswith('0') and not retry:raise OSError()
            sent.append((token,data))
        def run():asyncio.run(deliver(relay,sessions,send,retry))
        run()
        assert len(sent)==4 and len(retry)==1
        key=next(iter(retry))
        retry[key]=(0,1)
        run()
        run()
        assert len(sent)==5 and {s[1]['binding'] for s in sent}=={t['binding'] for t in tokens}
        assert c.post('/mobile/v1/logout',headers=auth(tokens[0]['access_token'])).status_code==200
        issue(tmp_path/'phones',USERS[1],True)
        recovery=dict(event,event_id=uid(),type='LEAK_CLEARED')
        relay.events[recovery['event_id']]=recovery
        run()
        assert len(sent)==8
        assert all(x[1]['type']=='LEAK_CLEARED' for x in sent[5:])


def test_live_dispatch_loop(tmp_path,monkeypatch):
    import threading
    from app import field_push
    from mobile_probe import fixture
    initialize(tmp_path)
    original=field_push.install
    monkeypatch.setattr(field_push,'install',lambda app:original(app,tmp_path))
    done=threading.Event()
    sent=[]
    def emit(token,event):
        sent.append(dict(event))
        done.set()
    monkeypatch.setattr(field_push,'firebase',lambda directory:({'project':'test'},emit))
    def auth(key):return {'Authorization':'Bearer '+key}
    with TestClient(gateway(tmp_path)) as c:
        registration=issue(tmp_path/'phones','operator')
        row=c.post('/mobile/v1/enroll',headers=auth(registration)).json()
        headers={**auth(row['refresh_token']),'X-Chamber-FCM':'X'*90}
        assert c.post('/mobile/v1/refresh?push=true',headers=headers).status_code==200
        with c.websocket_connect('/station/v1/ws/state',headers=auth((tmp_path/'station.key').read_text())) as ws:
            d=fixture('status')
            d.update(mode='simulator',session_id=uid(),state_seq=1)
            d['ts']=d['power']['meter_observed_at']=utc()
            d['sensors']['S1'].update(state='WET',raw=0)
            event=dict(v=1,device_id='CHAMBER_01',session_id=d['session_id'],ts=utc(),event_id=uid(),
                       type='LEAK_DETECTED',sensor_id='S1',severity='CRITICAL',source_seq=1,
                       source_quality='VALID',snapshot_pending=False)
            ws.send_json(dict(status=d,bench=True,events=[event]))
            assert ws.receive_json()['stored']==[event['event_id']]
            assert done.wait(5)
            assert sent[0]['event_id']==event['event_id'] and sent[0]['binding']==row['binding']
