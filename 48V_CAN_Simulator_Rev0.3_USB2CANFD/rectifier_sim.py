# -*- coding: utf-8 -*-
"""Rev 0.3 physical Classical CAN via USB2CANFD/SLCAN. Python 3.10+, pyserial."""
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import struct, time, csv, collections
from slcan_transport import SLCAN, ports
from can_log import LogPanel
from realtime_can import TrafficGraph, TAB_NAME
from ui_common import PowerButton, StateCards, flag, contact, mode_value, show_help, show_action_notice, LAMP, HEADER, configure_menu_tabs, set_window_icon
from datetime import datetime
from rectifier_help import SECTIONS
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
        self.logpanel=LogPanel(self.logtab, 'rectifier'); self.records=self.logpanel.records; self.log=self.logpanel.tree; self.pause=self.logpanel.pause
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
        if not self.local_power.get() or not self.bus.opened or not self.link.get(): return False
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
            if not self.local_power.get() or not self.link.get() or ident not in IDS: continue
            n=IDS[ident]
            if n not in ('HBR','ACK','ALM','STAT','LIM','THERM','STATE','INFO'): continue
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
class Rectifier(App):
    def __init__(self,root):
        super().__init__(root,'정류기 | 48V Battery CAN Monitor','COM48')
        set_window_icon(root, "rectifier")
        self.power=None; self.side_time=0; self.link=tk.BooleanVar(value=True); self.hb_on=tk.BooleanVar(value=True); self.hb_counter=0; self.next_hb=0; self.rect_state=tk.StringVar(value='정상'); self.stamps={}; self.data={}; self.seq=0; self.pending=None; self.hb_sent=0; self.state_labels={}; self.fields={}; self.last_result=tk.StringVar(value='요청 대기'); self.query=tk.StringVar(value='INFO'); self.was_ready=False; self.last_link=True; self.hb_pending=None; self.hb_good=0; self.hb_last=None; self.hb_start=None; self.hb_rtt=None; self.hb_missed=0; self.hb_bad=0; self.hb_fault=False; self.bms_counter=None
        self.local_power=tk.BooleanVar(value=False); self.power_btn=PowerButton(self.header,lambda:self.local_power.set(not self.local_power.get())); self.power_btn.pack(side='right',padx=8); self.local_power.trace_add('write',self.local_power_changed)
        bar=ttk.LabelFrame(self.main,text='정류기 운전 / CAN 제어',padding=6); bar.pack(fill='x')
        # 공통 6열: 분류 제목 1열 + 동일 너비의 조작 영역 5열.
        # 행별 배경을 구분하되 버튼의 활성/비활성 및 콜백은 그대로 유지한다.
        bar.columnconfigure(0,minsize=126)
        for col in range(1,6): bar.columnconfigure(col,weight=1,uniform='can_control')
        colors=[('#DDECFB','#235989'),('#DCF5E6','#166534'),('#EDE3F8','#63408A')]
        self.control_rows=[]
        for row,(title,(bg,fg)) in enumerate(zip(('통신 설정','충·방전 / 경보 제어','상태 조회'),colors)):
            bg_row=tk.Frame(bar,bg=bg); bg_row.grid(row=row,column=0,columnspan=6,sticky='nsew',pady=2)
            label=tk.Label(bar,text=title,bg=bg,fg=fg,font=('Malgun Gothic',10,'bold'),anchor='w',padx=8)
            label.grid(row=row,column=0,sticky='nsew',padx=(2,4),pady=4)
            self.control_rows.append(bg_row)
        style=ttk.Style(self.root)
        style.configure('ControlLink.TCheckbutton',background=colors[0][0],foreground=colors[0][1],padding=3)
        style.map('ControlLink.TCheckbutton',background=[('active',colors[0][0])])
        for col,text,var in ((1,'CAN 송수신 허용 (장애 주입)',self.link),(3,'Heartbeat 송신',self.hb_on)):
            ttk.Checkbutton(bar,text=text,variable=var,style='ControlLink.TCheckbutton').grid(row=0,column=col,columnspan=2,sticky='ew',padx=4,pady=4)
        ttk.Combobox(bar,textvariable=self.rect_state,values=['초기','정상','AC 정전','장애'],state='readonly',width=12).grid(row=0,column=5,sticky='ew',padx=4,pady=4)
        self.buttons=[]
        for j,(text,op,val) in enumerate([('충전 허가',1,1),('충전 금지',1,0),('방전 허가',2,1),('방전 금지',2,0),('경보 재평가',3,1)]):
            btn=ttk.Button(bar,text=text,command=lambda o=op,v=val,label=text:self.control_clicked(label,'CMD',o,v))
            btn.grid(row=1,column=j+1,sticky='ew',padx=4,pady=4); self.buttons.append(btn)
        ttk.Combobox(bar,textvariable=self.query,values=TARGET[1:],state='readonly',width=12).grid(row=2,column=1,sticky='ew',padx=4,pady=4)
        self.query_button=ttk.Button(bar,text='즉시 조회',command=lambda:self.control_clicked('즉시 조회 ('+self.query.get()+')','REQ',TARGET.index(self.query.get())))
        self.query_button.grid(row=2,column=2,sticky='ew',padx=4,pady=4)
        self.control_result=tk.Label(bar,textvariable=self.last_result,bg=colors[2][0],fg=colors[2][1],anchor='w',justify='left',wraplength=330)
        self.control_result.grid(row=2,column=3,columnspan=3,sticky='nsew',padx=4,pady=4)
        self.control_result.bind('<Configure>',lambda e:self.control_result.configure(wraplength=max(80,e.width-8)))
        layout=ttk.Frame(self.main); layout.pack(fill='both',expand=True)
        for j,n in enumerate(FIELDS):
            parent=layout if n in ('STAT','LIM') else self.tab('셀 / 온도' if n=='THERM' else '제품 정보'); g=ttk.LabelFrame(parent,text=n,padding=12); g.grid(row=0,column=j%2 if parent==layout else 0,sticky='nsew',padx=5,pady=5); parent.columnconfigure(j%2 if parent==layout else 0,weight=1); self.fields[n]=[]
            for i,(label,unit,*_) in enumerate(FIELDS[n]):
                v=tk.StringVar(value='—'); self.fields[n].append(v); ttk.Label(g,text=label).grid(row=i,column=0,sticky='w',pady=6); ttk.Label(g,textvariable=v,font=('Malgun Gothic',14,'bold'),foreground='#145b85').grid(row=i,column=1,padx=12,sticky='e'); ttk.Label(g,text=unit).grid(row=i,column=2)
        g=ttk.LabelFrame(self.main,text='운전 상태 / 접점',padding=10); g.pack(fill='x',pady=6); self.state_text=tk.StringVar(value='수신 대기'); self.cards=StateCards(g,rows=[['운전 모드'],['충전 허가','방전 허가'],['HB 연속 수신','CAN 제어'],['접점 1','접점 2','접점 3']],category_style=True)
        alarm=self.tab('보호 / 경보 / 고장'); self.alarm_lamps={}
        for j,(name,labels) in enumerate([('Warning',WARN),('Protection',PROT),('Fault',FAULT)]):
            g=ttk.LabelFrame(alarm,text=name,padding=8); g.grid(row=0,column=j,sticky='nsew',padx=4); alarm.columnconfigure(j,weight=1); self.alarm_lamps[name]=[]
            for i,label in enumerate(labels):
                l=tk.Label(g,text=f'● {i:02d} {label}',anchor='w',fg='#64748b',bg='#f1f5f9',padx=5,pady=3); l.pack(fill='x',pady=2); self.alarm_lamps[name].append(l)
        diag=self.tab('통신 진단'); self.diag=tk.StringVar(); ttk.Label(diag,textvariable=self.diag,justify='left',font=('Consolas',12)).pack(anchor='w',pady=8); ttk.Label(diag,text='회색은 마지막 수신 STATE에서 OFF가 확인된 경우입니다. 무응답만으로 OFF를 확정하지 않습니다.',wraplength=900).pack(anchor='w'); ttk.Button(diag,text='잘못된 DLC 전송',command=self.bad_frame).pack(anchor='w',pady=8)
        self.traffic_graph = TrafficGraph(self.tabs, self.tab(TAB_NAME), self.count, "정류기")
    def local_power_changed(self,*_):
        self.power_btn.set_power(self.local_power.get()); self.reset_transport(); self.last_result.set('요청 대기' if self.local_power.get() else '정류기 전원 OFF: 제어 중지'); self.record('SYS','-',note='정류기 전원 ON' if self.local_power.get() else '정류기 전원 OFF')
    def reset_transport(self):
        self.power=None; self.stamps.clear(); self.data.clear(); self.pending=None; self.reset_hb(); self.next_hb=0
    def bad_frame(self):
        self.send('HB',b'\x01')
    def reset_hb(self):
        self.hb_pending=None; self.hb_good=0; self.hb_last=None; self.hb_start=None; self.hb_rtt=None; self.hb_fault=False; self.bms_counter=None
    def hb_error(self,reason):
        self.hb_good=0; self.hb_fault=True; self.hb_bad+=1; self.count["ERR"]+=1; self.record("ERR","HBR",note=reason)
    def hb_age(self,t):
        base=self.hb_last if self.hb_last is not None else self.hb_start
        return t-base if base is not None else 0
    def fresh(self,n): return now()-self.stamps.get(n,-1e9)<({'ALM':3,'INFO':1e9,'THERM':3}.get(n,1.5))
    def roundtrip_ok(self):
        return self.local_power.get() and self.bus.opened and self.link.get() and self.hb_on.get() and self.power is not False and self.hb_good>=3 and self.hb_last is not None and now()-self.hb_last<1.5 and all(self.fresh(n) for n in ('STATE','STAT','LIM','ALM')) and self.data['STATE'][3:5]==b'\x01\x02' and self.data['STATE'][1] not in (5,6)
    def ready(self):
        return self.roundtrip_ok() and bool(self.data['STATE'][0]&16)
    def control_clicked(self,label,n,op,val=0):
        self.request(n,op,val)
        show_action_notice(self.root,label)
    def request(self,n,op,val=0):
        if not self.local_power.get() or self.pending or not self.bus.opened or not self.link.get() or (n=='CMD' and not self.ready()): return
        self.seq=(self.seq+1)%256; d=pad(self.seq,op,val) if n=='CMD' else pad(self.seq,op); self.pending={'n':n,'d':d,'op':op,'at':now(),'tries':1,'ack':False}; self.send(n,d); self.last_result.set(f'{n} Seq {self.seq} 응답 대기')
    def handle(self,n,d):
        if not self.local_power.get() or not self.link.get(): return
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
        if n=='STATE':
            if d[1]==6 and d[2]&32:
                self.power=False; self.reset_hb(); self.pending=None; self.stamps.clear(); self.data.clear()
            elif self.power is False:
                self.power=True; self.reset_hb(); self.stamps.clear(); self.data.clear()
            else: self.power=True
        self.data[n]=d; self.stamps[n]=now(); q=self.pending
        if q and q['ack'] and n==TARGET[q['op']]: self.last_result.set(f'조회 완료: {n} / Seq {q["d"][0]}'); self.pending=None
    def run_cycle(self):
        t=now()
        if self.link.get()!=self.last_link:
            self.stamps.clear(); self.data.clear(); self.hb_sent=0; self.reset_hb(); self.pending=None; self.last_link=self.link.get()
        if self.hb_pending is not None and t-self.hb_pending[1]>.1:
            self.hb_pending=None; self.hb_good=0; self.hb_fault=True; self.hb_missed+=1; self.record('TIMEOUT','HBR',note='100ms 응답 미수신')
        if self.local_power.get() and self.bus.opened and self.link.get() and self.hb_on.get() and t>=self.next_hb:
            self.hb_counter=(self.hb_counter+1)%256; self.send('HB',pad(1,self.hb_counter,['초기','정상','AC 정전','장애'].index(self.rect_state.get()),int(self.roundtrip_ok()))); self.next_hb=t+.5; self.hb_sent+=1; self.hb_pending=(self.hb_counter,t); self.hb_start=t if self.hb_start is None else self.hb_start
        if not self.local_power.get() or not self.bus.opened or not self.link.get() or not self.hb_on.get(): self.hb_sent=0; self.reset_hb()
        q=self.pending
        if q and q['n']=='CMD' and not self.ready(): self.pending=None; q=None; self.last_result.set('HB/상태 유효성 상실: 제어 요청 취소')
        if q and t-q['at']>=.2:
            if q['ack'] or q['tries']>=3 or not self.link.get(): self.last_result.set('조회 데이터 미수신' if q['ack'] else 'ACK Timeout / 요청 실패'); self.pending=None; self.error_until=t+2; self.count['ERR']+=1
            else: q['tries']+=1; q['at']=t; self.count['RETRY']+=1; self.error_until=t+2; self.send(q['n'],q['d']); self.last_result.set(f'ACK 미수신 / 재전송 {q["tries"]-1}/2')
        ready=self.ready(); self.was_ready=ready
        for b in self.buttons: b.configure(state='normal' if ready and not self.pending else 'disabled')
        self.query_button.configure(state='normal' if self.local_power.get() and self.bus.opened and self.link.get() and self.power is not False and not self.pending else 'disabled')
        live=self.local_power.get() and self.bus.opened and self.link.get() and self.power is not False
        for n,variables in self.fields.items():
            vals=decode(n,self.data[n]) if live and n in self.data and self.fresh(n) else [None]*len(variables)
            for v,x in zip(variables,vals): v.set('N/A' if x is None else f'{x:g}')
        if live and self.fresh('STATE'):
            f,m,c,ma,mi,counter,*_=self.data['STATE']; contacts=' / '.join('Close' if c&(1<<i) else 'Open' for i in range(3)) if c&8 else '미확인'; self.state_text.set(f'운전 모드: {MODE[m]} | Protocol {ma}.{mi} | Counter {counter}\n충전 허가 / 경로 ON: {bool(f&1)} / {bool(f&4)}    방전 허가 / 경로 ON: {bool(f&2)} / {bool(f&8)}\n접점 1/2/3: {contacts} | 출처: '+('실측 피드백(가상)' if c&16 else '출력 명령값')+f' | OFF {bool(c&32)} / Sleep {bool(c&64)}\nCAN 제어 활성: {bool(f&16)} | 접점 불일치: {bool(f&32)} | 초기화 완료: {bool(f&64)}')
        else: self.state_text.set('STATE 미수신 / 무효 (접점 상태 미확인)')
        if live and self.fresh('STATE'):
            self.cards.update({'운전 모드':mode_value(MODE[m]),'충전 허가':flag(f&1),'방전 허가':flag(f&2),'HB 연속 수신':(f'{self.hb_good}/3','good' if self.hb_good==3 else 'warn'),'CAN 제어':flag(f&16,'활성','비활성'),'접점 1':contact(c,0),'접점 2':contact(c,1),'접점 3':contact(c,2)})
        elif self.local_power.get() and self.bus.opened and self.power is False: self.cards.update({'운전 모드':('전원 OFF (마지막)','neutral'),'HB 연속 수신':('0/3','neutral')})
        else: self.cards.update({})
        alarm_valid=live and self.fresh('ALM'); vals=struct.unpack('<HHHBB',self.data['ALM'])[:3] if alarm_valid else (0,0,0)
        for (name,labels),value in zip(self.alarm_lamps.items(),vals):
            for i,l in enumerate(labels):
                active=bool(value&(1<<i)); l.configure(fg='#fff' if active else '#166534' if alarm_valid else '#64748b',bg=('#dc2626' if name!='Warning' else '#d97706') if active else '#e9f5ed' if alarm_valid else '#f1f5f9')
        if not self.local_power.get(): text,color='전원 OFF','#64748b'
        elif self.transport_fault: text,color='USB/COM 통신 장애','#dc2626'
        elif not self.bus.opened: text,color='COM 미연결','#64748b'
        elif not self.link.get(): text,color='통신 차단 시험','#dc2626'
        elif self.power is False: text,color='OFF (마지막 수신 상태)','#64748b'
        elif not live or not self.hb_on.get() or self.hb_age(t)>=1.5 or not all(self.fresh(n) for n in ('STATE','STAT','LIM','ALM')): text,color='통신 끊김 / 수신 대기','#dc2626'
        elif t<self.error_until or self.hb_fault or not ready: text,color='오류 / 재전송 / 초기화','#d97706'
        else: text,color='CAN 정상','#16834a'
        self.lamp(text,color); self.status.set(f'{self.com.get()} / {self.rate.get()}kbps | Node 1 | TX {self.count["TX"]} / RX {self.count["RX"]} / ERR {self.count["ERR"]} / RETRY {self.count["RETRY"]} | HB 500ms / 응답 {self.hb_good}/3 / 유실 {self.hb_missed}')
        self.diag.set(f'HBR 0x111 | 연속 {self.hb_good}/3 | RTT {self.hb_rtt if self.hb_rtt is not None else 0:.1f} ms | 유실 {self.hb_missed} | 오류 {self.hb_bad}\n'+ '\n'.join(f'{n:6}  0x{BASE[n]+1:03X}  '+(f'{t-self.stamps[n]:.2f}s since RX | '+('VALID' if live and self.fresh(n) else 'STALE') if n in self.stamps else 'NO DATA') for n in ('STAT','LIM','THERM','STATE','ALM','INFO')))
if __name__=='__main__': run_single('rectifier', Rectifier)
