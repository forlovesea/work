import json
from pathlib import Path

import pytest
from jsonschema import validate
from windows_client.station import Station


def test_station():
    for host in ['ws://test','user@host','host/path','host?target=other']:
        with pytest.raises(ValueError):
            Station(host,'test')
    station=Station('localhost:11443','test')
    power=dict(output='OFF',quality='VALID',watts=None,meter_quality='UNKNOWN',
               meter_observed_at=None,last_watts=None)
    for state in ('UNKNOWN','DRY','WET','WET'):
        station.offer([state,'UNKNOWN'],power,b'image')
        check('status',station.latest[0])
    assert len(station.pending)==1
    check('event',next(iter(station.pending.values())))
    assert station.latest[0]['state_seq']==4


def check(kind,data):
    schema=Path(__file__).parents[1]/'protocol'/'schemas'/(kind+'.v1.json')
    validate(data,json.loads(schema.read_text()))
