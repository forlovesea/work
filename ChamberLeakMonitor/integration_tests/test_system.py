import binascii,json,time
from pathlib import Path
import pytest
from jsonschema import Draft202012Validator
from fastapi.testclient import TestClient
from ubuntu_server.mock import create,device
from windows_client.core import Simulator,SerialState
from protocol.wire import encode,decode

root=Path(__file__).parents[1]/'protocol'
def validate(name,data):
    schema=json.loads((root/f'schemas/{name}.v1.json').read_text())
    Draft202012Validator(schema).validate(data)

def test_contracts():
    for f in (root/'fixtures').glob('*.json'):
        for x in json.loads(f.read_text(encoding='utf8')):validate(f.stem,x)
    with pytest.raises(Exception):validate('power',dict(json.loads((root/'fixtures/power.json').read_text())[0],watts=None))

def test_wire():
    assert binascii.crc_hqx(b'123456789',65535)==0x29b1
    assert len(encode('x'*502))==512
    with pytest.raises(ValueError):encode('x'*503)
    rx=SerialState()
    data=(root/'fixtures/uart.bin').read_bytes()
    assert len(list(rx.update(b'@'+b'x'*600+data,1)))==3
    assert rx.degraded and rx.states(1)==['DRY','DRY']
    assert not list(rx.update((root/'fixtures/bad.bin').read_bytes(),5))
    assert rx.states(6)==['UNKNOWN']*2
    assert rx.rx.errors==2

def test_command(tmp_path):
    path=tmp_path/'a.db'
    s=Simulator(path)
    assert s.command('1','ON')=='REJECTED'
    s.sensor(0,'WET')
    s.sensor(1,'DRY')
    s.ack()
    s.sensor(0,'UNKNOWN')
    assert s.db.execute('select ack from alarms').fetchone()==(1,)
    s.sensor(0,'DRY')
    assert s.command('2','ON')=='SUCCEEDED'
    assert s.command('3','OFF','timeout')=='UNKNOWN'
    assert s.command('4','OFF','mismatch')=='FAILED'
    assert s.command('5','OFF',expired=True)=='EXPIRED'
    assert s.output=='ON'
    other=Simulator(path)
    assert other.command('2','ON')=='SUCCEEDED' and other.output=='OFF'

def test_dashboard():
    from windows_client.main import Dashboard,QApplication
    app=QApplication.instance() or QApplication(['test','-platform','offscreen'])
    w=Dashboard(':memory:')
    w.show()
    app.processEvents()
    w.inputs[1].setCurrentText('WET')
    assert 'S2' in w.banner.text()
    w.meter.setCurrentText('0.0')
    assert '0.0 W' in w.power.text()
    w.meter.setCurrentText('수신 중지')
    w.last-=11
    w.refresh()
    assert '-- W' in w.power.text() and 'STALE' in w.power.text()
    w.close()

def test_relay():
    with TestClient(create()) as client:
        url=device+'/power/commands'
        body=dict(desired='ON',confirmed=True,reason='test')
        headers={'Idempotency-Key':'abc'}
        def send():return client.post(url,headers=headers,json=body)
        assert send().status_code==403
        headers['X-Mock-Role']='operator'
        assert send().status_code==409
        for meter in ['45.2','0.0','UNAVAILABLE','STALE','45.2']:
            client.post('/simulate',params=dict(s1='DRY',s2='DRY',meter=meter)).raise_for_status()
            snap=client.get(device+'/state').json()
            validate('rest',snap)
            assert snap['data']['power']['watts']==(float(meter) if '.' in meter else None)
        with client.websocket_connect('/ws') as ws:validate('ws',ws.receive_json())
        r=send()
        assert r.status_code==202 and r.json()==send().json()
        key=r.json()['command_id']
        assert client.get(url+'/'+key).json()['state']=='PENDING'
        client.post('/simulate',params=dict(s1='WET',s2='DRY',meter='UNKNOWN'))
        assert client.post('/simulate/readback/'+key).json()['state']=='REJECTED'
