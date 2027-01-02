from contextlib import ExitStack
from fastapi.testclient import TestClient
from app.field_gateway import gateway,initialize
from app.mobile import USERS,issue
from app.relay import utc,uid
from mobile_probe import fixture


def test_five_field_phones(tmp_path):
    initialize(tmp_path)
    station=(tmp_path/'station.key').read_text()
    def auth(key):
        return {'Authorization':'Bearer '+key}
    with TestClient(gateway(tmp_path)) as c, ExitStack() as stack:
        assert c.get('/field-health').json()==dict(ok=True,online=False)
        users=[]
        streams=[]
        videos=[]
        for role in USERS:
            code=issue(tmp_path/'phones',role)
            grant=c.post('/mobile/v1/enroll',headers=auth(code)).json()
            hdr=auth(grant['access_token'])
            users.append(hdr)
            streams.append(stack.enter_context(c.websocket_connect('/mobile/v1/ws/state',headers=hdr)))
            assert not streams[-1].receive_json()['online']
            videos.append(stack.enter_context(c.websocket_connect('/mobile/v1/ws/video',headers=hdr)))
        ws=stack.enter_context(c.websocket_connect('/station/v1/ws/state',headers=auth(station)))
        d=fixture('status')
        d.update(mode='simulator',session_id=uid(),state_seq=0)
        d['camera']['state']='ONLINE'
        d['power'].update(output='ON',quality='VALID',watts=7.2,meter_quality='VALID')
        def report(event=None,result=None):
            d['state_seq']+=1
            d['ts']=d['power']['meter_observed_at']=utc()
            ws.send_json(dict(status=d,bench=True,events=[event] if event else [],result=result))
            reply=ws.receive_json()
            assert reply['video']
            frame=bytes.fromhex('ffd8ffd9')
            ws.send_bytes(frame)
            for phone,video in zip(streams,videos):
                msg=phone.receive_json()
                while msg['type']!='state' or not msg['online']:msg=phone.receive_json()
                assert msg['data']['power']['watts']==7.2
                assert video.receive_bytes()==frame
                if event:
                    assert reply['stored']==[event['event_id']]
                    msg=phone.receive_json()
                    while msg['type']!='incident':msg=phone.receive_json()
                    assert msg['data']['event_id']==event['event_id']
            return reply.get('command')
        report()
        for sensor in ('S1','S2'):
            for wet in (True,False):
                d['sensors'][sensor].update(state='WET' if wet else 'DRY',raw=int(not wet))
                report(dict(v=1,device_id='CHAMBER_01',session_id=d['session_id'],ts=utc(),event_id=uid(),
                    type='LEAK_DETECTED' if wet else 'LEAK_CLEARED',sensor_id=sensor,
                    severity='CRITICAL' if wet else 'INFO',source_seq=d['state_seq']+1,
                    source_quality='VALID',snapshot_pending=False))
        for target in ('OFF','ON'):
            body=dict(session_id=d['session_id'],desired=target,reason='field test',confirmed=True,manual=True)
            def post(h):return c.post('/mobile/v1/bench',headers={**h,'Idempotency-Key':uid()},json=body)
            assert all(post(h).status_code==403 for h in users[1:])
            assert post(users[0]).status_code==202
            cmd=report()
            assert cmd['desired']==target and cmd['actor']=='operator'
            d['power']['output']=target
            assert not report(result=dict(command_id=cmd['command_id'],state='SUCCEEDED'))
        assert c.get('/field-health').json()['online']
    with TestClient(gateway(tmp_path)) as c:
        assert not c.get('/field-health').json()['online']
        assert len(c.get('/mobile/v1/events',headers=users[0]).json()['items'])==4
        rows=c.get('/mobile/v1/journal',headers=users[0]).json()['items']
        assert [x['desired'] for x in rows]==['ON','OFF']
        assert all(x['result']=='SUCCEEDED' for x in rows)
        assert c.get('/mobile/v1/journal',headers=users[1]).status_code==403


def test_invitation_once(tmp_path):
    initialize(tmp_path)
    def auth(key):return {'Authorization':'Bearer '+key}
    with TestClient(gateway(tmp_path)) as c, c.websocket_connect('/station/v1/ws/state',
            headers=auth((tmp_path/'station.key').read_text())) as ws:
        d=fixture('status')
        d.update(mode='simulator',session_id=uid(),state_seq=0)
        grants=[]
        for role in ['guest','guest',*USERS]:
            d['state_seq']+=1
            d['ts']=d['power']['meter_observed_at']=utc()
            ws.send_json(dict(status=d,bench=True,events=[],invite=role))
            reply=ws.receive_json()
            assert reply['invite_generation'] and len(reply['code'])==32
            def enroll():return c.post('/mobile/v1/enroll',headers=auth(reply['code']))
            grant=enroll().json()
            assert grant['user']==role
            if role=='guest':assert enroll().status_code==401
            else:grant=enroll().json()
            grants.append(auth(grant['access_token']))
        for header in grants:assert c.get('/mobile/v1/state',headers=header).status_code==200


def test_permanent_field(tmp_path):
    initialize(tmp_path)
    def auth(key):return {'Authorization':'Bearer '+key}
    key=(tmp_path/'station.key').read_text()
    code='p'*32
    data=dict(slot='operator',name='kim',code=code)
    with TestClient(gateway(tmp_path)) as c:
        with c.websocket_connect('/station/v1/ws/state',headers=auth(key)) as ws:
            d=fixture('status')
            d.update(mode='simulator',session_id=uid(),state_seq=0)
            def send():
                d['state_seq']+=1
                d['ts']=d['power']['meter_observed_at']=utc()
                ws.send_json(dict(status=d,bench=True,events=[],invite=data))
                reply=ws.receive_json()
                assert reply['personal_v']==1 and reply['code']==code
            send()
            first=c.post('/mobile/v1/enroll',headers=auth(code)).json()
            send()
            assert c.get('/mobile/v1/state',headers=auth(first['access_token'])).status_code==200
    with TestClient(gateway(tmp_path)) as c:
        token=auth(first['refresh_token'])
        for _ in range(2):
            session=c.post('/mobile/v1/refresh',headers=token).json()
            assert session['refresh_token']==first['refresh_token'] and session['refresh_until']>10**11
        monitor={'Authorization':'Monitor '+session['monitor_token']}
        assert c.get('/mobile/v1/events',headers=monitor).status_code==200
        assert c.get('/mobile/v1/bench',headers=monitor).status_code==401
        with c.websocket_connect('/mobile/v1/ws/state',headers=monitor) as watch:
            assert watch.receive_json()['type']=='state'
        new=c.post('/mobile/v1/enroll',headers=auth(code)).json()
        assert c.post('/mobile/v1/refresh',headers=token).status_code==401
        assert c.get('/mobile/v1/events',headers=monitor).status_code==401
        assert c.post('/mobile/v1/logout',headers=auth(new['access_token'])).status_code==200
        assert c.post('/mobile/v1/enroll',headers=auth(code)).status_code==200
        assert c.app.state.invite(dict(slot='operator',revoke=True))=='revoked'
        assert c.post('/mobile/v1/enroll',headers=auth(code)).status_code==401
