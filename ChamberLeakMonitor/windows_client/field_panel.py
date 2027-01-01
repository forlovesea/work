import json
import os
import time
import uuid
from pathlib import Path
import tkinter as tk
from tkinter import ttk,messagebox,simpledialog

from .field import Incidents,Plug
from .station import Station

EMPTY=dict(output='UNKNOWN',watts=None,meter_quality='UNKNOWN',meter_observed_at=None,last_watts=None,quality='UNKNOWN')


class Panel:
    def __init__(self,book,private,db=None):
        if db is None:
            folder=Path(os.environ['LOCALAPPDATA'])/'ChamberLeakMonitor'
            folder.mkdir(exist_ok=True)
            db=folder/'field-test.sqlite'
        self.events=Incidents(db)
        self.private=private
        self.plug=self.station=self.pending=None
        self.last_offer=0
        self.busy=False
        page=ttk.Frame(book,padding=12)
        book.add(page,text=' P110M · 누수 모의 시험 ')
        def row():
            box=ttk.Frame(page)
            box.pack(fill='x',pady=4)
            return box
        def entry(box,name,secret=False,width=17):
            ttk.Label(box,text=name).pack(side='left',padx=3)
            w=ttk.Entry(box,show='*' if secret else '',width=width)
            w.pack(side='left',padx=2)
            return w
        def button(box,text,cmd):
            w=ttk.Button(box,text=text,command=cmd)
            w.pack(side='left',padx=3)
            return w
        ttk.Label(row(),text='실제 P110M  /  모의 센서 S1·S2  /  펌프 연결 금지',foreground='#a32010').pack(side='left')
        r=row()
        self.ip=entry(r,'플러그 IPv4')
        self.user=entry(r,'TP-Link ID',width=22)
        self.password=entry(r,'암호',True)
        self.connect=button(r,'조회 시작',self.toggle)
        self.power=ttk.Label(row(),text='미연결',font=('Malgun Gothic',13,'bold'))
        self.power.pack(side='left')
        self.detail=ttk.Label(row())
        self.detail.pack(side='left')
        r=row()
        self.test=tk.BooleanVar(value=False)
        ttk.Checkbutton(r,text='승인된 비모터 시험 부하만 연결함',variable=self.test,command=self.disarm).pack(side='left')
        self.on=button(r,'시험 ON',lambda:self.command('ON'))
        self.off=button(r,'시험 OFF',lambda:self.command('OFF'))
        self.result=ttk.Label(r,text='읽기 전용')
        self.result.pack(side='left')
        r=row()
        for i in range(2):
            ttk.Label(r,text=f'가상 S{i+1}').pack(side='left')
            for state in ['DRY','WET','UNKNOWN']:
                button(r,state,lambda n=i,v=state:self.sensor(n,v))
        self.banner=ttk.Label(row(),text='센서 미확인')
        self.banner.pack(side='left')
        self.list=tk.Listbox(page,height=4,exportselection=False)
        self.list.pack(fill='x')
        self.keys=[]
        r=row()
        button(r,'선택 경보 확인',lambda:self.action(False))
        button(r,'복구 건 종료',lambda:self.action(True))
        button(r,'이력 보기',self.history)
        ttk.Label(r,text='누수 발생 0.3초 · 정상 복귀 3초 · 자동 전원 전환 없음').pack(side='left')
        r=row()
        self.host=entry(r,'시험 WSS 주소:포트',width=22)
        self.token=entry(r,'station 토큰',True)
        self.ws=button(r,'WSS 연결',self.link)
        self.ws_status=ttk.Label(row(),text='선택 사항 · 격리 시험 Relay에만 연결')
        self.ws_status.pack(side='left')

    def history(self):
        win=tk.Toplevel()
        win.title('시험 이력 · UTC')
        box=tk.Listbox(win,width=100,height=18)
        box.pack(fill='both',expand=True)
        for ts,text in self.events.db.execute('select * from audit order by rowid desc limit 500'):
            box.insert('end',ts+'  '+text)

    def link(self):
        if self.station:
            self.station.stop.set()
            self.station=None
            self.ws.configure(text='WSS 연결')
            self.ws_status.configure(text='WSS 중지')
            return
        try:
            self.station=Station(self.host.get().strip(),self.token.get().strip())
        except ValueError:
            self.ws_status.configure(text='시험 주소 및 토큰 확인')
            return
        self.token.delete(0,'end')
        self.station.worker.start()
        self.ws.configure(text='WSS 종료')

    def sensor(self,i,value):
        self.events.request(i,value,time.monotonic())
        if value!='DRY':
            self.disarm()

    def action(self,close):
        idx=self.list.curselection()
        if idx:
            key=self.keys[idx[0]]
            (self.events.close if close else self.events.acknowledge)(key)

    def disarm(self):
        if self.plug:self.plug.permit.clear()

    def toggle(self):
        if self.pending or self.busy:return
        self.test.set(False)
        if self.plug:
            self.disarm()
            self.plug.stop.set()
            self.plug=None
            self.connect.configure(text='조회 시작')
            self.result.configure(text='연결 종료 · 출력 유지')
        else:
            ip=self.ip.get().strip()
            if not self.private(ip) or not self.user.get().strip() or not self.password.get():
                self.result.configure(text='주소·계정 확인')
                return
            self.plug=Plug(ip,self.user.get().strip(),self.password.get())
            self.password.delete(0,'end')
            self.connect.configure(text='조회 종료')
            self.result.configure(text='읽기 전용')
        for box in (self.ip,self.user,self.password):
            box.configure(state='disabled' if self.plug else 'normal')

    def ready(self,target):
        if not self.plug or not self.test.get() or self.pending or self.plug.snapshot()['output']=='UNKNOWN':
            return False
        return target=='OFF' or (self.events.state==self.events.inputs==['DRY','DRY'] and not self.events.open())

    def command(self,target):
        if self.busy or not self.ready(target):return
        self.busy=True
        try:
            reason=simpledialog.askstring('시험 사유','전구 등 비모터 시험 부하만 허용 · 사유 입력')
            if not reason or not reason.strip():return
            if not messagebox.askyesno('실제 P110M 전환',f'{self.ip.get()} 실제 출력 {target}\n펌프가 분리된 상태를 직접 확인했습니까?',default='no'):return
            if not self.ready(target):return
            key=str(uuid.uuid4())
            if not self.events.reserve(key,target):return
            with self.events.db:self.events.log(f'{key} {reason.strip()[:120]}')
            self.pending=key
            self.plug.permit.set()
            self.plug.commands.put_nowait((key,target,time.monotonic()+10))
            self.result.configure(text=target+' PENDING')
        finally:
            self.busy=False

    def refresh(self,feed):
        now=time.monotonic()
        changes=self.events.tick(now)
        if any(v=='WET' for _,v in changes):self.banner.bell()
        rows=self.events.open()
        labels=[f'#{k} {s}  {ts}   '+('RECOVERED' if rec else 'OPEN')+('_ACKED' if ack else '_UNACKED')
                for k,s,ts,ack,rec in rows]
        if tuple(labels)!=self.list.get(0,'end'):
            self.keys=[row[0] for row in rows]
            self.list.delete(0,'end')
            for label in labels:self.list.insert('end',label)
        if self.plug and not self.plug.results.empty():
            key,result=self.plug.results.get_nowait()
            self.events.finish(key,result)
            self.pending=None
            self.test.set(False)
            self.disarm()
            self.result.configure(text=result)
        p=self.plug.snapshot() if self.plug else EMPTY
        if p['output']=='UNKNOWN':
            self.test.set(False)
            self.disarm()
        for b,t in ((self.on,'ON'),(self.off,'OFF')):
            b.configure(state='normal' if self.ready(t) and not self.busy else 'disabled')
        watts=p['watts'] if p['watts'] is not None else '--'
        self.power.configure(text=f"P110M   {p['output']}     {watts} W   /   {p['meter_quality']}   "+(self.plug.error if self.plug else ''))
        self.detail.configure(text=f"마지막 유효 측정   {p['last_watts'] if p['last_watts'] is not None else '--'} W   {p['meter_observed_at'] or ''}")
        s=self.events.state
        self.banner.configure(text=f'모의 S1 {s[0]}    S2 {s[1]}    미종료 {len(rows)}건   /   ON은 양쪽 DRY 및 경보 종료 후 가능',
                              foreground='#b3261e' if rows or 'WET' in s else '#164e63')
        frame=feed.current() if feed else None
        if feed:
            feed.telemetry=(now,json.dumps(dict(sensors=s,power=p,alarms=labels[:20],count=len(rows))).encode())
        if self.station:
            if changes or now-self.last_offer>=1:
                self.station.offer(s,p,frame[1] if frame and len(frame[1])<=262144 else None)
                self.last_offer=now
            self.ws_status.configure(text=self.station.status+' · 모의 누수 / 실제 P110M')

    def shutdown(self):
        if self.pending or self.busy:
            messagebox.showinfo('대기','전환 처리 결과를 확인한 뒤 종료하세요.')
            return False
        if self.station:self.station.stop.set()
        if self.plug:
            self.disarm()
            self.plug.stop.set()
        self.events.db.close()
        return True
