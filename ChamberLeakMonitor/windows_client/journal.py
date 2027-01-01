"""Append-only manual control reasons and revision history."""
from contextlib import closing
import getpass
import sqlite3

from fastapi import Header, HTTPException, Query


def desktop():
    return 'Windows / '+getpass.getuser()


def initialize(db):
    db.executescript("""
    create table if not exists control_log(
        revision integer primary key, id text not null references bench(id),
        ts text not null, event text not null, actor text not null,
        owner text not null, reason text not null, context text not null);
    create index if not exists control_changes on control_log(id,revision);
    """)


def append(db,key,actor,owner,reason,context,event='전원 제어'):
    from .field import utc
    if not isinstance(reason,str) or not 1<=len(reason.strip())<=100 or not reason.isprintable():
        raise ValueError('사유는 1~100자로 입력하세요.')
    db.execute('insert into control_log(id,ts,event,actor,owner,reason,context) values(?,?,?,?,?,?,?)',
               (key,utc(),event,actor,owner,reason.strip(),context))


def records(db,offset=0,owner=None,limit=10):
    cur=db.execute("""select c.*,b.desired,b.result,
        c.revision=(select max(revision) from control_log where id=c.id) as latest
        from control_log c join bench b on c.id=b.id
        order by revision desc limit ? offset ?""",(limit,offset))
    result=[]
    for values in cur:
        row=dict(zip((d[0] for d in cur.description),values))
        who=row.pop('owner')
        row['editable']=bool(row.pop('latest') and (owner is None or who==owner))
        result.append(row)
    return result


def amend(db,key,revision,reason,actor,owner=None):
    with db:
        db.execute('begin immediate')
        row=db.execute('select revision,owner,context from control_log where id=? order by revision desc limit 1',(key,)).fetchone()
        if not row or row[0]!=revision or (owner is not None and owner!=row[1]):
            raise ValueError('변경된 기록 또는 권한 없음 · 새로고침하세요.')
        append(db,key,actor,row[1],reason,row[2],'사유 수정')


def mount(app,path,names):
    def identity(header,author=None):
        role=app.state.mobile.identify(header)
        if role=='operator':
            name=names.get(role,role)
            return '앱 / '+name,'operator:'+name
        if role!='guest':raise HTTPException(403)
        tag=app.state.mobile.guests.tag(header)
        if author is not None and (not isinstance(author,str) or not 1<=len(author.strip())<=32 or not author.isprintable()):
            raise HTTPException(422)
        return '공용 / '+(author or '').strip()+' #'+tag,'guest:'+tag

    app.state.manual=identity

    @app.get('/mobile/v1/journal')
    async def read(authorization:str=Header(''),offset:int=Query(0,ge=0)):
        _,owner=identity(authorization)
        with closing(sqlite3.connect(path,timeout=1)) as db:
            return dict(items=records(db,offset,owner))

    @app.post('/mobile/v1/journal')
    async def write(body:dict,authorization:str=Header('')):
        actor,owner=identity(authorization,body.get('author') or '')
        try:
            with closing(sqlite3.connect(path,timeout=1)) as db:
                amend(db,str(body['id']),int(body['revision']),body['reason'],actor,owner)
        except (ValueError,TypeError,KeyError,OverflowError):
            raise HTTPException(409)
        return dict(ok=True)
