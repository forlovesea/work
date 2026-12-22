# -*- coding: utf-8 -*-
"""Rev 0.3 virtual CAN over localhost UDP. Python 3.10+, standard library only."""
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import socket, struct, time, csv, collections
from datetime import datetime
NODE=1
BASE={'HB':0x100,'HBR':0x110,'CMD':0x120,'ACK':0x140,'ALM':0x160,'STAT':0x180,'LIM':0x1a0,'THERM':0x1c0,'STATE':0x1e0,'REQ':0x200,'INFO':0x220}
IDS={v+NODE:k for k,v in BASE.items()}
TARGET=['','STAT','LIM','THERM','STATE','ALM','INFO']
RESULT=['Accepted','Unsupported','Invalid','Not ready','Interlock','Busy','Sequence conflict']
MODE=['초기','대기','충전','방전','보호/고장','Sleep','전원 OFF']
WARN=['셀 과전압','셀 저전압','팩 과전압','팩 저전압','충전 과전류','방전 과전류','충전 고온','충전 저온','방전 고온','방전 저온','SOC 낮음','셀 불균형','CAN 통신 이상']
PROT=['셀 과전압','셀 저전압','팩 과전압','팩 저전압','충전 과전류','방전 과전류','충전 고온','충전 저온','방전 고온','방전 저온','단락','ΔT 충전 차단','과부하 방전 차단','ΔT 방전 차단','만충 전압 차단']
FAULT=['전압 센서 이상','전류 센서 이상','온도 센서 이상','스위칭 소자 이상','메모리/설정 이상','내부 통신 이상','접점 불일치','기타 내부 고장','보호장치 고장','셀 전압 편차 이상','과방전 차단 후 임계전압 도달']
FIELDS={'STAT':[('팩 전압','V',100,48,0,655.34),('팩 전류','A',100,-5,-327.67,327.67),('SOC','%',2,80,0,100),('SOH','%',2,95,0,100),('잔여 용량','Ah',100,8,0,655.34)],'LIM':[('충전 전압 상한','V',100,53.5,0,655.34),('충전 전류 상한','A',100,5,0,655.34),('방전 전류 상한','A',100,10,0,655.34),('방전 전압 하한','V',100,43.2,0,655.34)],'THERM':[('최고 셀 전압','mV',1,3300,0,65534),('최저 셀 전압','mV',1,3000,0,65534),('최고 온도','°C',10,25,-3276.7,3276.7),('최저 온도','°C',10,20,-3276.7,3276.7)],'INFO':[('FW major','',1,1,0,254),('FW minor','',1,2,0,254),('FW patch','',1,3,0,254),('직렬 셀 수','',1,15,1,254),('정격 용량','Ah',100,10,0,655.34),('공칭 전압','V',100,48,0,655.34)]}
FMT={'STAT':'<HhBBH','LIM':'<HHHH','THERM':'<HHhh','INFO':'<BBBBHH'}
SIGNED={'STAT':{1},'THERM':{2,3}}
BYTE={'STAT':{2,3},'INFO':{0,1,2,3}}
def encode(name,vals):
    raw=[]
    for i,(v,field) in enumerate(zip(vals,FIELDS[name])):
        _,_,scale,_,lo,hi=field
        if v is None: raw.append(-32768 if i in SIGNED.get(name,set()) else 255 if i in BYTE.get(name,set()) else 65535)
        else:
            if not lo<=v<=hi: raise ValueError(field[0]+' 범위 오류')
            raw.append(round(v*scale))
    return struct.pack(FMT[name],*raw)
def decode(name,data):
    out=[]
    for i,(v,f) in enumerate(zip(struct.unpack(FMT[name],data),FIELDS[name])):
        bad=-32768 if i in SIGNED.get(name,set()) else 255 if i in BYTE.get(name,set()) else 65535
        x=v/f[2]; out.append(None if v==bad or not f[4]<=x<=f[5] else x)
    return out
