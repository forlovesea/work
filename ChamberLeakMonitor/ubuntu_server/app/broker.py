import asyncio,json,os,ssl
import paho.mqtt.client as mqtt

PREFIX='chamber/v1/CHAMBER_01/'

class Broker:
    def __init__(self,relay):
        self.relay=relay
        self.loop=asyncio.get_running_loop()
        self.connected=False
        client=self.client=mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,
            client_id='chamber-relay-01',clean_session=True)
        client.tls_set_context(ssl.create_default_context(cafile=os.getenv('MQTT_CA')))
        client.username_pw_set(os.environ['MQTT_USER'],os.environ['MQTT_PASSWORD'])
        client.on_connect=self.connect
        client.on_disconnect=self.disconnect
        client.on_message=self.message
        client.max_queued_messages_set(100)
        client.connect_async(os.environ['MQTT_HOST'],8883,15)
        client.loop_start()

    def connect(self,c,u,flags,code,props):
        if code.is_failure:return
        c.subscribe([(PREFIX+s,1) for s in ('status','event','power/ack','heartbeat','presence')])
        self.connected=True

    def disconnect(self,*args):
        self.connected=False
        self.loop.call_soon_threadsafe(self.relay.disconnected)

    def message(self,c,u,msg):
        if len(msg.payload)>65536 or msg.retain:return
        try:
            data=json.loads(msg.payload)
            if isinstance(data,dict):
                asyncio.run_coroutine_threadsafe(self.relay.ingest(
                    msg.topic[len(PREFIX):],data),self.loop).result(timeout=8)
        except Exception:
            import logging
            logging.warning('MQTT packet rejected or processing timed out')

    def send(self,topic,data):
        if not self.connected:return False
        return self.client.publish(PREFIX+topic,json.dumps(data,allow_nan=False),
            qos=1,retain=False).rc==mqtt.MQTT_ERR_SUCCESS

    def stop(self):
        self.client.disconnect()
        self.client.loop_stop()
