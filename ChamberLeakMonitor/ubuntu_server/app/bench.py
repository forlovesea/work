"""Operator requests for the isolated bench. No MQTT or production access."""
import time
from collections import deque
from fastapi import Header, HTTPException
from pydantic import BaseModel, Field
from typing import Literal
from .relay import uid,epoch,utc


class Request(BaseModel):
    desired: Literal['ON','OFF']
    reason: str = Field(min_length=1,max_length=100)
    confirmed: Literal[True]
    session_id: str
    manual: bool=False
    author: str=Field(default="",max_length=32)


class Bench:
    def __init__(self,app,relay):
        self.relay=relay
        self.app=app
        self.history=deque(maxlen=300)
        self.orders={}
        self.blocks={}
        self.pending=None
        self.enabled=False

        @app.get('/mobile/v1/bench')
        async def info(authorization:str=Header('')):
            user=app.state.mobile.identify(authorization)
            self.expire()
            sid=relay.state['session_id'] if relay.state else None
            return dict(user=user,manual=hasattr(app.state,'manual'),enabled=self.enabled and relay.online(),samples=list(self.history),
                        blocks=self.blocks,session_id=sid,can_on=self.safe(sid,'ON'),can_off=self.safe(sid,'OFF'),
                        last=list(self.orders.values())[-1] if self.orders and user in ('operator','guest') else None)

        @app.post('/mobile/v1/bench',status_code=202)
        async def order(body:Request,authorization:str=Header(''),idempotency_key:str=Header(min_length=16,max_length=64)):
            actor=app.state.mobile.identify(authorization)
            if actor not in ('operator','guest'):
                raise HTTPException(403)
            self.expire()
            if not body.reason.strip() or any(ord(c)<32 for c in body.reason):
                raise HTTPException(422)
            identity={}
            if hasattr(app.state,'manual'):
                if not body.manual:raise HTTPException(422)
                name,owner=app.state.manual(authorization,body.author)
                identity=dict(username=name,owner=owner)
            old=self.orders.get(idempotency_key)
            if old:
                if old.get('owner')!=identity.get('owner'):raise HTTPException(409)
                if (old['desired'],old['reason'],old['session_id'])!=(body.desired,body.reason,body.session_id):
                    raise HTTPException(409)
                return old
            if len(self.orders)>=10000:
                raise HTTPException(429)
            if self.pending or not self.safe(body.session_id,body.desired):
                raise HTTPException(409)
            data=dict(command_id=uid(),session_id=body.session_id,desired=body.desired,
                      reason=body.reason,expires_at=utc(10),state='PENDING',actor=actor,**identity)
            audit=getattr(app.state,'field_audit',None)
            if audit:audit.reserve(idempotency_key,data,relay.state)
            self.orders[idempotency_key]=data
            self.pending=data
            self.auth=authorization
            return data

    def safe(self,sid,target):
        d=self.relay.state
        if hasattr(self.app.state,'manual'):
            return bool(not self.blocks.get('common') and self.enabled and self.relay.online()
                        and d and d['session_id']==sid and time.time()-epoch(d['ts'])<6
                        and d['power']['quality']=='VALID' and (d['power']['output'],target) in (('ON','OFF'),('OFF','ON')))
        return bool(not self.blocks.get('common') and (target!='ON' or not self.blocks.get('on'))
            and self.enabled and self.relay.online() and d and d['session_id']==sid
            and time.time()-epoch(d['ts'])<6 and d['power']['quality']=='VALID'
            and d['power']['output'] in ('ON','OFF') and d['camera']['state']=='ONLINE'
            and (target=='OFF' or (d['sensor_link']=='ONLINE' and
                 all(s['state']=='DRY' for s in d['sensors'].values()))))

    def finish(self,state):
        if self.pending:
            audit=getattr(self.app.state,'field_audit',None)
            if audit:audit.finish(self.pending['command_id'],state)
            self.pending['state']=state
            self.pending=None
            self.auth=None

    def expire(self):
        if self.pending and time.time()>=epoch(self.pending['expires_at']):
            self.finish('UNKNOWN' if self.pending['state']=='SENT' else 'EXPIRED')

    def update(self,msg):
        d=self.relay.state
        p=d['power']
        if not self.history or self.history[-1][1:]!=[p['meter_observed_at'],p['watts'],p['meter_quality']]:
            self.history.append([d['ts'],p['meter_observed_at'],p['watts'],p['meter_quality']])
        blocks=msg.get('blocks',{})
        self.blocks={k:blocks[k][:180] for k in ('common','on') if isinstance(blocks,dict) and isinstance(blocks.get(k),str)}
        self.enabled=msg.get('bench') is True
        self.expire()
        c=self.pending
        if not c:return None
        if c['session_id']!=d['session_id']:
            self.finish('UNKNOWN')
            return None
        result=msg.get('result')
        if c['state']=='SENT':
            if result and result['command_id']==c['command_id'] and result['state'] in (
                    'SUCCEEDED','FAILED','REJECTED','UNKNOWN','EXPIRED'):
                self.finish(result['state'])
            return None
        try:
            self.app.state.mobile.identify(self.auth)
        except HTTPException:
            self.finish('REJECTED')
            return None
        if not self.safe(c['session_id'],c['desired']):
            self.finish('REJECTED')
            return None
        c['state']='SENT'
        command=c.copy()
        if c['actor']=='guest':
            command['generation']=self.app.state.mobile.guests.generation
        return command

    def disconnect(self):
        self.enabled=False
        self.finish('UNKNOWN')