def frame(name,data): return struct.pack('>H',BASE[name]+NODE)+data
def parse(packet):
    if len(packet)!=10: raise ValueError('가상 프레임 길이/DLC 오류')
    ident=struct.unpack('>H',packet[:2])[0]
    if ident not in IDS: raise ValueError('Unknown CAN ID')
    return IDS[ident],packet[2:]
def pad(*v): return bytes(v).ljust(8,b'\0')
def now(): return time.monotonic()
def mask(vs): return sum(1<<i for i,v in enumerate(vs) if v.get())
def active_names(value,names): return ', '.join(x for i,x in enumerate(names) if value&(1<<i)) or '없음'
class App:
    def __init__(self,root,title,port,peer):
        self.root=root; root.title(title); root.geometry('1120x820'); root.minsize(850,650)
        self.sock=socket.socket(socket.AF_INET,socket.SOCK_DGRAM); self.sock.bind(('127.0.0.1',port)); self.sock.setblocking(False); self.peer=('127.0.0.1',peer)
        self.count=collections.Counter(); self.records=collections.deque(maxlen=10000); self.error_until=0
        style=ttk.Style(root); style.theme_use('clam'); style.configure('TButton',padding=6); style.configure('TNotebook.Tab',padding=(14,8)); style.configure('TLabel',font=('Malgun Gothic',10)); root.option_add('*Font',('Malgun Gothic',10))
        top=tk.Frame(root,bg='#17334d',padx=16,pady=12); top.pack(fill='x'); tk.Label(top,text=title,fg='white',bg='#17334d',font=('Malgun Gothic',17,'bold')).pack(side='left'); self.ind=tk.Label(top,text='● 초기화',bg='#64748b',fg='white',padx=14,pady=7); self.ind.pack(side='right')
        self.status=tk.StringVar(value='가상 CAN / Node 1 / Rev 0.3'); ttk.Label(root,textvariable=self.status,padding=8).pack(fill='x')
        self.tabs=ttk.Notebook(root); self.tabs.pack(fill='both',expand=True,padx=10,pady=5)
        self.main=self.tab('운전 / 상태'); self.logtab=self.tab('CAN 로그'); self.log=ttk.Treeview(self.logtab,columns=('time','dir','id','data','note'),show='headings',height=18)
        for k,t,w in [('time','시각',115),('dir','방향',65),('id','CAN ID',85),('data','HEX Data',240),('note','내용',350)]: self.log.heading(k,text=t); self.log.column(k,width=w)
        sb=ttk.Scrollbar(self.logtab,command=self.log.yview); self.log.configure(yscrollcommand=sb.set); sb.pack(side='right',fill='y'); self.log.pack(fill='both',expand=True)
        bar=ttk.Frame(self.logtab); bar.pack(fill='x'); ttk.Button(bar,text='CSV 저장',command=self.save).pack(side='left'); ttk.Button(bar,text='로그 지우기',command=self.clear).pack(side='left'); self.pause=tk.BooleanVar(); ttk.Checkbutton(bar,text='화면 로그 일시정지',variable=self.pause).pack(side='left'); root.protocol('WM_DELETE_WINDOW',self.close)
    def tab(self,name): f=ttk.Frame(self.tabs,padding=10); self.tabs.add(f,text=name); return f
    def record(self,direction,name,data=b'',note=''):
        stamp=datetime.now().strftime('%H:%M:%S.%f')[:-3]; ident=f'0x{BASE[name]+NODE:03X}' if name in BASE else name; row=(stamp,direction,ident,data.hex(' ').upper(),note or name); self.records.append(row)
        if not self.pause.get():
            self.log.insert('', 'end',values=row); kids=self.log.get_children();
            if len(kids)>500: self.log.delete(kids[0])
            self.log.yview_moveto(1)
    def send(self,name,data):
        self.sock.sendto(frame(name,data),self.peer); self.count['TX']+=1; self.record('TX',name,data)
    def receive(self):
        for _ in range(200):
            try: p,addr=self.sock.recvfrom(1024)
            except (BlockingIOError, ConnectionResetError): break
            if addr!=self.peer: continue
            if p.startswith(b'!'): self.sideband(p); continue
            try:
                n,d=parse(p); self.handle(n,d); self.count['RX']+=1; self.record('RX',n,d)
            except (ValueError,struct.error) as e: self.count['ERR']+=1; self.error_until=now()+2; self.record('ERR','-',p,str(e))
    def sideband(self,p): pass
    def lamp(self,text,color): self.ind.configure(text='● '+text,bg=color)
    def clear(self): self.records.clear(); self.log.delete(*self.log.get_children())
    def save(self):
        path=filedialog.asksaveasfilename(defaultextension='.csv',filetypes=[('CSV','*.csv')]);
        if path:
            with open(path,'w',newline='',encoding='utf-8-sig') as f: w=csv.writer(f); w.writerow(['Time','Direction','CAN ID','Data','Note']); w.writerows(self.records)
    def close(self): self.sock.close(); self.root.destroy()
    def tick(self):
        self.receive(); self.run_cycle(); self.root.after(20,self.tick)
    def run(self): self.root.after(0,self.tick); self.root.mainloop()
