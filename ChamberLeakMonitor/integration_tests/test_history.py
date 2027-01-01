from windows_client.field import Incidents


def test_recent_power(tmp_path):
    path=tmp_path/'watts.db'
    store=Incidents(path)
    for w in (4.2,0,None):
        store.sample(dict(watts=w,meter_quality='VALID' if w is not None else 'UNAVAILABLE',output='OFF'))
    store.db.close()
    reopened=Incidents(path)
    assert [row[1] for row in reopened.recent()]==[4.2,0,None]
    reopened.db.close()
