import asyncio,time
from datetime import timedelta
from firebase_admin import initialize_app,messaging
from .relay import epoch

async def worker(r):
    await asyncio.to_thread(initialize_app)
    while True:
        for key,event in list(r.events.items()):
            if event['type']!='LEAK_DETECTED' or event['ack'] or time.time()-epoch(event['ts'])>300:continue
            for user,token in list(r.tokens.items()):
                k=key+'/'+user
                if not token or r.deliveries.get(k) or r.events[key]['ack']:continue
                try:
                    await asyncio.to_thread(messaging.send,messaging.Message(
                        token=token,data={'incident_id':key,'device_id':event['device_id']},
                        notification=messaging.Notification(title='챔버 누수 경보',body=event['sensor_id']+' 누수 감지'),
                        android=messaging.AndroidConfig(priority='high',ttl=timedelta(seconds=60),
                            notification=messaging.AndroidNotification(channel_id='leak_critical_v1',tag=key))))
                except Exception:continue
                await r.store.save(('delivery',k,True))
                r.deliveries[k]=True
        await asyncio.sleep(2)