class Rectifier(App):
    def __init__(self,root):
        super().__init__(root,'정류기 | 48V Battery CAN Monitor',39001,39002)
        self.power=None; self.side_time=0; self.link=tk.BooleanVar(value=True); self.hb_on=tk.BooleanVar(value=True); self.hb_counter=0; self.next_hb=0; self.rect_state=tk.StringVar(value='정상'); self.stamps={}; self.data={}; self.seq=0; self.pending=None; self.hb_sent=0; self.state_labels={}; self.fields={}; self.last_result=tk.StringVar(value='요청 대기'); self.query=tk.StringVar(value='INFO'); self.was_ready=False; self.last_link=True; self.hb_pending=None; self.hb_good=0; self.hb_last=None; self.hb_start=None; self.hb_rtt=None; self.hb_missed=0; self.hb_bad=0; self.hb_fault=False; self.bms_counter=None
        bar=ttk.LabelFrame(self.main,text='정류기 운전 / CAN 제어',padding=8); bar.pack(fill='x'); ttk.Checkbutton(bar,text='가상 케이블 연결',variable=self.link).grid(row=0,column=0); ttk.Checkbutton(bar,text='Heartbeat 송신',variable=self.hb_on).grid(row=0,column=1); ttk.Combobox(bar,textvariable=self.rect_state,values=['초기','정상','AC 정전','장애'],state='readonly',width=12).grid(row=0,column=2,padx=8)
        self.buttons=[]
        for j,(text,op,val) in enumerate([('충전 허가',1,1),('충전 금지',1,0),('방전 허가',2,1),('방전 금지',2,0),('경보 재평가',3,1)]):
            b=ttk.Button(bar,text=text,command=lambda o=op,v=val:self.request('CMD',o,v)); b.grid(row=1,column=j,padx=4,pady=6); self.buttons.append(b)
        ttk.Combobox(bar,textvariable=self.query,values=TARGET[1:],state='readonly',width=12).grid(row=2,column=0); self.query_button=ttk.Button(bar,text='즉시 조회',command=lambda:self.request('REQ',TARGET.index(self.query.get()))); self.query_button.grid(row=2,column=1); ttk.Label(bar,textvariable=self.last_result,wraplength=650).grid(row=3,column=0,columnspan=5,sticky='w',pady=5)
        layout=ttk.Frame(self.main); layout.pack(fill='both',expand=True)
        for j,n in enumerate(FIELDS):
            parent=layout if n in ('STAT','LIM') else self.tab('셀 / 온도' if n=='THERM' else '제품 정보'); g=ttk.LabelFrame(parent,text=n,padding=12); g.grid(row=0,column=j%2 if parent==layout else 0,sticky='nsew',padx=5,pady=5); parent.columnconfigure(j%2 if parent==layout else 0,weight=1); self.fields[n]=[]
            for i,(label,unit,*_) in enumerate(FIELDS[n]):
                v=tk.StringVar(value='—'); self.fields[n].append(v); ttk.Label(g,text=label).grid(row=i,column=0,sticky='w',pady=6); ttk.Label(g,textvariable=v,font=('Malgun Gothic',14,'bold'),foreground='#145b85').grid(row=i,column=1,padx=12,sticky='e'); ttk.Label(g,text=unit).grid(row=i,column=2)
        g=ttk.LabelFrame(self.main,text='운전 상태 / 접점',padding=10); g.pack(fill='x',pady=6); self.state_text=tk.StringVar(value='수신 대기'); ttk.Label(g,textvariable=self.state_text,wraplength=1000,justify='left').pack(anchor='w')
        alarm=self.tab('보호 / 경보 / 고장'); self.alarm_lamps={}
        for j,(name,labels) in enumerate([('Warning',WARN),('Protection',PROT),('Fault',FAULT)]):
            g=ttk.LabelFrame(alarm,text=name,padding=8); g.grid(row=0,column=j,sticky='nsew',padx=4); alarm.columnconfigure(j,weight=1); self.alarm_lamps[name]=[]
            for i,label in enumerate(labels):
                l=tk.Label(g,text=f'● {i:02d} {label}',anchor='w',fg='#64748b',bg='#f1f5f9',padx=5,pady=3); l.pack(fill='x',pady=2); self.alarm_lamps[name].append(l)
        diag=self.tab('통신 진단'); self.diag=tk.StringVar(); ttk.Label(diag,textvariable=self.diag,justify='left',font=('Consolas',12)).pack(anchor='w',pady=8); ttk.Label(diag,text='회색 OFF 표시는 시뮬레이터 전원 상태(별도 UDP 신호)입니다. 실제 CAN에서는 무응답만으로 OFF를 확정할 수 없습니다.',wraplength=900).pack(anchor='w'); ttk.Button(diag,text='잘못된 DLC 전송',command=self.bad_frame).pack(anchor='w',pady=8)
    def bad_frame(self):
        if self.link.get(): self.sock.sendto(frame('HB',b'\x01'),self.peer); self.record('TX','HB',b'\x01','DLC 오류 주입')
    def sideband(self,p):
        if p in (b'!POWER=0',b'!POWER=1'):
            new=p[-1:]==b'1'; self.side_time=now()
            if new!=self.power:
                self.stamps.clear(); self.data.clear(); self.hb_sent=0; self.reset_hb()
                if self.pending: self.last_result.set('전원 상태 변경으로 요청 취소'); self.pending=None
            self.power=new
    def reset_hb(self):
        self.hb_pending=None; self.hb_good=0; self.hb_last=None; self.hb_start=None; self.hb_rtt=None; self.hb_fault=False; self.bms_counter=None
    def hb_error(self,reason):
        self.hb_good=0; self.hb_fault=True; self.hb_bad+=1; self.count["ERR"]+=1; self.record("ERR","HBR",note=reason)
    def hb_age(self,t):
        base=self.hb_last if self.hb_last is not None else self.hb_start
        return t-base if base is not None else 0
    def fresh(self,n): return now()-self.stamps.get(n,-1e9)<({'ALM':3,'INFO':1e9,'THERM':3}.get(n,1.5))
    def roundtrip_ok(self):
        return self.link.get() and self.hb_on.get() and self.power is not False and self.hb_good>=3 and self.hb_last is not None and now()-self.hb_last<1.5 and all(self.fresh(n) for n in ('STATE','STAT','LIM','ALM')) and self.data['STATE'][3:5]==b'\x01\x02' and self.data['STATE'][1] not in (5,6)
    def ready(self):
        return self.roundtrip_ok() and bool(self.data['STATE'][0]&16)
    def request(self,n,op,val=0):
        if self.pending or not self.link.get() or (n=='CMD' and not self.ready()): return
        self.seq=(self.seq+1)%256; d=pad(self.seq,op,val) if n=='CMD' else pad(self.seq,op); self.pending={'n':n,'d':d,'op':op,'at':now(),'tries':1,'ack':False}; self.send(n,d); self.last_result.set(f'{n} Seq {self.seq} 응답 대기')
    def handle(self,n,d):
        if not self.link.get(): return
        if n=='HBR':
            t=now(); q=self.hb_pending
            if q is None or d[0]!=q[0] or t-q[1]>.1 or d[1]!=0 or d[2:4]!=b'\x01\x02' or d[4]>6 or any(d[6:]) or d[5]==self.bms_counter:
                self.hb_error('HBR invalid / late / counter / version'); return
            self.hb_pending=None; self.hb_last=t; self.hb_rtt=(t-q[1])*1000; self.bms_counter=d[5]; self.hb_good=min(3,self.hb_good+1); self.hb_fault=False
            return
        if n in FIELDS: decode(n,d)
        elif n=='STATE':
            if d[0]&128 or d[1]>6 or d[2]&128 or any(d[6:]): raise ValueError('STATE reserved / mode')
        elif n=='ALM':
            w,p,f,c,r=struct.unpack('<HHHBB',d)
            if w&0xe000 or p&0x8000 or f&0xf800 or r: raise ValueError('ALM reserved')
        elif n=='ACK':
            if d[1] not in (1,2) or d[3]>6 or d[4]&0xf0 or any(d[5:]): raise ValueError('ACK invalid')
            q=self.pending
            if q and d[:3]==bytes([q['d'][0],1 if q['n']=='CMD' else 2,q['op']]):
                self.last_result.set(f'ACK Seq {d[0]}: {RESULT[d[3]]} | Effective flags 0x{d[4]:02X} | {q["tries"]}회 송신')
                if d[3]!=0: self.error_until=now()+2
                if d[3]==0 and q['n']=='REQ': q['ack']=True; q['at']=now()
                else: self.pending=None
            return
        else: raise ValueError('Unexpected direction')
        self.data[n]=d; self.stamps[n]=now(); q=self.pending
        if q and q['ack'] and n==TARGET[q['op']]: self.last_result.set(f'조회 완료: {n} / Seq {q["d"][0]}'); self.pending=None
    def run_cycle(self):
        t=now()
        if self.link.get()!=self.last_link:
            self.stamps.clear(); self.data.clear(); self.hb_sent=0; self.reset_hb(); self.pending=None; self.last_link=self.link.get()
        if t-self.side_time>1.5 and self.power is not None: self.power=None
        if self.hb_pending is not None and t-self.hb_pending[1]>.1:
            self.hb_pending=None; self.hb_good=0; self.hb_fault=True; self.hb_missed+=1; self.record('TIMEOUT','HBR',note='100ms 응답 미수신')
        if self.link.get() and self.hb_on.get() and t>=self.next_hb:
            self.hb_counter=(self.hb_counter+1)%256; self.send('HB',pad(1,self.hb_counter,['초기','정상','AC 정전','장애'].index(self.rect_state.get()),int(self.roundtrip_ok()))); self.next_hb=t+.5; self.hb_sent+=1; self.hb_pending=(self.hb_counter,t); self.hb_start=t if self.hb_start is None else self.hb_start
        if not self.link.get() or not self.hb_on.get(): self.hb_sent=0; self.reset_hb()
        q=self.pending
        if q and q['n']=='CMD' and not self.ready(): self.pending=None; q=None; self.last_result.set('HB/상태 유효성 상실: 제어 요청 취소')
        if q and t-q['at']>=.2:
            if q['ack'] or q['tries']>=3 or not self.link.get(): self.last_result.set('조회 데이터 미수신' if q['ack'] else 'ACK Timeout / 요청 실패'); self.pending=None; self.error_until=t+2; self.count['ERR']+=1
            else: q['tries']+=1; q['at']=t; self.count['RETRY']+=1; self.error_until=t+2; self.send(q['n'],q['d']); self.last_result.set(f'ACK 미수신 / 재전송 {q["tries"]-1}/2')
        ready=self.ready(); self.was_ready=ready
        for b in self.buttons: b.configure(state='normal' if ready and not self.pending else 'disabled')
        self.query_button.configure(state='normal' if self.link.get() and self.power is not False and not self.pending else 'disabled')
        live=self.link.get() and self.power is not False
        for n,variables in self.fields.items():
            vals=decode(n,self.data[n]) if live and n in self.data and self.fresh(n) else [None]*len(variables)
            for v,x in zip(variables,vals): v.set('N/A' if x is None else f'{x:g}')
        if live and self.fresh('STATE'):
            f,m,c,ma,mi,counter,*_=self.data['STATE']; contacts=' / '.join('Close' if c&(1<<i) else 'Open' for i in range(3)) if c&8 else '미확인'; self.state_text.set(f'운전 모드: {MODE[m]} | Protocol {ma}.{mi} | Counter {counter}\n충전 허가 / 경로 ON: {bool(f&1)} / {bool(f&4)}    방전 허가 / 경로 ON: {bool(f&2)} / {bool(f&8)}\n접점 1/2/3: {contacts} | 출처: '+('실측 피드백(가상)' if c&16 else '출력 명령값')+f' | OFF {bool(c&32)} / Sleep {bool(c&64)}\nCAN 제어 활성: {bool(f&16)} | 접점 불일치: {bool(f&32)} | 초기화 완료: {bool(f&64)}')
        else: self.state_text.set('STATE 미수신 / 무효 (접점 상태 미확인)')
        alarm_valid=live and self.fresh('ALM'); vals=struct.unpack('<HHHBB',self.data['ALM'])[:3] if alarm_valid else (0,0,0)
        for (name,labels),value in zip(self.alarm_lamps.items(),vals):
            for i,l in enumerate(labels):
                active=bool(value&(1<<i)); l.configure(fg='#fff' if active else '#166534' if alarm_valid else '#64748b',bg=('#dc2626' if name!='Warning' else '#d97706') if active else '#e9f5ed' if alarm_valid else '#f1f5f9')
        if self.power is False: text,color='배터리 전원 OFF','#64748b'
        elif not live or not self.hb_on.get() or self.hb_age(t)>=1.5 or not all(self.fresh(n) for n in ('STATE','STAT','LIM','ALM')): text,color='통신 끊김 / 수신 대기','#dc2626'
        elif t<self.error_until or self.hb_fault or not ready: text,color='오류 / 재전송 / 초기화','#d97706'
        else: text,color='CAN 정상','#16834a'
        self.lamp(text,color); self.status.set(f'Node 1 | TX {self.count["TX"]} / RX {self.count["RX"]} / ERR {self.count["ERR"]} / RETRY {self.count["RETRY"]} | HB 500ms / 응답 {self.hb_good}/3 / 유실 {self.hb_missed}')
        self.diag.set(f'HBR 0x111 | 연속 {self.hb_good}/3 | RTT {self.hb_rtt if self.hb_rtt is not None else 0:.1f} ms | 유실 {self.hb_missed} | 오류 {self.hb_bad}\n'+ '\n'.join(f'{n:6}  0x{BASE[n]+1:03X}  '+(f'{t-self.stamps[n]:.2f}s since RX | '+('VALID' if live and self.fresh(n) else 'STALE') if n in self.stamps else 'NO DATA') for n in ('STAT','LIM','THERM','STATE','ALM','INFO')))
if __name__=='__main__': Rectifier(tk.Tk()).run()
