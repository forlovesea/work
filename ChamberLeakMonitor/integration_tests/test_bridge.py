import time
from fastapi.testclient import TestClient
from windows_client.link import LocalBridge
from ubuntu_server.mock import create,device

def test_bridge():
    with TestClient(create()) as client:
        bridge=LocalBridge(client)
        bridge.offer(['DRY','DRY'],'45.2')
        bridge.offer(['WET','DRY'],'0.0')
        bridge.worker.start()
        try:
            for _ in range(100):
                if 'revision' in bridge.status:break
                time.sleep(.02)
            snap=client.get(device+'/state').json()['data']
            assert snap['power']['watts']==0 and snap['sensors']['S1']['state']=='WET'
            assert client.get(device+'/incidents').json()['items']==[dict(sensor=1,ack=False)]
            client.post('/api/v1/incidents/1/ack').raise_for_status()
            assert client.get(device+'/state').json()['data']['sensors']['S1']['state']=='WET'
        finally:
            bridge.stop.set()
            bridge.worker.join(2)
