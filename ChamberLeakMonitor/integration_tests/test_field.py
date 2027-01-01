import asyncio
from types import SimpleNamespace
import time

import pytest
from windows_client.field import Incidents,Plug,bench_once
from windows_client.probe import Mock,read
from windows_client.field_panel import Panel
from windows_client.station import Station


class Trial(Mock):
    model='P110M(KR)'
    def __init__(self,mode=None):
        self.protocol=self
        self.writes=[]
        self.mode=mode
    async def query(self,request,retry_count):
        assert retry_count==0
        self.writes.append(request)
        if self.mode=='timeout':
            raise asyncio.TimeoutError()
        if self.mode!='mismatch':
            self.is_on=request['set_device_info']['device_on']


def test_dedup_recovery(tmp_path):
    path=tmp_path/'test.db'
    db=Incidents(path)
    db.request(0,'WET',1)
    assert db.tick(1.29)==[]
    db.tick(1.31)
    key=db.open()[0][0]
    db.close(key)
    db.request(0,'UNKNOWN',2)
    db.tick(2)
    db.request(0,'WET',3)
    db.tick(3.4)
    assert len(db.open())==1
    db.request(1,'WET',4)
    db.tick(4.4)
    assert len(db.open())==2
    db.request(0,'DRY',5)
    db.tick(7.99)
    assert db.state[0]=='WET'
    db.tick(8)
    db.close(key)
    assert len(db.open())==2
    db.acknowledge(key)
    db.close(key)
    assert len(db.open())==1
    assert db.reserve('request','ON')
    db.db.close()
    again=Incidents(path)
    assert not again.reserve('request','ON')
    assert again.db.execute('select result from bench').fetchone()[0]=='UNKNOWN'
    assert len(again.open())==1
    again.db.close()


def test_bench():
    device=Trial()
    for target in ('ON','ON','OFF'):
        assert asyncio.run(bench_once(device,target,lambda:True))=='SUCCEEDED'
    assert len(device.writes)==2
    assert asyncio.run(bench_once(device,'ON',lambda:False))=='REJECTED'
    assert len(device.writes)==2


def test_wrong_model():
    device=Trial()
    device.model='P100'
    with pytest.raises(ValueError):
        asyncio.run(bench_once(device,'ON',lambda:True))
    assert not device.writes


def test_timeout_no_retry():
    device=Trial('timeout')
    with pytest.raises(asyncio.TimeoutError):
        asyncio.run(bench_once(device,'ON',lambda:True))
    assert len(device.writes)==1


def test_mismatch():
    device=Trial('mismatch')
    assert asyncio.run(bench_once(device,'ON',lambda:True))=='FAILED'
    assert len(device.writes)==1


def test_interlock():
    db=Incidents(':memory:')
    p=SimpleNamespace(plug=SimpleNamespace(snapshot=lambda:{'output':'OFF'}),
                      events=db,pending=None,armed_until=time.monotonic()+600,test=SimpleNamespace(get=lambda:True))
    assert not Panel.ready(p,'ON')
    for i in range(2):db.request(i,'DRY',0)
    db.tick(3)
    assert Panel.ready(p,'ON')
    db.request(1,'WET',4)
    assert not Panel.ready(p,'ON')
    db.tick(5)
    assert Panel.ready(p,'OFF')
    db.request(1,'DRY',6)
    db.tick(9)
    assert not Panel.ready(p,'ON')
    p.pending='request'
    assert not Panel.ready(p,'OFF')
    db.db.close()


def test_power_quality():
    p=Plug.__new__(Plug)
    p.sample=('UNKNOWN',None,'UNKNOWN',0,None,None)
    p.record('OFF',0.0,'VALID')
    assert p.snapshot()['watts']==0.0
    p.sample=('ON',3.5,'VALID',time.monotonic()-11,None,3.5)
    assert p.snapshot()['meter_quality']=='STALE'
    assert p.snapshot()['watts'] is None
    p.record('UNKNOWN',None,'UNAVAILABLE')
    assert p.snapshot()['last_watts']==3.5
    assert p.snapshot()['output']=='UNKNOWN'
    station=Station('localhost:11443','dummy')
    station.offer(['WET','DRY'],p.snapshot(),None)
    assert len(station.pending)==1
    assert not station.latest[0]['capabilities']['real_power_enabled']


@pytest.mark.parametrize('invalid',[None,-1,float('nan'),float('inf')])
def test_meter(invalid):
    class Broken(Trial):
        current_consumption=invalid
    device=Broken()
    assert asyncio.run(read(device))==('OFF',None,'UNAVAILABLE')
