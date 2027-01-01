import json
from datetime import datetime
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
        self.remote=None
        self.last_sample=0
        self.samples=self.events.recent()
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
        self.armed_until=0
        self.test=tk.BooleanVar(value=False)
        ttk.Checkbutton(r,text='비모터 시험 부하 확인 (10분)',variable=self.test,command=self.arm).pack(side='left')
        self.allow=tk.BooleanVar(value=False)
        ttk.Checkbutton(r,text='원격 요청 수신',variable=self.allow).pack(side='left')
        self.on=button(r,'시험 ON',lambda:self.command('ON'))
        self.off=button(r,'시험 OFF',lambda:self.command('OFF'))
        self.result=ttk.Label(r,text='읽기 전용')
        self.result.pack(side='left')
        r=row()
        for i in range(2):
            ttk.Label(r,text=f'가상 S{i+1}').pack(side='left')
            for state in ['DRY','WET','UNKNOWN']:
                button(r,state,lambda n=i,v=state:self.sensor(n,v))
        button(r,'둘 다 DRY',lambda:[self.sensor(i,'DRY') for i in range(2)])
        self.gates=ttk.Label(row(),wraplength=775,justify='left')
        self.gates.pack(side='left')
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
        graph=ttk.Frame(book,padding=14)
        book.add(graph,text=' 전력 이력 ')
        ttk.Label(graph,text='최근 300개 측정 · 약 10분 · 단위 W · 누락 구간은 선을 잇지 않음').pack()
        self.plot=tk.Canvas(graph,width=720,height=210,bg='#112336')
        self.plot.pack()
        self.records=tk.Listbox(graph,height=10)
        self.records.pack(fill='x')
        self.draw()
        self.ws_status=ttk.Label(row(),text='선택 사항 · 격리 시험 Relay에만 연결')
        self.ws_status.pack(side='left')

    def draw(self):
        self.plot.delete('all')
        self.records.delete(0,'end')
        peak=max([1]+[v for _,v,_,_ in self.samples if v is not None])
        self.plot.create_text(4,8,anchor='nw',text=f'{peak:.1f} W',fill='white')
        prev=None
        for i,(ts,v,q,out) in enumerate(self.samples):
            self.records.insert(0,f"{ts}     {out}     {v if v is not None else '--'} W    {q}")
            point=(55+i*655/max(1,len(self.samples)-1),190-170*v/peak) if v is not None else None
            if point:
                x,y=point
                self.plot.create_oval(x-1,y-1,x+1,y+1,fill='#58efd2',outline='')
                if prev and (datetime.fromisoformat(ts[:-1])-datetime.fromisoformat(self.samples[i-1][0][:-1])).total_seconds()<5:
                    self.plot.create_line(*prev,*point,fill='#58efd2',width=2)
            prev=point

    def history(self):
        win=tk.Toplevel()
        win.title('시험 이력 · UTC')
        box=tk.Listbox(win,width=100,height=18)
        box.pack(fill='both',expand=True)
        for ts,text in self.events.db.execute('select * from audit order by rowid desc limit 500'):
            box.insert('end',ts+'  '+text)

    def link(self):
        if self.station:
            self.allow.set(False)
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

    def arm(self):
        self.disarm()
        self.armed_until=time.monotonic()+600 if self.test.get() else 0

    def action(self,close):
        idx=self.list.curselection()
        if not idx:
            self.result.configure(text='경보를 먼저 선택하세요')
            return
        key=self.keys[idx[0]]
        (self.events.close if close else self.events.acknowledge)(key)
        if close and any(row[0]==key for row in self.events.open()):
            self.result.configure(text='DRY 복구와 경보 확인 필요')
        else:
            self.result.configure(text='경보 종료됨' if close else '경보 확인됨')

    def disarm(self):
        if self.plug:self.plug.permit.clear()

    def toggle(self):
        if self.pending or self.busy:return
        self.test.set(False)
        self.allow.set(False)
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
        if not self.plug or not self.test.get() or time.monotonic()>=self.armed_until or self.pending or self.plug.snapshot()['output']=='UNKNOWN':
            return False
        return target=='OFF' or (self.events.state==self.events.inputs==['DRY','DRY'] and not self.events.open())

    def command(self,target,remote=None):
        if self.busy or not self.ready(target):return
        self.busy=True
        try:
            reason=remote['reason'] if remote else simpledialog.askstring('시험 사유','전구 등 비모터 시험 부하만 허용 · 사유 입력')
            if not reason or not reason.strip():return
            origin=('원격 operator 요청 · '+reason+chr(10)) if remote else ''
            if not messagebox.askyesno('실제 P110M 전환',origin+f'{self.ip.get()} 실제 출력 {target}\n펌프가 분리된 상태를 직접 확인했습니까?',default='no'):return
            if not self.ready(target):return
            expires=time.monotonic()+10
            if remote:
                if not self.station or not self.station.connected or not self.allow.get() or self.station.sid!=remote['session_id']:return
                expires=min(expires,time.monotonic()+datetime.fromisoformat(remote['expires_at'].replace('Z','+00:00')).timestamp()-time.time())
                if expires<=time.monotonic():return
            key=remote['command_id'] if remote else str(uuid.uuid4())
            if not self.events.reserve(key,target):return
            with self.events.db:self.events.log(f'{key} {reason.strip()[:120]}')
            self.pending=key
            self.remote=self.station if remote else None
            self.plug.permit.set()
            self.plug.commands.put_nowait((key,target,min(expires,self.armed_until)))
            self.result.configure(text=target+' PENDING')
        finally:
            self.busy=False

    def receive(self,st,cmd):
        try:
            if (self.station is st and st.bench and st.connected and self.allow.get()
                and cmd['actor']=='operator' and cmd['session_id']==st.sid
                and cmd['desired'] in ('ON','OFF') and str(uuid.UUID(cmd['command_id']))==cmd['command_id']
                and isinstance(cmd['reason'],str) and len(cmd['reason'])<=100
                and 0<datetime.fromisoformat(cmd['expires_at'].replace('Z','+00:00')).timestamp()-time.time()<=11):
                self.command(cmd['desired'],cmd)
            if self.pending!=cmd['command_id']:
                st.result=dict(command_id=cmd['command_id'],state='REJECTED')
        except (TypeError,ValueError,KeyError,AttributeError):
            pass

    def refresh(self,feed):
        now=time.monotonic()
        changes=self.events.tick(now)
        if any(v=='WET' for _,v in changes):self.banner.bell()
        rows=self.events.open()
        labels=[f'#{k} {s}  {ts}   '+('RECOVERED' if rec else 'OPEN')+('_ACKED' if ack else '_UNACKED')
                for k,s,ts,ack,rec in rows]
        if tuple(labels)!=self.list.get(0,'end'):
            idx=self.list.curselection()
            selected=self.keys[idx[0]] if idx else None
            self.keys=[row[0] for row in rows]
            self.list.delete(0,'end')
            for label in labels:self.list.insert('end',label)
            if selected in self.keys:self.list.selection_set(self.keys.index(selected))
        if self.plug and not self.plug.results.empty():
            key,result=self.plug.results.get_nowait()
            self.events.finish(key,result)
            if self.remote:
                self.remote.result=dict(command_id=key,state=result)
                self.remote=None
            self.pending=None
            if result!='SUCCEEDED':self.test.set(False)
            self.disarm()
            self.result.configure(text=result)
        p=self.plug.snapshot() if self.plug else EMPTY
        if self.plug and now-self.last_sample>=2:
            self.events.sample(p)
            self.samples=self.events.recent()
            self.last_sample=now
            self.draw()
        if p['output']=='UNKNOWN' or now>=self.armed_until:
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
        common=[]
        if not self.plug:common.append('P110M 조회 시작')
        elif p['output']=='UNKNOWN':common.append('플러그 출력 확인 대기')
        if not self.test.get():common.append('비모터 시험 부하 확인 체크')
        if self.pending or self.busy:common.append('명령 처리 중')
        on=[]
        if self.events.inputs!=['DRY','DRY']:on.append('모의 입력을 확인하고 둘 다 DRY 선택')
        elif s!=['DRY','DRY']:on.append('DRY 복구 3초 대기')
        if rows:on.append(f'경보 {len(rows)}건 선택 → 확인 → 복구 건 종료')
        remote=common.copy()
        if not self.allow.get():remote.append('원격 요청 수신 체크')
        if not frame:remote.append('첫 탭에서 영상 연결')
        if not self.station or not self.station.connected:remote.append('TLS 연결 대기')
        local=' · '.join(common) or f'시험 부하 확인 유효 {max(0,int(self.armed_until-now))}초'
        self.gates.configure(text=local+'  /  ON '+(' · '.join(on) or '센서 조건 충족')+'\n원격  '+(' · '.join(remote) or '요청 수신 가능'))
        if feed:
            feed.telemetry=(now,json.dumps(dict(sensors=s,power=p,alarms=labels[:20],count=len(rows),samples=[x[1] for x in self.samples[-90:]])).encode())
        if self.station:
            st=self.station
            st.blockers={'common':' · '.join(remote),'on':' · '.join(on)}
            st.bench=not remote and self.ready('OFF')
            if not self.busy and not st.incoming.empty():
                cmd=st.incoming.get_nowait()
                self.banner.after_idle(self.receive,st,cmd)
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
