import sys
import pytest
from windows_client.preferences import Settings,derive


@pytest.mark.skipif(sys.platform!='win32',reason='Windows DPAPI')
def test_encrypted_devices_and_accounts(tmp_path):
    path=tmp_path/'settings.dat'
    s=Settings(path)
    s.save(devices={'secret':'device-test-secret','host':'192.168.1.50'})
    s.update('operator','Alice','secret-test-password')
    with pytest.raises(ValueError):
        s.update('viewer2','alice','second-password')
    assert b'device-test-secret' not in path.read_bytes()
    loaded=Settings(path)
    assert loaded.data==s.data
    assert 'secret-test-password' not in str(loaded.data)
    loaded.update('operator','Alice','changed-password')
    record=Settings(path).data['accounts']['operator']
    assert record['check']==derive('changed-password',record['salt'])
    assert record['check']!=derive('secret-test-password',record['salt'])
    loaded.update('operator')
    assert Settings(path).data=={'devices':s.data['devices'],'accounts':{}}
