from fastapi.testclient import TestClient
from app.field_gateway import gateway,initialize
from app.mobile import issue
from app.visual import CHUNK
from contextlib import ExitStack


def test_pull_and_photo(tmp_path):
    initialize(tmp_path)
    station=(tmp_path/'station.key').read_text()
    def auth(token):
        return {'Authorization':'Bearer '+token}
    with TestClient(gateway(tmp_path)) as c, ExitStack() as stack:
        code=issue(tmp_path/'phones','operator')
        token=c.post('/mobile/v1/enroll',headers=auth(code)).json()['access_token']
        def connect(path,t,lane):
            return stack.enter_context(c.websocket_connect(path,headers={**auth(t),'X-Chamber-Media':lane}))
        phone=connect('/mobile/v1/ws/video',token,'pull')
        for key,lane in [('1280','live'),('photo','photo')]:
            ws=connect('/station/v1/ws/state',station,lane)
            phone.send_text(key)
            assert ws.receive_text()==key
            data=b'\xff\xd8'+b'1'*700000+b'\xff\xd9'
            ws.send_text(str(len(data)))
            for i in range(0,len(data),CHUNK):ws.send_bytes(data[i:i+CHUNK])
            assert ws.receive_text()=='ok'
            assert phone.receive_bytes()==data
