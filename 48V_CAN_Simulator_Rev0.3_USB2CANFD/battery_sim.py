# -*- coding: utf-8 -*-
"""Rev 0.3 physical Classical CAN via USB2CANFD/SLCAN. Python 3.10+, pyserial."""
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import struct, time, csv, collections
from slcan_transport import SLCAN, ports
from can_log import LogPanel
from realtime_can import TrafficGraph, TAB_NAME
from battery_help import SECTIONS
from ui_common import PowerButton, StateCards, flag, contact, mode_value, show_help, LAMP, HEADER, configure_menu_tabs, set_window_icon
from datetime import datetime
from single_instance import run_single
from app_version import APP_VERSION, PROTOCOL_REVISION, PROTOCOL_VERSION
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
    if len(packet)!=10: raise ValueError('프레임 길이/DLC 오류')
    ident=struct.unpack('>H',packet[:2])[0]
    if ident not in IDS: raise ValueError('Unknown CAN ID')
    return IDS[ident],packet[2:]
def pad(*v): return bytes(v).ljust(8,b'\0')
def now(): return time.monotonic()
def mask(vs): return sum(1<<i for i,v in enumerate(vs) if v.get())
def active_names(value,names): return ', '.join(x for i,x in enumerate(names) if value&(1<<i)) or '없음'
class App:
    def __init__(self,root,title,default_port):
        self.root=root; root.title(f"{title} | {APP_VERSION}"); root.geometry('1200x880'); root.minsize(1000,800)
        self.bus=SLCAN(); self.transport_fault=False
        self.count=collections.Counter(); self.error_until=0
        style=ttk.Style(root); style.theme_use('clam'); style.configure('TButton',padding=6); style.configure('TNotebook.Tab',padding=(14,8)); configure_menu_tabs(style); style.configure('TLabel',font=('Malgun Gothic',10)); root.option_add('*Font',('Malgun Gothic',10))
        top=tk.Frame(root,bg='#17334d',padx=16,pady=12); top.pack(fill='x'); tk.Label(top,text=title,fg='white',bg='#17334d',font=('Malgun Gothic',15,'bold')).pack(side='left'); self.ind=tk.Label(top,text='● 초기화',bg=HEADER,fg='#CBD5E1',font=('Malgun Gothic',13,'bold'),padx=10,pady=7); self.ind.pack(side='right'); self.header=top
        self.connection_bar(default_port)
        version_bar=ttk.Frame(root); version_bar.pack(fill='x',padx=10); ttk.Label(version_bar,text=f'SW {APP_VERSION}  |  CAN Protocol {PROTOCOL_VERSION} (Rev {PROTOCOL_REVISION})',foreground='#235989',font=('Malgun Gothic',9,'bold')).pack(side='right'); self.status=tk.StringVar(value='USB2CANFD / Node 1 / Rev 0.3'); ttk.Label(root,textvariable=self.status,padding=8).pack(fill='x')
        self.tabs=ttk.Notebook(root); self.tabs.pack(fill='both',expand=True,padx=10,pady=5)
        self.main=self.tab('운전 / 상태'); self.logtab=self.tab('CAN 로그')
        self.logpanel=LogPanel(self.logtab, 'battery'); self.records=self.logpanel.records; self.log=self.logpanel.tree; self.pause=self.logpanel.pause
        root.protocol('WM_DELETE_WINDOW',self.close)
    def tab(self,name):
        outer=ttk.Frame(self.tabs,padding=(8,3)); self.tabs.add(outer,text=name)
        toolbar=ttk.Frame(outer); toolbar.pack(fill='x'); ttk.Button(toolbar,text='내용 설명',command=lambda:show_help(self.root,name,SECTIONS if name=='운전 / 상태' else None)).pack(side='right')
        f=ttk.Frame(outer,padding=(2,2)); f.pack(fill='both',expand=True); return f
    def record(self,direction,name,data=b'',note=''):
        stamp=datetime.now().strftime('%Y-%m-%d %H:%M:%S.%f')[:-3]; ident=f'0x{BASE[name]+NODE:03X}' if name in BASE else name
        self.logpanel.add((stamp,direction,ident,data.hex(' ').upper(),note or name))
    def connection_bar(self,default_port):
        bar=ttk.LabelFrame(self.root,text='USB2CANFD / SLCAN 연결',padding=6); bar.pack(fill='x',padx=10)
        self.com=tk.StringVar(value=default_port); self.baud=tk.StringVar(value='115200'); self.rate=tk.StringVar(value='250')
        ttk.Label(bar,text='COM').pack(side='left'); self.com_box=ttk.Combobox(bar,textvariable=self.com,values=ports(),width=10); self.com_box.pack(side='left')
        ttk.Button(bar,text='새로고침',command=lambda:self.com_box.configure(values=ports())).pack(side='left')
        ttk.Label(bar,text='Serial baud').pack(side='left',padx=5); self.baud_box=ttk.Combobox(bar,textvariable=self.baud,values=['115200','921600','460800'],state='readonly',width=9); self.baud_box.pack(side='left')
        ttk.Label(bar,text='CAN kbps').pack(side='left',padx=5); self.rate_box=ttk.Combobox(bar,textvariable=self.rate,values=['250','500'],state='readonly',width=6); self.rate_box.pack(side='left')
        self.connect_btn=ttk.Button(bar,text='연결',command=self.open_bus); self.connect_btn.pack(side='left',padx=5)
        self.disconnect_btn=ttk.Button(bar,text='해제',command=self.disconnect,state='disabled'); self.disconnect_btn.pack(side='left'); ttk.Button(bar,text='내용 설명',command=lambda:show_help(self.root,'USB2CANFD / SLCAN 연결')).pack(side='right')
    def open_bus(self):
        try:
            self.bus.open(self.com.get().strip(),int(self.baud.get()),self.rate.get()); self.transport_fault=False; self.reset_transport(); self.record('SYS','-',note='SLCAN channel open')
            self.connect_btn.configure(state='disabled'); self.disconnect_btn.configure(state='normal')
            for w in (self.com_box,self.baud_box,self.rate_box): w.configure(state='disabled')
        except Exception as e:
            self.disconnect(); messagebox.showerror('COM 연결 오류',str(e))
    def disconnect(self):
        self.bus.close(); self.transport_fault=False; self.reset_transport(); self.connect_btn.configure(state='normal'); self.disconnect_btn.configure(state='disabled')
        self.com_box.configure(state='normal'); self.baud_box.configure(state='readonly'); self.rate_box.configure(state='readonly')
    def io_error(self,e):
        self.count['ERR']+=1; self.record('ERR','-',note=str(e)); self.disconnect(); self.transport_fault=True; self.error_until=now()+2
    def send(self,name,data):
        if not self.bus.opened or not self.link.get(): return False
        try:
            self.bus.send(BASE[name]+NODE,data); self.count['TX']+=1; self.record('TX',name,data,'serial accepted (not CAN ACK)'); return True
        except Exception as e: self.io_error(e); return False
    def receive(self):
        if not self.bus.opened: return
        try: packets=self.bus.poll()
        except Exception as e: self.io_error(e); return
        for ident,d,error in packets:
            if error:
                self.count['ERR']+=1; self.error_until=now()+2; self.record('ERR','-',d,error); continue
            if not self.link.get() or ident not in IDS: continue
            n=IDS[ident]
            if n not in ('HB','CMD','REQ'): continue
            try:
                if len(d)!=8: raise ValueError('DLC must be 8')
                self.handle(n,d); self.count['RX']+=1; self.record('RX',n,d)
            except (ValueError,struct.error) as e: self.count['ERR']+=1; self.error_until=now()+2; self.record('ERR',n,d,str(e))
    def sideband(self,p): pass
    def lamp(self,text,color): self.ind.configure(text='● '+text,bg=HEADER,fg=LAMP.get(color,'#CBD5E1'))
    def clear(self): self.logpanel.clear()
    def save(self): self.logpanel.save()
    def close(self): self.traffic_graph.stop(); self.bus.close(); self.logpanel.close(); self.root.destroy()
    def tick(self):
        self.receive(); self.run_cycle(); self.root.after(10,self.tick)
    def run(self): self.root.after(0,self.tick); self.root.mainloop()
