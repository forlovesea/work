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
from .journal import amend,desktop,records

EMPTY=dict(output='UNKNOWN',watts=None,meter_quality='UNKNOWN',meter_observed_at=None,last_watts=None,quality='UNKNOWN')


POWER_COLORS={
    'ON':('#BCEACB','#14532D','#E5E7EB'),
    'OFF':('#FFC7C7','#821D2A','#E5E7EB'),
    'UNKNOWN':('#E5E7EB','#374151','#E5E7EB'),
}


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
        self.next_warning=0
        self.last_healthy=time.monotonic()
        self.next_fault=0
        self.keep_awake=False
        self.samples=self.events.recent()
        self.closing=False
        self.busy=False
        page=ttk.Frame(book,padding=12)
        book.add(page,text=' P110M · 누수 모의 ')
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
        r=row()
        ttk.Label(r,text='P110M',font=('Malgun Gothic',12,'bold')).pack(side='left',padx=4)
        self.power=tk.Label(r,text='전원 미확인',font=('Malgun Gothic',12,'bold'),
                            bg=POWER_COLORS['UNKNOWN'][0],fg=POWER_COLORS['UNKNOWN'][1],padx=12,pady=3)
        self.power.pack(side='left',padx=6)
        self.meter=ttk.Label(r,font=('Malgun Gothic',12,'bold'))
        self.meter.pack(side='left')
        self.detail=ttk.Label(row())
        self.detail.pack(side='left')
        r=row()
        self.allow=tk.BooleanVar(value=True)
        ttk.Checkbutton(r,text='원격 직접 제어 허용',variable=self.allow).pack(side='left')
        r=row()
        self.reason=entry(r,'제어 사유',width=26)
        button(r,'긴급 조치',self.urgent)
        def power_button(target):
            fill,ink,muted=POWER_COLORS[target]
            widget=tk.Button(r,text='전원 '+target,command=lambda:self.command(target),
                font=('Malgun Gothic',11,'bold'),width=9,pady=4,relief='flat',borderwidth=1,
                bg=muted,fg=ink,activebackground=fill,activeforeground=ink,
                disabledforeground='#667085',state='disabled',takefocus=True)
            widget.pack(side='left',padx=4)
            return widget
        self.on=power_button('ON')
        self.off=power_button('OFF')
        self.result=ttk.Label(r,text='')
        self.result.pack(side='left')
        r=row()
        for i in range(2):
            ttk.Label(r,text=f'가상 S{i+1}').pack(side='left')
            for state,label in [('WET','누수 발생'),('DRY','누수 해제'),('UNKNOWN','미확인')]:
                button(r,label,lambda n=i,v=state:self.sensor(n,v))
        button(r,'둘 다 정상',lambda:[self.sensor(i,'DRY') for i in range(2)])
        self.gates=ttk.Label(row(),wraplength=775,justify='left')
        self.gates.pack(side='left')
        r=row()
        self.sensor_labels=[ttk.Label(r,font=('Malgun Gothic',10,'bold')) for _ in range(2)]
        for label in self.sensor_labels:label.pack(side='left',padx=6)
        self.banner=ttk.Label(r,text='센서 상태 미확인')
        self.banner.pack(side='left')
        self.list=tk.Listbox(page,height=4,exportselection=False)
        self.list.pack(fill='x')
        self.keys=[]
        r=row()
        button(r,'선택 경보 확인',lambda:self.action(False))
        button(r,'복구 건 종료',lambda:self.action(True))
        button(r,'제어 로그',self.journal)
        button(r,'전체 이력',self.history)
        ttk.Label(r,text='누수 발생 0.3초 · 정상 복귀 3초 · 자동 전원 전환 없음').pack(side='left')
        r=row()
        self.host=entry(r,'Ubuntu 주소:포트',width=22)
        self.token=entry(r,'station 토큰',True)
        self.ws=button(r,'WSS 연결',self.link)
        graph=ttk.Frame(book,padding=14)
        book.add(graph,text=' 전력 이력 ')
        ttk.Label(graph,text='최근 300개 측정 · 약 10분 · 단위 W · 누락 구간은 선을 잇지 않음').pack()
        self.plot=tk.Canvas(graph,width=720,height=210,bg='#D9EFF2')
        self.plot.pack()
        self.records=tk.Listbox(graph,height=10)
        self.records.pack(fill='x')
        self.draw()
        self.ws_status=ttk.Label(row(),text='Ubuntu Relay · 영상 없이 연결할 때 WSS 연결 사용')
        self.ws_status.pack(side='left')

    def draw(self):
        self.plot.delete('all')
        self.records.delete(0,'end')
        peak=max([1]+[v for _,v,_,_ in self.samples if v is not None])
        self.plot.create_text(4,8,anchor='nw',text=f'{peak:.1f} W',fill='#153F50')
        prev=None
        for i,(ts,v,q,out) in enumerate(self.samples):
            self.records.insert(0,f"{ts}     {out}     {v if v is not None else '--'} W    {q}")
            point=(55+i*655/max(1,len(self.samples)-1),190-170*v/peak) if v is not None else None
            if point:
                x,y=point
                self.plot.create_oval(x-1,y-1,x+1,y+1,fill='#16788A',outline='')
                if prev and (datetime.fromisoformat(ts[:-1])-datetime.fromisoformat(self.samples[i-1][0][:-1])).total_seconds()<5:
                    self.plot.create_line(*prev,*point,fill='#16788A',width=2)
            prev=point

    def urgent(self):
        self.reason.delete(0,'end')
        self.reason.insert(0,'긴급 조치')

    def journal(self):
        from tkinter.scrolledtext import ScrolledText
        win=tk.Toplevel()
        win.title('제어 로그 · 현지 시각 · 최신순')
        box=tk.Listbox(win,width=98,height=14,exportselection=False)
        box.pack(fill='both',expand=True)
        detail=ScrolledText(win,height=7,width=80,wrap='word')
        detail.pack(fill='x')
        rows=[]
        offset=0
        def selected(event=None):
            detail.configure(state='normal')
            detail.delete('1.0','end')
            if box.curselection():
                item=rows[box.curselection()[0]]
                detail.insert('end',f"명령 ID {item['id']}   /   {item['context']}\n")
                for ts,actor,event,reason in self.events.db.execute(
                    'select ts,actor,event,reason from control_log where id=? order by revision',(item['id'],)):
                    detail.insert('end',f'{stamp(ts)}   {actor}   {event}   {reason}\n')
            detail.configure(state='disabled')
        def stamp(ts):
            return datetime.fromisoformat(ts.replace('Z','+00:00')).astimezone().strftime('%Y-%m-%d %H:%M:%S')
        def load(pos):
            nonlocal offset
            page=records(self.events.db,pos,limit=100)
            if not page and pos:return
            offset=pos
            rows[:]=page
            box.delete(0,'end')
            for r in rows:
                box.insert('end',f"{stamp(r['ts'])}   {r['event']}   {r['desired']}   {r['result']}   {r['actor']}   {r['reason']}")
            if rows:box.selection_set(0)
            selected()
        def change():
            if not box.curselection():return
            r=rows[box.curselection()[0]]
            if not r['editable']:return messagebox.showinfo('수정','해당 명령의 가장 최근 기록을 선택하세요.',parent=win)
            value=simpledialog.askstring('사유 수정','새 사유 입력 · 원문 보존 · 전원 전환 없음',initialvalue=r['reason'],parent=win)
            if value is None:return
            try:amend(self.events.db,r['id'],r['revision'],value,desktop())
            except ValueError as exc:return messagebox.showerror('수정 실패',str(exc),parent=win)
            load(0)
        box.bind('<<ListboxSelect>>',selected)
        for label,fn in [('최신 기록',lambda:load(0)),('이전',lambda:load(max(0,offset-100))),('다음',lambda:load(offset+100)),('사유 수정',change)]:
            ttk.Button(win,text=label,command=fn).pack(side='left')
        load(0)

    def history(self):
        win=tk.Toplevel()
        win.title('전원 이력 · UTC')
        box=tk.Listbox(win,width=100,height=18)
        box.pack(fill='both',expand=True)
        for ts,text in self.events.db.execute('select * from audit order by rowid desc limit 500'):
            box.insert('end',ts+'  '+text)

    def link(self):
        if self.station:
            self.station.request_stop()
            self.station=None
            self.ws.configure(text='WSS 연결')
            self.ws_status.configure(text='WSS 중지')
            return
        try:
            self.station=Station(self.host.get().strip(),self.token.get().strip())
        except ValueError:
            self.ws_status.configure(text='Ubuntu 주소 및 토큰 확인')
            return
        self.station.worker.start()
        self.ws.configure(text='WSS 종료')
        return True

    def sensor(self,i,value):
        self.events.request(i,value,time.monotonic())
        note={'WET':'발생 확인 중 (0.3초)','DRY':'해제 확인 중 (3초)','UNKNOWN':'미확인'}[value]
        self.result.configure(text=f'S{i+1} {note}')

    def action(self,close):
        idx=self.list.curselection()
        if not idx:
            self.result.configure(text='경보를 먼저 선택하세요')
            return
        key=self.keys[idx[0]]
        (self.events.close if close else self.events.acknowledge)(key)
        if close and any(row[0]==key for row in self.events.open()):
            self.result.configure(text='정상 복구와 경보 확인 필요')
        else:
            self.result.configure(text='경보 종료됨' if close else '경보 확인됨')

    def disarm(self):
        if self.plug:self.plug.permit.clear()

    def toggle(self):
        if self.pending or self.busy:return
        if self.plug:
            self.disarm()
            self.plug.request_stop()
            self.plug=None
            self.connect.configure(text='조회 시작')
            self.result.configure(text='연결 종료 · 전원 유지')
        else:
            ip=self.ip.get().strip()
            if not self.private(ip) or not self.user.get().strip() or not self.password.get():
                self.result.configure(text='주소·계정 확인')
                return
            self.plug=Plug(ip,self.user.get().strip(),self.password.get())
            self.connect.configure(text='조회 종료')
            self.result.configure(text='')
        for box in (self.ip,self.user,self.password):
            box.configure(state='disabled' if self.plug else 'normal')

    def ready(self,target):
        if not self.plug or self.pending:
            return False
        p=self.plug.snapshot()
        return p['quality']=='VALID' and (p['output'],target) in (('ON','OFF'),('OFF','ON'))

    def command(self,target,remote=None):
        if self.closing or self.busy or not self.ready(target):return
        self.busy=True
        try:
            reason=(remote['reason'] if remote else self.reason.get()).strip()
            if not 1<=len(reason)<=100 or not reason.isprintable():
                self.result.configure(text='사유 1~100자 필요')
                return
            if not remote and target=='OFF':
                if not messagebox.askyesno('전원 OFF 확인',
                    f'P110M에 연결된 장치의 전원을 끄시겠습니까?\n\n사유  {reason}',
                    default='no',icon='warning',parent=self.off.winfo_toplevel()):
                    self.result.configure(text='OFF 취소됨')
                    return
                if not self.ready(target):return
            expires=time.monotonic()+10
            if remote:
                if not self.station or not self.station.connected or not self.allow.get() or self.station.sid!=remote['session_id']:return
                expires=min(expires,time.monotonic()+datetime.fromisoformat(remote['expires_at'].replace('Z','+00:00')).timestamp()-time.time())
                if expires<=time.monotonic():return
            key=remote['command_id'] if remote else str(uuid.uuid4())
            actor=remote.get('username',remote['actor']) if remote else desktop()
            owner=remote.get('owner',actor) if remote else actor
            if not self.events.reserve(key,target,actor,owner,reason):return
            if not remote:self.reason.delete(0,'end')
            self.guest_pending=bool(remote and remote['actor']=='guest')
            self.pending=key
            for button in (self.on,self.off):
                button.configure(state='disabled',bg='#E5E7EB')
            self.remote=self.station if remote else None
            self.plug.permit.set()
            self.plug.commands.put_nowait((key,target,expires))
            self.result.configure(text=target+' PENDING')
        finally:
            self.busy=False

    def receive(self,st,cmd):
        try:
            if (self.station is st and st.bench and st.connected and self.allow.get()
                and (cmd['actor']=='operator' or (cmd['actor']=='guest' and cmd.get('generation')
                     and cmd['generation']==getattr(st,'shared_generation',None)))
                and cmd['session_id']==st.sid
                and cmd['desired'] in ('ON','OFF') and str(uuid.UUID(cmd['command_id']))==cmd['command_id']
                and isinstance(cmd['reason'],str) and len(cmd['reason'])<=100
                and 0<datetime.fromisoformat(cmd['expires_at'].replace('Z','+00:00')).timestamp()-time.time()<=11):
                self.command(cmd['desired'],cmd)
            if self.pending!=cmd['command_id']:
                st.result=dict(command_id=cmd['command_id'],state='REJECTED')
        except (TypeError,ValueError,KeyError,AttributeError):
            pass

    def collect_result(self):
        if self.plug and not self.plug.results.empty():
            key,result=self.plug.results.get_nowait()
            self.complete(key,result)

    def complete(self,key,result):
        self.events.finish(key,result)
        if self.remote:
            self.remote.result=dict(command_id=key,state=result)
            self.remote=None
        self.pending=None
        self.guest_pending=False
        self.disarm()
        self.result.configure(text=result)

    def refresh(self,feed):
        now=time.monotonic()
        changes=self.events.tick(now)
        rows=self.events.open()
        # Require explicit acknowledgement for the local reminder, even after restart.
        if any(v=='WET' for _,v in changes) or (now>=self.next_warning and any(not ack and not rec for _,_,_,ack,rec in rows)):
            self.banner.bell()
            self.next_warning=now+30
        active=bool(self.station or feed)
        if active!=self.keep_awake and os.name=='nt' and self.events.path!=':memory:':
            import ctypes
            flags=0x80000000 | int(active)
            if ctypes.windll.kernel32.SetThreadExecutionState(ctypes.c_uint32(flags)):
                self.keep_awake=active
        if not active or (self.station and self.station.connected and 'UNKNOWN' not in self.events.state):
            self.last_healthy=now
            self.next_fault=0
        fault=active and now-self.last_healthy>=30
        if fault and now>=self.next_fault:
            self.banner.bell()
            with self.events.db:self.events.log('WATCH: sensor or WSS unavailable')
            self.next_fault=now+300
        labels=[f'#{k} {s}  {ts}   '+('RECOVERED' if rec else 'OPEN')+('_ACKED' if ack else '_UNACKED')
                for k,s,ts,ack,rec in rows]
        if tuple(labels)!=self.list.get(0,'end'):
            idx=self.list.curselection()
            selected=self.keys[idx[0]] if idx else None
            self.keys=[row[0] for row in rows]
            self.list.delete(0,'end')
            for label in labels:self.list.insert('end',label)
            if selected in self.keys:self.list.selection_set(self.keys.index(selected))
        self.collect_result()
        p=self.plug.snapshot() if self.plug else EMPTY
        if self.plug and now-self.last_sample>=2:
            self.events.sample(p)
            self.samples=self.events.recent()
            self.last_sample=now
            self.draw()
        if p['output']=='UNKNOWN':
            self.disarm()
        available=None
        if not (self.busy or self.pending or self.closing) and p['quality']=='VALID':
            available={'ON':'OFF','OFF':'ON'}.get(p['output'])
        for b,t in ((self.on,'ON'),(self.off,'OFF')):
            enabled=t==available
            b.configure(state='normal' if enabled else 'disabled',bg=POWER_COLORS[t][0 if enabled else 2])
        watts=p['watts'] if p['watts'] is not None else '--'
        output=p['output']
        fill,ink,_=POWER_COLORS.get(output,POWER_COLORS['UNKNOWN'])
        self.power.configure(text='전원 '+(output if output in ('ON','OFF') else '미확인'),bg=fill,fg=ink)
        self.meter.configure(text=f"{watts} W   /   {p['meter_quality']}   "+(self.plug.error if self.plug else ''))
        self.detail.configure(text=f"마지막 유효 측정   {p['last_watts'] if p['last_watts'] is not None else '--'} W   {p['meter_observed_at'] or ''}")
        s=self.events.state
        for i,label in enumerate(self.sensor_labels):
            name,color={'DRY':('정상','#167548'),'WET':('누수 발생','#B3261E')}.get(s[i],('센서 상태 미확인','#AB5100'))
            label.configure(text=f'모의 S{i+1}  {name}',foreground=color)
        self.banner.configure(text=('감시 장애 · ' if fault else '')+f'미종료 {len(rows)}건   /   누수와 수동 전원 제어 독립',
                              foreground='#b3261e' if fault or rows or 'WET' in s else '#164e63')
        frame=feed.current() if feed else None
        common=[]
        if not self.plug:common.append('P110M 조회 시작')
        elif p['output']=='UNKNOWN':common.append('플러그 전원 확인 대기')
        if self.pending or self.busy:common.append('명령 처리 중')
        remote=common.copy()
        if not self.allow.get():remote.append('원격 직접 제어 허용 체크')
        if not self.station or not self.station.connected:remote.append('TLS 연결 대기')
        local=' · '.join(common) or (f'전원 {available} 가능 · 사유 입력 후 실제 전원 전환' if available else '전원 확인 중')
        self.gates.configure(text=local+'\n원격  '+(' · '.join(remote) or '요청 수신 가능'))
        if feed:
            feed.telemetry=(now,json.dumps(dict(sensors=s,power=p,alarms=labels[:20],count=len(rows),samples=[x[1] for x in self.samples[-90:]])).encode())
        if self.station:
            st=self.station
            st.blockers={'common':' · '.join(remote),'on':''}
            st.bench=not remote and available is not None
            if not self.busy and not st.incoming.empty():
                cmd=st.incoming.get_nowait()
                self.banner.after_idle(self.receive,st,cmd)
            if changes or now-self.last_offer>=1:
                self.station.feed=feed
                self.station.offer(s,p,frame[1] if frame and len(frame[1])<=262144 else None)
                self.last_offer=now
            self.ws_status.configure(text=self.station.status+' · 모의 누수 / 실제 P110M')

    def shutdown(self):
        if not self.closing and (self.pending or self.busy):
            messagebox.showinfo('대기','전환 처리 결과를 확인한 뒤 종료하세요.')
            return False
        if self.station:self.station.stop.set()
        if self.plug:
            self.disarm()
            self.plug.stop.set()
        if self.keep_awake:
            import ctypes
            ctypes.windll.kernel32.SetThreadExecutionState(ctypes.c_uint32(0x80000000))
        self.events.db.close()
        return True
