from pathlib import Path
import json,re
from wire import encode
from jsonschema import Draft202012Validator
root=Path(__file__).parent
def save(file,data):
    (root/file).write_text(json.dumps(data,indent=2,ensure_ascii=False),encoding='utf8')
def obj(**props):
    return dict(type='object',properties=props,required=list(props),additionalProperties=False)
def enum(*values):return dict(enum=list(values))
def infer(x):
    if isinstance(x,dict):return obj(**{k:infer(v) for k,v in x.items()})
    return dict(type={int:'integer',str:'string',bool:'boolean',float:'number'}[type(x)]) if x is not None else {}
def emit(name,schema,examples):
    schema['$schema']='https://json-schema.org/draft/2020-12/schema'
    Draft202012Validator.check_schema(schema)
    for x in examples:Draft202012Validator(schema).validate(x)
    save('schemas/'+name+'.v1.json',schema)
    save('fixtures/'+name+'.json',examples)
spec=(root.parent/'docs/SPEC.md').read_text(encoding='utf8')
def blocks(start,end):
    return [json.loads(x) for x in re.findall(r'```json\s*(.*?)```',spec.split(start)[1].split(end)[0],re.S)]
uart=blocks('### 6.2','### 6.3')[0]
sensor=obj(raw=enum(0,1),state=enum('UNKNOWN','DRY','WET'))
u=infer(uart)
uint=dict(type='integer',minimum=0,maximum=4294967295)
u['properties'].update(v=enum(1),type=enum('boot','event','status'),seq=uint,uptime_ms=uint,s1=sensor,s2=sensor)
frames=[dict(uart,seq=i,overflow=i==0,s2=dict(raw=int(s!='WET'),state=s)) for i,s in [(4294967294,'UNKNOWN'),(4294967295,'WET'),(0,'DRY')]]
emit('uart',u,frames)
(root/'fixtures/uart.bin').write_bytes(b''.join(map(encode,frames)))
(root/'fixtures/bad.bin').write_bytes(encode(uart).replace(b'DRY',b'WET'))
status,missing,zero,event,cmd,ack=blocks('### 9.2','### 9.3')
number=dict(type='number',minimum=0)
stamp=dict(type='string',format='date-time',pattern='Z$')
nullable=lambda t:dict(anyOf=[t,dict(type='null')])
meter=dict(watts=nullable(number),meter_quality=enum('VALID','UNKNOWN','STALE','UNAVAILABLE','UNSUPPORTED'),meter_observed_at=nullable(stamp))
rule={'if':dict(properties=dict(meter_quality=enum('VALID'))),'then':dict(properties=dict(watts=number,meter_observed_at=stamp)),'else':dict(properties=dict(watts=dict(type='null')))}
power=obj(output=enum('ON','OFF','UNKNOWN'),quality=enum('VALID','UNKNOWN','UNAVAILABLE','STALE'),**meter)
power['properties']['last_watts']=nullable(number)
power.update(rule)
samples=[status['power'],zero,missing]+[dict(missing,meter_quality=q) for q in ['UNKNOWN','STALE','UNSUPPORTED']]
emit('power',power,samples)
ss=infer(status)
ss['properties'].update(v=enum(1),power=power,sensors=obj(S1=sensor,S2=sensor),ts=stamp,state_seq=dict(type='integer',minimum=0))
ss['properties']['capabilities']['properties']['power_meter']=nullable(dict(type='boolean'))
emit('status',ss,[dict(status,power=p,state_seq=i,mode='simulator') for i,p in enumerate(samples)])
for name,x in [('event',event),('event_ack',dict(v=1,device_id=event['device_id'],event_id=event['event_id'],stored=True)),('command',cmd),('power_ack',ack),('video_request',dict(v=1,device_id=cmd['device_id'],session_id=cmd['session_id'],ts=cmd['issued_at'],action='open',video_session_id=cmd['command_id'],expires_at=cmd['expires_at']))]:
    schema=infer(x)
    fields=schema['properties']
    fields['v']=enum(1)
    for k in ('ts','issued_at','expires_at'):
        if k in fields:fields[k]=stamp
    if 'desired' in fields:fields['desired']=enum('ON','OFF')
    cases=[x]
    if name=='command':cases.extend([x,dict(x,expires_at=x['issued_at'])])
    if name=='power_ack':
        fields.update(meter)
        schema.update(rule)
        cases.append(dict(x,state='FAILED',observed_output='ON',result_code='READBACK_MISMATCH'))
    emit(name,schema,cases)
for name in ['rest','ws']:
    data=dict(v=1,revision=1,data=status)
    if name=='ws':data['type']='state'
    schema=infer(data)
    schema['properties']['data']=ss
    emit(name,schema,[data])