class Battery(App):
    def __init__(self,root):
        super().__init__(root,'48V 10A 배터리 | BMS CAN Simulator','COM49')
        set_window_icon(root, "battery")
        self.power=tk.BooleanVar(value=False); self.link=tk.BooleanVar(value=True); self.sleep=tk.BooleanVar(); self.sleep_tx=tk.BooleanVar(value=True); self.indoor=tk.BooleanVar(value=True); self.feedback=tk.BooleanVar(); self.valid=tk.BooleanVar(value=True); self.minor=tk.IntVar(value=2); self.hbr_counter=0; self.hbr_drop=tk.BooleanVar(); self.hbr_bad=tk.BooleanVar(); self.hb_rx_drop=tk.BooleanVar(); self.drop=tk.IntVar(value=0); self.busy=tk.BooleanVar(); self.hb=0; self.hbc=None; self.hb_count=0; self.hb_confirm=False; self.allow=[False,False]; self.cache={}; self.counters=collections.Counter(); self.due={}; self.previous={}; self.side_due=0; self.last_power=False; self.last_sleep=False; self.local=[tk.BooleanVar(value=True),tk.BooleanVar(value=True)]; self.values={}; self.invalid={}; self.bits={}; self.mode=tk.StringVar(value='대기')
        # 전원 제어 버튼은 모든 탭에서 접근 가능하며 기존 체크박스와 동기화된다.
        self.power_btn=PowerButton(self.header,self.toggle_power)
        self.power_btn.pack(side='right',padx=(0,10))
        self.power.trace_add('write',self.update_power_button)
        self.update_power_button()
        bar=ttk.LabelFrame(self.main,text='전원 및 운전 조건',padding=10); bar.pack(fill='x'); ttk.Checkbutton(bar,text='배터리 전원 ON',variable=self.power).grid(row=0,column=0,sticky='w'); ttk.Checkbutton(bar,text='CAN 송수신 허용 (장애 주입)',variable=self.link).grid(row=0,column=1,sticky='w'); ttk.Checkbutton(bar,text='Sleep',variable=self.sleep).grid(row=0,column=2); ttk.Checkbutton(bar,text='Sleep 중 CAN 송신',variable=self.sleep_tx).grid(row=0,column=3); ttk.Checkbutton(bar,text='Indoor (ΔT 지원)',variable=self.indoor).grid(row=1,column=0); ttk.Checkbutton(bar,text='로컬 충전 허가',variable=self.local[0]).grid(row=1,column=1); ttk.Checkbutton(bar,text='로컬 방전 허가',variable=self.local[1]).grid(row=1,column=2); ttk.Combobox(bar,textvariable=self.mode,values=MODE[1:4],state='readonly',width=12).grid(row=1,column=3)
        self.summary=tk.StringVar(); sg=ttk.LabelFrame(self.main,text='운전 상태 / 접점',padding=5); sg.pack(fill='x',pady=5); self.cards=StateCards(sg,rows=[['운전 모드'],['충전 허가','방전 허가'],['HB 연속 수신','CAN 제어'],['접점 1','접점 2','접점 3']],category_style=True); form=ttk.Frame(self.main); form.pack(fill='both',expand=True)
        for idx,n in enumerate(FIELDS):
            parent=form if n in ('STAT','LIM') else self.tab('셀 / 온도' if n=='THERM' else '제품 정보'); group=ttk.LabelFrame(parent,text=n,padding=10); group.grid(row=0,column=idx%2 if parent==form else 0,sticky='nsew',padx=5,pady=5); parent.columnconfigure(idx%2 if parent==form else 0,weight=1)
            self.values[n]=[]; self.invalid[n]=[]
            for i,(label,unit,scale,default,lo,hi) in enumerate(FIELDS[n]):
                v=tk.StringVar(value=str(default)); bad=tk.BooleanVar(); self.values[n].append(v); self.invalid[n].append(bad); ttk.Label(group,text=label).grid(row=i,column=0,sticky='w',pady=5); ttk.Spinbox(group,from_=lo,to=hi,increment=1/scale,textvariable=v,width=12).grid(row=i,column=1,padx=5); ttk.Label(group,text=unit).grid(row=i,column=2); ttk.Checkbutton(group,text='N/A',variable=bad).grid(row=i,column=3)
        a=self.tab('보호 / 경보 / 고장');
        for j,(name,labels) in enumerate([('Warning',WARN),('Protection',PROT),('Fault',FAULT)]):
            g=ttk.LabelFrame(a,text=name,padding=8); g.grid(row=0,column=j,sticky='nsew',padx=4); a.columnconfigure(j,weight=1); self.bits[name]=[]
            for i,label in enumerate(labels):
                v=tk.BooleanVar(); self.bits[name].append(v); ttk.Checkbutton(g,text=f'{i:02d} {label}',variable=v).pack(anchor='w',pady=3)
        ttk.Button(a,text='모든 알람 해제 (시험 입력 초기화)',command=lambda:[v.set(False) for vs in self.bits.values() for v in vs]).grid(row=1,column=0,columnspan=3,pady=12)
        e=self.tab('접점 / 장애 주입'); ttk.Checkbutton(e,text='접점 정보 유효',variable=self.valid).pack(anchor='w'); ttk.Checkbutton(e,text='실측 피드백 표시 (가상)',variable=self.feedback).pack(anchor='w'); ttk.Label(e,text='Protocol Minor (0/1: 비호환 시험)').pack(anchor='w'); ttk.Combobox(e,textvariable=self.minor,values=[0,1,2],state='readonly').pack(anchor='w'); ttk.Checkbutton(e,text='HB 요청 수신 무시 (정류기→BMS 장애)',variable=self.hb_rx_drop).pack(anchor='w'); ttk.Checkbutton(e,text='HBR 응답 유실 (BMS→정류기 장애)',variable=self.hbr_drop).pack(anchor='w'); ttk.Checkbutton(e,text='HBR Echo Counter 오류',variable=self.hbr_bad).pack(anchor='w'); ttk.Label(e,text='다음 ACK 유실 횟수 (0~3)').pack(anchor='w'); ttk.Spinbox(e,from_=0,to=3,textvariable=self.drop,width=8).pack(anchor='w'); ttk.Checkbutton(e,text='Busy 응답 강제',variable=self.busy).pack(anchor='w'); ttk.Button(e,text='잘못된 DLC 전송',command=self.bad_frame).pack(anchor='w',pady=8); ttk.Label(e,text='전압/전류 등은 독립 시험 입력값이며 물리 모델로 자동 계산하지 않습니다.').pack(anchor='w')
        self.traffic_graph = TrafficGraph(self.tabs, self.tab(TAB_NAME), self.count, "배터리")
    def toggle_power(self):
        self.power.set(not self.power.get())

    def update_power_button(self,*_):
        on=self.power.get()
        self.power_btn.set_power(on)

    def reset_transport(self):
        self.allow=[False,False]; self.hb_count=0; self.hb_confirm=False; self.hbc=None; self.hb=0; self.cache.clear(); self.due.clear(); self.previous.clear()
    def bad_frame(self):
        if self.power.get(): self.send('STAT',b'\x00')
    def connected(self): return self.bus.opened and self.power.get() and self.link.get() and (not self.sleep.get() or self.sleep_tx.get())
    def ready(self): return self.connected() and not self.sleep.get() and self.minor.get()==2 and self.hb_count>=3 and self.hb_confirm and now()-self.hb<1.5
    def state(self):
        w,p,f=[mask(self.bits[k]) for k in ('Warning','Protection','Fault')];
        if not self.indoor.get(): p &= ~((1<<11)|(1<<13))
        if not self.ready(): w|=1<<12
        cblock=bool(p&sum(1<<i for i in (0,2,4,6,7,11,14))); dblock=bool(p&sum(1<<i for i in (1,3,5,8,9,10,12,13)))
        c1=not bool(p&sum(1<<i for i in (4,6,11))); c2=not bool(p&sum(1<<i for i in (1,3,5,8,12,13))); c3=bool(f&sum(1<<i for i in (2,8,9,10)))
        def valid_limit(i):
            try:
                x=float(self.values['LIM'][i].get()); f0=FIELDS['LIM'][i]; return not self.invalid['LIM'][i].get() and f0[4]<=x<=f0[5] and x>0
            except ValueError: return False
        cblock=cblock or not (valid_limit(0) and valid_limit(1)); dblock=dblock or not (valid_limit(2) and valid_limit(3))
        awake=self.power.get() and not self.sleep.get(); ready=self.ready(); permit=[awake and self.local[0].get() and not cblock and not f and (self.allow[0] if ready else False),awake and self.local[1].get() and not dblock and not f and (self.allow[1] if ready else True)]
        flags=(int(permit[0])*5+int(permit[1])*10+(16 if ready else 0)+(32 if f&(1<<6) else 0)+(64 if awake else 0)) if awake else 0
        contacts=(int(c1)+2*int(c2)+4*int(c3) if awake else 0)+(8 if self.valid.get() else 0)+(16 if self.feedback.get() else 0)+(32 if not self.power.get() else 0)+(64 if self.sleep.get() and self.power.get() else 0)
        mode=6 if not self.power.get() else 5 if self.sleep.get() else 4 if p or f else MODE.index(self.mode.get())
        return w,p,f,flags,contacts,mode,cblock,dblock
    def payload(self,n):
        w,p,f,flags,contacts,mode,_,_=self.state()
        if n in FIELDS:
            vals=[]
            for v,b,field in zip(self.values[n],self.invalid[n],FIELDS[n]):
                try: x=float(v.get()); vals.append(x if not b.get() and field[4]<=x<=field[5] else None)
                except ValueError: vals.append(None)
            if n=='LIM':
                if not flags&1 and vals[1] is not None: vals[1]=0
                if not flags&2 and vals[2] is not None: vals[2]=0
            return encode(n,vals)
        self.counters[n]=(self.counters[n]+1)%256; c=self.counters[n]
        if n=='ALM': return struct.pack('<HHHBB',w,p,f,c,0)
        return pad(flags,mode,contacts,1,self.minor.get(),c)
    def send_ack(self,data):
        if self.drop.get()>0: self.drop.set(self.drop.get()-1); self.record('DROP','ACK',data,'ACK 유실 주입'); return
        self.send('ACK',data)
    def handle(self,n,d):
        if not self.connected(): return
        if n=='HB':
            if self.hb_rx_drop.get(): return
            if d[0]!=1 or d[2]>3 or d[3]>1 or any(d[4:]): self.hb_count=0; self.hb_confirm=False; self.allow=[False,False]; raise ValueError('HB invalid')
            if d[1]!=self.hbc:
                if now()-self.hb>=1.5: self.hb_count=0; self.hb_confirm=False; self.allow=[False,False]; self.cache.clear()
                self.hbc=d[1]; self.hb=now(); self.hb_count=min(3,self.hb_count+1); self.hb_confirm=bool(d[3])
                if not self.hb_confirm: self.allow=[False,False]; self.cache.clear()
            self.hbr_counter=(self.hbr_counter+1)%256
            response=pad((d[1]+1)%256 if self.hbr_bad.get() else d[1],0,1,self.minor.get(),self.state()[5],self.hbr_counter)
            if self.hbr_drop.get(): self.record('DROP','HBR',response,'HB 응답 유실 주입')
            else: self.send('HBR',response)
            return
        if n not in ('CMD','REQ'): raise ValueError('Unexpected direction')
        seq,op=d[:2]; service=1 if n=='CMD' else 2; old=self.cache.get(seq)
        if old and now()-old[0]<2:
            if old[1:3]==(n,d): self.send_ack(old[3]); return
            self.send_ack(pad(seq,service,op,6,self.state()[3]&15)); return
        code=0
        if any(d[3:] if n=='CMD' else d[2:]): code=2
        elif (n=='CMD' and op not in (1,2,3)) or (n=='REQ' and not 1<=op<=6): code=1
        elif n=='CMD' and (d[2]>1 or op==3 and d[2]!=1): code=2
        elif self.busy.get(): code=5
        elif n=='CMD' and not self.ready(): code=3
        elif n=='CMD' and op in (1,2):
            s=self.state(); idx=op-1
            if d[2] and (s[6+idx] or s[2] or not self.local[idx].get()): code=4
            else: self.allow[idx]=bool(d[2])
        ack=pad(seq,service,op,code,self.state()[3]&15); self.cache[seq]=(now(),n,d,ack); self.send_ack(ack)
        if n=='REQ' and code==0: self.send(TARGET[op],self.payload(TARGET[op]))
    def sideband(self,p): pass
    def run_cycle(self):
        t=now(); power=self.power.get(); sleep=self.sleep.get()
        if power!=self.last_power or sleep!=self.last_sleep:
            if not power and self.last_power and self.link.get(): self.send('STATE',self.payload('STATE'))
            self.allow=[False,False]; self.hb_count=0; self.hb_confirm=False; self.hbc=None; self.hb=0; self.cache.clear(); self.due.clear(); self.previous.clear(); self.last_power=power; self.last_sleep=sleep
        if t-self.hb>=1.5: self.allow=[False,False]; self.hb_count=0; self.hb_confirm=False; self.hbc=None
        self.cache={k:v for k,v in self.cache.items() if t-v[0]<2}
        if self.connected():
            s=self.state(); signatures={'ALM':s[:3],'STATE':s[3:6]}
            for n,period in [('ALM',1),('STATE',.5),('STAT',.5),('LIM',.5),('THERM',1)]:
                if t>=self.due.get(n,0) or n in signatures and signatures[n]!=self.previous.get(n):
                    self.send(n,self.payload(n)); self.due[n]=t+period; self.previous[n]=signatures.get(n)
        w,p,f,flags,c,mode,*_=self.state(); self.summary.set(f'운전: {MODE[mode]} | 충전 허가: {bool(flags&1)} | 방전 허가: {bool(flags&2)}\n접점 1/2/3: '+ ' / '.join('Close' if c&(1<<i) else 'Open' for i in range(3))+f' | HB 연속 {self.hb_count}/3')
        self.cards.update({'운전 모드':mode_value(MODE[mode]),'충전 허가':flag(flags&1),'방전 허가':flag(flags&2),'HB 연속 수신':(f'{self.hb_count}/3','good' if self.hb_count==3 else 'warn'),'접점 1':contact(c,0) if power and not sleep else ('Open','neutral'),'접점 2':contact(c,1) if power and not sleep else ('Open','neutral'),'접점 3':contact(c,2) if power and not sleep else ('Open','neutral'),'CAN 제어':flag(flags&16,'활성','비활성')})
        self.lamp('전원 OFF' if not power else '통신 끊김' if not self.connected() or not self.hb_count else '오류 / 초기화' if t<self.error_until or not self.ready() else '정상 통신','#64748b' if not power else '#dc2626' if not self.connected() or not self.hb_count else '#d97706' if t<self.error_until or not self.ready() else '#16834a'); self.status.set(f'{self.com.get()} / {self.rate.get()}kbps | Node 1 | TX {self.count["TX"]} / RX {self.count["RX"]} / ERR {self.count["ERR"]} | HB 500ms / timeout 1.5s')
if __name__=='__main__': run_single('battery', Battery)
