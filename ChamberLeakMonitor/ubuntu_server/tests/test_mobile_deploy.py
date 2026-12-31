import pytest
from deploy import step10_mobile as upgrade


def initial(tmp_path,monkeypatch):
    app=tmp_path/'app'
    app.mkdir()
    (app/'main.py').write_bytes(b'original')
    env=tmp_path/'relay.env'
    env.write_bytes(b'CONTROL=no\nREMOTE_ON=no\nMQTT_USER=relay01\n')
    monkeypatch.setattr(upgrade,'OLD',upgrade.checksum(b'original'))
    monkeypatch.setattr(upgrade,'verify',lambda enabled:None)
    return app,env,upgrade.SOURCE,tmp_path/'backup'


def test_check_and_apply(tmp_path,monkeypatch):
    args=initial(tmp_path,monkeypatch)
    app,env,_,backup=args
    calls=[]
    monkeypatch.setattr(upgrade,'restart',calls.append)
    upgrade.deploy(*args)
    assert not backup.exists() and not calls
    upgrade.deploy(*args,apply=True)
    upgrade.deploy(*args,apply=True)
    assert calls==[True]
    assert env.read_bytes().count(upgrade.SETTING)==1
    assert b'MQTT_USER=relay01' in env.read_bytes()
    assert (app/'mobile.py').exists()


def test_rollback(tmp_path,monkeypatch):
    args=initial(tmp_path,monkeypatch)
    app,env,_,backup=args
    before=env.read_bytes()
    calls=[]
    def restart(enabled):
        calls.append(enabled)
        if enabled:
            raise RuntimeError('test failure')
    monkeypatch.setattr(upgrade,'restart',restart)
    with pytest.raises(RuntimeError,match='test failure'):
        upgrade.deploy(*args,apply=True)
    assert calls==[True,False]
    assert (app/'main.py').read_bytes()==b'original'
    assert env.read_bytes()==before and not (app/'mobile.py').exists()


def test_modified_installation(tmp_path,monkeypatch):
    args=initial(tmp_path,monkeypatch)
    (args[0]/'main.py').write_bytes(b'custom')
    with pytest.raises(RuntimeError,match='Different installation'):
        upgrade.deploy(*args,apply=True)
    assert not args[3].exists()
