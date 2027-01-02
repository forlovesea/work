"""Dedicated single-worker service. Keeps the MQTT service and database isolated."""
import argparse
import os
import secrets
import sqlite3
from contextlib import closing
from pathlib import Path

from fastapi import HTTPException
from . import journal
from .guest import Invitations
from .lab import laboratory
from .mobile import issue, USERS


class Audit:
    def __init__(self,path):
        self.path=path
        with closing(sqlite3.connect(path)) as db, db:
            db.execute('pragma journal_mode=WAL')
            db.execute('create table if not exists bench(id text primary key, desired text, result text, request_key text unique)')
            journal.initialize(db)
            db.execute("update bench set result='UNKNOWN' where result='PENDING'")

    def reserve(self,key,cmd,state):
        with closing(sqlite3.connect(self.path)) as db, db:
            try:
                db.execute("insert into bench values(?,?,'PENDING',?)",(cmd['command_id'],cmd['desired'],key))
            except sqlite3.IntegrityError:
                raise HTTPException(409)
            context=' / '.join(s+' '+state['sensors'][s]['state'] for s in ('S1','S2'))
            try:
                journal.append(db,cmd['command_id'],cmd['username'],cmd['owner'],cmd['reason'],context)
            except ValueError:
                raise HTTPException(422)

    def finish(self,key,state):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute('update bench set result=? where id=?',(state,key))


def gateway(folder):
    key=(folder/'station.key').read_text().strip()
    if len(key)<32:raise ValueError('Missing station credential')
    app=laboratory(folder/'phones',key,str(folder/'field.sqlite'))
    path=folder/'journal.sqlite'
    app.state.field_audit=Audit(path)
    import json
    names={role:json.loads((folder/'phones'/role).read_text()).get('name',role)
           for role in USERS if (folder/'phones'/role).exists()}
    journal.mount(app,path,names)
    guests=Invitations()
    def invite(role):
        if role=='guest':
            app.state.mobile.guests=guests
            return guests.issue()
        if isinstance(role,dict):
            slot=role.get('slot')
            if slot not in USERS:raise ValueError()
            if role.get('revoke') is True:
                issue(folder/'phones',slot,True)
                names.pop(slot,None)
                return 'revoked'
            if not role.get('code'):raise ValueError()
            value=issue(folder/'phones',slot,personal=role['code'],name=role.get('name'))
            names[slot]=role['name']
            return value
        return issue(folder/'phones',role,personal=secrets.token_urlsafe(24),name=role)
    from .field_push import install
    install(app)
    app.state.invite=invite
    app.state.invite_generation=guests.generation

    @app.get('/field-health')
    async def health():
        return dict(ok=True,online=app.state.relay.online())

    return app


def factory():
    return gateway(Path(os.environ.get('CHAMBER_FIELD_DIR','/var/lib/chamber-field')))


def initialize(folder):
    folder.mkdir(mode=0o700,parents=True,exist_ok=True)
    path=folder/'station.key'
    if not path.exists():
        with os.fdopen(os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600),'w') as f:
            f.write(secrets.token_urlsafe(32))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=['init','issue','revoke'])
    parser.add_argument('role',nargs='?',choices=USERS)
    args=parser.parse_args()
    root=Path(os.environ.get('CHAMBER_FIELD_DIR','/var/lib/chamber-field'))
    if args.action=='init':
        initialize(root)
    elif args.role:
        revoke=args.action=='revoke'
        print(issue(root/'phones',args.role,revoke,personal=None if revoke else secrets.token_urlsafe(24),name=args.role) or 'Revoked')
    else:
        parser.error('Specify phone role')
