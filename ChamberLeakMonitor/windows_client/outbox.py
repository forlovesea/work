"""QoS 1 event delivery. Only a durable application ACK removes a row."""
import json,sqlite3,ssl
from pathlib import Path
import paho.mqtt.client as mqtt
from jsonschema import Draft202012Validator

def validator(name):
    path=Path(__file__).parents[1]/'protocol/schemas'/f'{name}.v1.json'
    return Draft202012Validator(json.loads(path.read_text()))

class Outbox:
    def __init__(self,path,device):
        self.db=sqlite3.connect(path)
        self.db.executescript('pragma journal_mode=WAL; create table if not exists outbox(id text primary key,body text);')
        self.device=device
        self.prefix=f'chamber/v1/{device}/'
        self.event=validator('event')
        self.ack=validator('event_ack')
        self.status=validator('status')
    def put(self,data):
        self.event.validate(data)
        if data['device_id']!=self.device:raise ValueError('device')
        with self.db:
            self.db.execute('insert or ignore into outbox values(?,?)',(data['event_id'],json.dumps(data,allow_nan=False)))
    def flush(self,client):
        for body, in self.db.execute('select body from outbox order by rowid limit 50'):
            client.publish(self.prefix+'event',body,qos=1,retain=False)
    def accept(self,data):
        self.ack.validate(data)
        if data['device_id']!=self.device or not data['stored']:return False
        with self.db:
            return self.db.execute('delete from outbox where id=?',(data['event_id'],)).rowcount==1
    def snapshot(self,client,data):
        self.status.validate(data)
        if data['device_id']!=self.device:raise ValueError('device')
        client.publish(self.prefix+'status',json.dumps(data,allow_nan=False),qos=1,retain=True)

def tls_client(device,username,password,ca=None):
    client=mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,client_id=device,clean_session=True,protocol=mqtt.MQTTv311)
    client.tls_set_context(ssl.create_default_context(cafile=ca))
    client.username_pw_set(username,password)
    client.reconnect_delay_set(1,60)
    return client
