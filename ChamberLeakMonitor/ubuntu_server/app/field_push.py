"""Optional FCM data delivery for personal field registrations only."""
import asyncio
import json
import logging
import time
from contextlib import asynccontextmanager
from datetime import timedelta
from pathlib import Path

from .relay import epoch
from .mobile import USERS

log=logging.getLogger('uvicorn.error')


def options(directory):
    raw=json.loads((directory/'google-services.json').read_text())
    info=raw['project_info']
    client=next(c for c in raw['client'] if c['client_info']['android_client_info']['package_name']=='kr.chamber.monitor')
    account=json.loads((directory/'service-account.json').read_text())
    if account['project_id']!=info['project_id'] or account['type']!='service_account':
        raise ValueError('Project mismatch')
    return dict(project=info['project_id'],sender=str(info['project_number']),
                app=client['client_info']['mobilesdk_app_id'],key=client['api_key'][0]['current_key'])


def firebase(directory):
    from firebase_admin import credentials,initialize_app,messaging
    config=options(directory)
    admin=initialize_app(credentials.Certificate(str(directory/'service-account.json')),
                         {'projectId':config['project'],'httpTimeout':8},name='field')
    def send(token,data):
        msg=messaging.Message(token=token,data=data,android=messaging.AndroidConfig(
            priority='high',ttl=timedelta(seconds=120)))
        messaging.send(msg,app=admin)
    return config,send


async def deliver(relay,sessions,send,retries):
    now=time.time()
    async def one(key,user,event,row):
        token=row['fcm']
        tag=key+'/'+user+'/'+row['binding']
        if relay.deliveries.get(tag) or retries.get(tag,(0,0))[0]>now:return
        if sessions.registration(user).get('epoch')!=row['epoch']:return
        if sessions.rows.get(user)!=row:return
        data={k:event[k] for k in ('event_id','sensor_id','type','ts')}
        data['binding']=row['binding']
        try:
            await asyncio.to_thread(send,token,data)
        except Exception as exc:
            count=retries.get(tag,(0,0))[1]+1
            retries[tag]=(time.time()+min(30,2**min(count,5)),count)
            log.warning('FCM send failed: %s %s',user,type(exc).__name__)
            return
        await relay.store.save(('delivery',tag,True))
        relay.deliveries[tag]=True
        retries.pop(tag,None)
        log.info('FCM accepted: %s %s',user,key)
    for key,event in list(relay.events.items()):
        if event['type'] not in ('LEAK_DETECTED','LEAK_CLEARED') or now-epoch(event['ts'])>300:continue
        await asyncio.gather(*(one(key,user,event,row) for user,row in list(sessions.rows.items())
            if user in USERS and row.get('fcm') and row.get('binding') and row.get('refresh_until',0)>now
            and row.get('push_since',now)<=epoch(event['ts'])+3))


async def worker(app,send):
    retries={}
    while True:
        try:
            await deliver(app.state.relay,app.state.mobile,send,retries)
            if len(retries)>1000:retries.clear()
        except Exception as exc:log.error('FCM dispatch error: %s',type(exc).__name__)
        await asyncio.sleep(.5)


def install(app,directory=Path('/etc/chamber-field-fcm')):
    previous=app.router.lifespan_context
    @asynccontextmanager
    async def lifespan(app):
        async with previous(app):
            task=None
            if directory.exists():
                try:
                    config,send=firebase(directory)
                    app.state.fcm=config
                    task=asyncio.create_task(worker(app,send))
                    log.info('Field FCM configured')
                except Exception as exc:log.error('Field FCM disabled: %s',type(exc).__name__)
            try:yield
            finally:
                if task:
                    task.cancel()
                    await asyncio.gather(task,return_exceptions=True)
    app.router.lifespan_context=lifespan


if __name__=='__main__':
    import sys,sqlite3
    from contextlib import closing
    from .relay import utc,uid
    action,arg=sys.argv[1:]
    if action=='validate':
        firebase(Path(arg))
        print('Client package, project ID and service credentials parsed. No message sent.')
    elif action=='test' and arg in USERS:
        folder=Path('/var/lib/chamber-field')
        with closing(sqlite3.connect((folder/'field.sqlite').as_uri()+'?mode=ro',uri=True)) as db:
            saved=db.execute("select payload from relay_records where kind='mobile' and id=?",(arg,)).fetchone()
        row=json.loads(saved[0]) if saved else {}
        if not row.get('fcm') or row['epoch']!=json.loads((folder/'phones'/arg).read_text())['epoch']:
            sys.exit('No active push registration for this user')
        _,send=firebase(Path('/etc/chamber-field-fcm'))
        send(row['fcm'],dict(binding=row['binding'],event_id=uid(),sensor_id='S1',type='PUSH_TEST',ts=utc()))
        print('FCM accepted a test message. Check the phone for actual delivery.')
    else:sys.exit('Expected validate DIRECTORY or test ROLE')
