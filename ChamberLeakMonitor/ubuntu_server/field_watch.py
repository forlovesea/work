"""Independent local watchdog. Only reads the field database. SMTP is explicitly configured."""
import concurrent.futures
import getpass
import json
import os
import re
import smtplib
import sqlite3
import ssl
import sys
import tempfile
import time
from contextlib import closing
from datetime import datetime,timezone
from email.message import EmailMessage
from pathlib import Path

ROOT=Path('/var/lib/chamber-field')
CONFIG=Path('/etc/chamber-watch.json')


def validate(c):
    if c['port'] not in (465,587) or not re.fullmatch(r'[a-zA-Z0-9.-]+',c['host']):
        raise ValueError('SMTP host or port')
    if not c['user'] or not c['password'] or not 1<=len(c['to'])<=20:
        raise ValueError('Credentials or recipients missing')
    for addr in [c['sender'],*c['to']]:
        if not re.fullmatch(r'[\w.%+-]+@[\w.-]+\.[a-zA-Z]{2,63}',addr,re.ASCII):
            raise ValueError('Invalid address')
    return c


def configure():
    import grp
    c=validate(dict(host=input('SMTP host: ').strip(),port=int(input('465 SSL / 587 STARTTLS: ')),
        sender=input('Sender: ').strip(),user=input('SMTP login: ').strip(),password=getpass.getpass('SMTP app password: '),
        to=list(dict.fromkeys(x.strip() for x in input('Recipients, comma separated: ').split(',')))))
    with tempfile.NamedTemporaryFile(dir=CONFIG.parent,mode='w',delete=False) as f:
        json.dump(c,f)
        os.fchown(f.fileno(),0,grp.getgrnam('chamberrelay').gr_gid)
        os.fchmod(f.fileno(),0o640)
    os.replace(f.name,CONFIG)


def send(c,to,label,ts):
    m=EmailMessage()
    m['From'],m['To']=c['sender'],to
    m['Subject']='[Chamber 01] '+label
    m.set_content(label+'\n'+datetime.fromtimestamp(ts,timezone.utc).isoformat()+
                  '\n현재 모의 센서 운용 중입니다. 담당자에게 연락해 실제 현장과 감시 장치를 확인하세요.')
    ctx=ssl.create_default_context()
    with (smtplib.SMTP_SSL(c['host'],465,timeout=10,context=ctx) if c['port']==465
          else smtplib.SMTP(c['host'],587,timeout=10)) as client:
        if c['port']==587:client.starttls(context=ctx)
        client.login(c['user'],c['password'])
        client.send_message(m)


class Watch:
    def __init__(self,root,recipients):
        self.source=root/'field.sqlite'
        self.to=recipients
        self.db=sqlite3.connect(root/'watch.sqlite')
        self.db.executescript("""
        create table if not exists flags(k text primary key,started real,due real);
        create table if not exists queue(id integer primary key,addr text,label text,ts real,due real,tries integer default 0,sent real);
        create table if not exists cursor(pos integer);
        """)
        self.pool=concurrent.futures.ThreadPoolExecutor(max_workers=5)
        self.running={}

    def enqueue(self,label,now):
        print('ALARM',label,flush=True)
        self.db.executemany('insert into queue(addr,label,ts,due) values(?,?,?,?)',
                            [(addr,label,now,now) for addr in self.to])

    def condition(self,key,value,label,now,grace,period):
        row=self.db.execute('select started,due from flags where k=?',(key,)).fetchone()
        if value is None:
            if not row:return
            # Losing telemetry must never silence a previous leak.
            value=True
            label+=' · 복구 미확인'
        if not value:
            if row and row[1]>row[0]+grace:self.enqueue(label+' · 복구 확인',now)
            self.db.execute('delete from flags where k=?',(key,))
            return
        start,due=row or (now,now+grace)
        if now>=due:
            self.enqueue(label if due==start+grace else label+' · 지속',now)
            due=now+period
        self.db.execute('insert or replace into flags values(?,?,?)',(key,start,due))

    def check(self,now):
        states={}
        with self.db:
            try:
                with closing(sqlite3.connect(self.source.as_uri()+'?mode=ro',uri=True,timeout=1)) as src:
                    src.execute('begin')
                    row=src.execute("select payload from relay_records where kind='snapshot' and id='CHAMBER_01'").fetchone()
                    pos=self.db.execute('select pos from cursor').fetchone()
                    # On first installation check current state rather than replaying historical tests.
                    last=src.execute("select coalesce(max(rowid),0) from relay_records where kind='event'").fetchone()[0]
                    if pos and pos[0]<=last:
                        for _,payload in src.execute("select rowid,payload from relay_records where kind='event' and rowid>? order by rowid",(pos[0],)):
                            e=json.loads(payload)
                            if e['type']=='LEAK_DETECTED':
                                self.condition(e['sensor_id'],True,e['sensor_id']+' 모의 누수',now,0,120)
                    self.db.execute('delete from cursor')
                    self.db.execute('insert into cursor values(?)',(last,))
                    if row:
                        d=json.loads(row[0])['data']
                        age=now-datetime.fromisoformat(d['ts'].replace('Z','+00:00')).timestamp()
                        if -3<=age<=10 and d['sensor_link']=='ONLINE':
                            states={k:d['sensors'][k]['state'] for k in ('S1','S2')}
            except (sqlite3.Error,OSError,KeyError,ValueError,TypeError):
                states={}
            for k in ('S1','S2'):
                self.condition(k,{'WET':True,'DRY':False}.get(states.get(k)),k+' 모의 누수',now,0,120)
            self.condition('LOSS',any(states.get(k) not in ('DRY','WET') for k in ('S1','S2')),
                           '감시 장애 · 서버, 노트북 또는 센서 상태 미확인',now,20,300)

    def dispatch(self,c,now,deliver=send):
        with self.db:
            for key,f in list(self.running.items()):
                if not f.done():continue
                del self.running[key]
                if f.exception():
                    print('SMTP failed',key,type(f.exception()).__name__,flush=True)
                    self.db.execute('update queue set tries=tries+1,due=?+min(300,10*(1<<min(tries,5))) where id=?',(now,key))
                else:
                    print('SMTP accepted',key,flush=True)
                    self.db.execute('update queue set sent=? where id=?',(now,key))
            for key,addr,label,ts in self.db.execute('select id,addr,label,ts from queue where sent is null and due<=? order by due,id limit 50',(now,)):
                if len(self.running)>=5:break
                if key not in self.running and addr in self.to:
                    self.running[key]=self.pool.submit(deliver,c,addr,label,ts)


if __name__=='__main__':
    if sys.argv[1:]==['configure']:
        configure()
        sys.exit()
    c=validate(json.loads(CONFIG.read_text()))
    if sys.argv[1:]==['test']:
        for addr in c['to']:send(c,addr,'경보 전달 시험 · 실제 누수 아님',time.time())
        print('SMTP accepted',len(c['to']))
    elif sys.argv[1:]==['run']:
        watch=Watch(ROOT,c['to'])
        while True:
            watch.check(time.time())
            watch.dispatch(c,time.time())
            time.sleep(1)
    else:sys.exit('configure | test | run')
