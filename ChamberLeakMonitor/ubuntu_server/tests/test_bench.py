from fastapi.testclient import TestClient
from app.lab import laboratory
from app.mobile import issue,USERS
from app.relay import utc,uid
from mobile_probe import fixture


def test_bench(tmp_path):
    key=uid()
    with TestClient(laboratory(tmp_path,key)) as c:
        auth=[]
        for user in USERS:
            code=issue(tmp_path,user)
            token=c.post('/mobile/v1/enroll',headers={'authorization':'Bearer '+code}).json()['access_token']
            auth.append({'authorization':'Bearer '+token,'Idempotency-Key':uid()})
        url='/mobile/v1/bench'
        assert c.get(url).status_code==401
        with c.websocket_connect('/station/v1/ws/state',headers={'authorization':'Bearer '+key}) as ws:
            s=fixture('status')
            s['session_id']=uid()
            s['mode']='simulator'
            s['state_seq']=0
            def send(enable=True,result=None,blocks=None):
                s['state_seq']+=1
                s['ts']=s['power']['meter_observed_at']=utc()
                ws.send_json(dict(status=s,events=[],bench=enable,result=result,blocks=blocks or {}))
                return ws.receive_json().get('command')
            body=dict(desired='OFF',reason='speaker test',confirmed=True,session_id=s['session_id'])
            def order(i=0):
                return c.post(url,headers=auth[i],json=body)
            send(False)
            assert order().status_code==409
            send()
            for i in range(1,5):
                assert order(i).status_code==403
                assert c.get(url,headers=auth[i]).json()['samples']
            body['desired']='ON'
            assert order().status_code==409
            for item in s['sensors'].values():item['state']='DRY'
            send(blocks={'on':'alarm'})
            status=c.get(url,headers=auth[0]).json()
            assert status['can_off'] and not status['can_on']
            assert order().status_code==409
            send()
            assert c.get(url,headers=auth[0]).json()['can_on']
            body['desired']='OFF'
            response=order()
            assert response.status_code==202
            cmd=send()
            assert cmd['command_id']==response.json()['command_id']==order().json()['command_id']
            assert not send()
            assert not send(result=dict(command_id=cmd['command_id'],state='REJECTED'))
            assert c.get(url,headers=auth[0]).json()['last']['state']=='REJECTED'
            assert c.get(url,headers=auth[1]).json()['last'] is None
            from unittest.mock import patch
            auth[0]['Idempotency-Key']=uid()
            with patch('app.bench.utc',return_value=utc(-1)):
                assert order().status_code==202
            assert not send()
            assert c.get(url,headers=auth[0]).json()['last']['state']=='EXPIRED'
            auth[0]['Idempotency-Key']=uid()
            assert order().status_code==202
            issue(tmp_path,'operator',True)
            assert not send()
            assert order().status_code==401
