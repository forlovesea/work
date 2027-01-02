import json
import sqlite3
from datetime import datetime,timezone
from concurrent.futures import wait
from field_watch import Watch


def test_rapid_leak_disconnect_retry_and_restart(tmp_path):
    src=sqlite3.connect(tmp_path/'field.sqlite')
    src.execute('create table relay_records(kind,id,payload)')
    def state(now,value):
        d=dict(ts=datetime.fromtimestamp(now,timezone.utc).isoformat(),sensor_link='ONLINE',
               sensors={'S1':{'state':value},'S2':{'state':'DRY'}})
        with src:
            src.execute("delete from relay_records where kind='snapshot'")
            src.execute("insert into relay_records values('snapshot','CHAMBER_01',?)",(json.dumps(dict(data=d)),))
    addresses=['a@example.org','b@example.org']
    w=Watch(tmp_path,addresses)
    def labels():return [r[0] for r in w.db.execute('select label from queue order by id')]
    state(1000,'DRY')
    w.check(1000)
    assert not labels()
    with src:
        src.execute("insert into relay_records values('event','one',?)",(json.dumps(dict(type='LEAK_DETECTED',sensor_id='S1')),))
    w.check(1001)
    assert len(labels())==4 and '복구' in labels()[-1]
    def deliver(c,addr,label,ts):
        if addr==addresses[0]:raise OSError('network')
    w.dispatch({},1001,deliver)
    wait(w.running.values())
    w.dispatch({},1002,deliver)
    assert w.db.execute('select count(*) from queue where sent is null').fetchone()[0]==2
    w.pool.shutdown()
    w.db.close()
    w=Watch(tmp_path,addresses)
    w.dispatch({},1013,lambda *a:None)
    wait(w.running.values())
    w.dispatch({},1014,deliver)
    assert w.db.execute('select count(*) from queue where sent is null').fetchone()[0]==0
    state(1020,'WET')
    w.check(1020)
    w.check(1031)
    assert len(labels())==6
    w.check(1051)
    assert len(labels())==8 and '장애' in labels()[-1]
    w.check(1140)
    assert len(labels())==10 and '지속' in labels()[-1]
    state(1141,'DRY')
    w.check(1141)
    assert len(labels())==14
    w.pool.shutdown()
    w.db.close()
    src.close()
