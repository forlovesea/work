import json,asyncio
from pathlib import Path
from unittest.mock import Mock
import pytest
from windows_client.outbox import Outbox
from windows_client import probe
from windows_client.core import SerialState
from protocol.wire import encode

def sample(name):
    return json.loads((Path(__file__).parents[1]/'protocol/fixtures'/f'{name}.json').read_text(encoding='utf8'))[0]

def test_ack(tmp_path):
    db=tmp_path/'events.db'
    event=sample('event')
    queue=Outbox(db,event['device_id'])
    queue.put(event)
    queue.put(event)
    queue.db.close()
    queue=Outbox(db,event['device_id'])
    client=Mock()
    queue.flush(client)
    client.publish.assert_called_once()
    ack=sample('event_ack')
    assert not queue.accept(dict(ack,stored=False))
    assert not queue.accept(dict(ack,device_id='other'))
    assert queue.accept(ack)
    assert not queue.accept(ack)
    queue.flush(client)
    client.publish.assert_called_once()
    queue.snapshot(client,sample('status'))
    assert client.publish.call_args.kwargs==dict(qos=1,retain=True)

def test_readback():
    class Stuck(probe.Mock):
        async def turn_on(self):pass
    with pytest.raises(RuntimeError):asyncio.run(probe.switch(Stuck(),'ON'))
    class Bad(probe.Mock):
        current_consumption=float('nan')
    assert asyncio.run(probe.read(Bad()))==('OFF',None,'UNAVAILABLE')
    class Unsupported(probe.Mock):modules={}
    assert asyncio.run(probe.read(Unsupported()))==('OFF',None,'UNSUPPORTED')

def test_chunks():
    rx=SerialState()
    packet=encode(sample('uart'))
    assert not list(rx.update(packet[:10],0))
    assert len(list(rx.update(packet[10:]+packet,1)))==1
    before=rx.session
    assert len(list(rx.update(encode(dict(sample('uart'),type='boot',seq=0,uptime_ms=1)),2)))==1
    assert before!=rx.session
