import asyncio
import logging
import sys
import pytest
from windows_client import probe


def test_filtered_summary():
    exc=probe.UnsupportedDeviceError(
        'Unsupported device privateid with encrypt_type TPAP',
        discovery_result={'mac':'sensitive','device_id':'privateid',
            'device_model':'P110M(EU)','device_type':'SMART.TAPOPLUG',
            'mgt_encrypt_schm':{'encrypt_type':'TPAP','lv':2,'is_support_https':False},
            'encrypt_type':['TPAP'],'decrypted_data':{'name':'sensitive'}})
    text=probe.summary(exc)
    assert 'privateid' not in text and 'sensitive' not in text
    assert 'model=P110M(EU)' in text and 'scheme=TPAP' in text
    assert 'DISCOVERY_FORMAT' in probe.summary(probe.UnsupportedDeviceError('Unable to parse discovery'))


def test_no_login(monkeypatch,capsys):
    class Device:
        async def disconnect(self):pass
    async def discover(host,**kwargs):
        assert host=='192.168.0.40' and kwargs=={'timeout':4}
        return Device()
    monkeypatch.setattr(probe.Discover,'discover_single',discover)
    monkeypatch.setattr(probe.getpass,'getpass',lambda *_:pytest.fail('login attempted'))
    args=['probe','--host','192.168.0.40','--diagnose']
    monkeypatch.setattr(sys,'argv',args)
    level=logging.root.manager.disable
    try:
        asyncio.run(probe.main())
        assert 'DISCOVERY_SUPPORTED' in capsys.readouterr().out
        monkeypatch.setattr(sys,'argv',args+['--test-load','ON'])
        with pytest.raises(SystemExit):
            asyncio.run(probe.main())
    finally:
        logging.disable(level)
