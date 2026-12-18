import tkinter as tk
from tkinter import ttk
from help_glossary import glossary_sections

HEADER='#17334d'
LAMP={'#16834a':'#85F0AC','#dc2626':'#FCA5A5','#d97706':'#FCD38D','#64748b':'#CBD5E1'}
PALETTE={
    'good':('#DCF5E6','#166534'),
    'bad':('#FCE2E3','#9F2535'),
    'warn':('#FFF0D2','#945C13'),
    'neutral':('#E9EFF5','#475569'),
    'info':('#DDECFB','#235989')
}

class PowerButton(tk.Canvas):
    def __init__(self,parent,command):
        super().__init__(parent,width=138,height=36,bg=HEADER,highlightthickness=0,takefocus=1,cursor='hand2')
        self.command=command
        self.text=''
        self.bind('<ButtonRelease-1>',lambda e:self.invoke())
        self.bind('<space>',lambda e:self.invoke())
        self.bind('<Return>',lambda e:self.invoke())
        self.bind('<FocusIn>',lambda e:self.draw())
        self.bind('<FocusOut>',lambda e:self.draw())
        self.on=False
        self.set_power(False)
    def invoke(self):
        return self.command()
    def cget(self,key):
        return self.text if key=='text' else super().cget(key)
    def set_power(self,on):
        self.on=on
        self.text='전원 OFF 하기' if on else '전원 ON 하기'
        self.draw()
    def draw(self):
        # Render a rounded rectangle with subpixel coverage, independent of Tk polygon aliasing.
        self.delete('all')
        fill='#F6C7CB' if self.on else '#BCEBD0'
        fg='#7D2633' if self.on else '#18583C'
        focused=self.focus_get()==self
        key=(self.on,focused)
        if not hasattr(self,'_images'):
            self._images={}
        if key not in self._images:
            def rgb(value):
                return tuple(int(value[i:i+2],16) for i in (1,3,5))
            bg=rgb(HEADER); inside=rgb(fill); border=rgb('#FFFFFF') if focused else inside
            pixels=bytearray()
            def rounded(x,y,left,top,right,bottom,radius):
                cx=max(left+radius,min(x,right-radius))
                cy=max(top+radius,min(y,bottom-radius))
                return (x-cx)**2+(y-cy)**2<=radius**2
            for y in range(36):
                for x in range(138):
                    sums=[0,0,0]
                    for dy in (.125,.375,.625,.875):
                        for dx in (.125,.375,.625,.875):
                            xx=x+dx; yy=y+dy
                            color=bg
                            if rounded(xx,yy,3,3,135,33,8):
                                color=inside if not focused or rounded(xx,yy,4,4,134,32,7) else border
                            for k in range(3): sums[k]+=color[k]
                    pixels.extend((v+8)//16 for v in sums)
            self._images[key]=tk.PhotoImage(master=self,data=b'P6\n138 36\n255\n'+bytes(pixels),format='PPM')
        self.create_image(0,0,image=self._images[key],anchor='nw')
        self.create_text(69,18,text=self.text,fill=fg,font=('Malgun Gothic',11,'bold'))

# Normal/informational colors by row; alarm and unavailable tones override these.
ROW_PALETTE=(('#DDECFB','#235989'),('#DCF5E6','#166534'),
             ('#EDE3F8','#63408A'),('#DDF2F5','#17606B'))

class StateCards:
    """Compact state-card layout. Supports explicit row grouping."""
    def __init__(self,parent,keys=None,columns=4,rows=None,category_style=False):
        self.cells={}
        self.last={}
        self.keys=[]
        self.row_colors={}
        self.category_style=category_style
        if rows is None:
            rows=[]
            source=keys or []
            for start in range(0,len(source),columns):
                rows.append(source[start:start+columns])
        self.rows=rows
        # All rows share the same equal-width columns as the contact row.
        for c in range(max(3, max((len(row) for row in rows), default=0))):
            parent.columnconfigure(c, weight=1, uniform="state")
        for r,row_keys in enumerate(rows):
            for c,key in enumerate(row_keys):
                self.keys.append(key)
                self.row_colors[key]=ROW_PALETTE[r % len(ROW_PALETTE)]
                base_bg,base_fg=self.row_colors[key]
                card=tk.Frame(parent,bg=base_bg if category_style else '#E9EFF5',padx=7,pady=3)
                card.grid(row=r,column=c,sticky='nsew',padx=2,pady=2)
                title=tk.Label(card,text=key,bg=base_bg if category_style else '#E9EFF5',fg=base_fg if category_style else '#475569',font=('Malgun Gothic',9))
                title.pack(side='left')
                val=tk.Label(card,text='—',bg='#E9EFF5',fg='#475569',font=('Malgun Gothic',10,'bold'),anchor='e')
                val.pack(side='right',padx=(8,0),ipadx=5 if category_style else 0,ipady=1 if category_style else 0)
                self.cells[key]=(card,title,val)
    def update(self,values):
        for key in self.keys:
            item=values.get(key,('미확인','neutral'))
            if self.last.get(key)==item:
                continue
            self.last[key]=item
            text,tone=item
            bg,fg=self.row_colors[key] if tone in ('good','info') else PALETTE[tone]
            card,title,val=self.cells[key]
            card_bg,card_fg=self.row_colors[key] if self.category_style else (bg,fg)
            card.configure(bg=card_bg)
            title.configure(bg=card_bg,fg=card_fg)
            val.configure(text=text,bg=bg,fg=fg)

def flag(v,yes='허가',no='금지',bad=False):
    return (yes if v else no,('bad' if v else 'good') if bad else ('good' if v else 'warn'))

def contact(c,i):
    if not c&8:
        return ('미확인','neutral')
    closed=bool(c&(1<<i))
    normal=closed if i<2 else not closed
    return ('Close' if closed else 'Open','good' if normal else 'bad')

def mode_value(mode):
    return (mode, 'bad' if mode=='보호/고장' else 'neutral' if mode in ('전원 OFF','Sleep','초기') else 'info')

HELP={
'운전 / 상태': [('전원 / 통신','상단 전원 버튼은 장비의 응용 계층 동작을 시작하거나 중지합니다. COM 연결은 별도입니다. CAN 송수신 허용은 장애 주입용입니다.'),('STAT · 0x181','팩 전압(V), 전류(A: 충전 + / 방전 -), SOC(충전율), SOH(건강도), 잔여 용량(Ah). N/A는 무효값입니다.'),('LIM · 0x1A1','충전 전압·전류 상한과 방전 전류 상한·전압 하한. 배터리 허가가 없으면 해당 전류 상한은 0입니다.'),('STATE · 0x1E1','운전 모드, 충·방전 허가 및 경로, CAN 제어 활성, 초기화, 접점 상태를 표시합니다. 카드 배경과 항목명은 행별 파스텔 색(운전 모드: 파랑, 충·방전 허가: 민트, HB/CAN: 연보라, 접점: 청록)을 유지합니다. 오른쪽 상태값만 주황(제한/대기), 빨강(이상), 회색(미확인/OFF)으로 구분합니다.'),('접점 1 / 2 / 3','접점 1은 충전 보호, 2는 방전 보호: 정상 Close. 접점 3은 Fault: 정상 Open. 만충 전압 차단만 발생하면 접점 1은 Close 유지. 정보 유효 비트가 없으면 미확인.'),('제어 / 시험','정류기 CMD(0x121)는 충·방전 허가/금지 및 경보 재평가 요청, REQ(0x201)는 상태 즉시 조회입니다. ACK(0x141)로 결과 확인. 배터리의 로컬 허가와 보호가 우선합니다. 배터리 입력값은 물리 모델이 아닌 독립 시험값입니다.')],
'셀 / 온도':[('THERM · 0x1C1','최고/최저 셀 전압(mV), 최고/최저 온도(°C). 1초 주기 송신. 배터리에서 시험값을 변경하면 정류기에 반영됩니다.'),('N/A','측정값 무효를 모의합니다. 실제 온도에 따른 자동 보호는 구현하지 않았습니다.')],
'제품 정보':[('INFO · 0x221','FW major/minor/patch, 직렬 셀 수, 정격 용량(Ah), 공칭 전압(V). 정류기의 INFO 즉시 조회 요청에 응답합니다.'),('버전 구분','FW 버전과 CAN Protocol 1.2는 별개입니다. 기본 셀 수와 용량은 시험용 초기값입니다.')],
'보호 / 경보 / 고장':[('ALM · 0x161','Warning / Protection / Fault 각 16비트 영역. 표시된 숫자는 비트 번호입니다. 1초 주기 또는 변경 시 송신.'),('Warning','경보 상태이며 반드시 전원 차단을 의미하지 않습니다.'),('Protection','충전/방전 보호 조건입니다. 만충 예외 및 Indoor 전용 ΔT 조건이 반영됩니다.'),('Fault','센서/보호장치 고장, 셀 편차 등 내부 이상입니다. 접점 3은 규격에 지정된 Fault에만 반응합니다.'),('시험 방법','배터리에서 체크박스로 알람을 주입하고 정류기 표시 및 접점·허가 상태를 확인합니다. 실제 보호 임계값 시험은 별도입니다.')],
'접점 / 장애 주입':[('접점 정보','유효 여부 및 출력 명령값/실측 피드백(가상) 구분을 설정합니다.'),('Heartbeat 장애','HB 요청 무시, HBR 응답 유실, Echo 오류를 각각 시험합니다. Protocol Minor 0/1은 비호환 시험입니다.'),('ACK / DLC','ACK 유실 횟수, Busy 강제, 잘못된 DLC로 예외 처리 및 재전송을 검증합니다.')],
'통신 진단':[('HB / HBR','0x101 요청 500ms 주기, 0x111 응답 100ms 이내. 유효 응답 연속 3회 및 필수 상태 확인 후 제어 활성화. 1.5초 이상 응답 없음은 장애.'),('RTT / 유실 / 오류','RTT는 왕복 시간(ms), 유실은 응답 시간 초과 횟수, 오류는 Counter/버전 등 불일치 횟수입니다.'),('VALID / STALE','최근 수신 데이터 유효/만료 상태. OFF는 마지막 STATE로 확인한 상태이며 무응답만으로 확정할 수 없습니다.')],
'실시간 CAN 통신 상황':[('사용 방법','메뉴를 선택하면 현재 장치 기준 TX(Transmit, 송신) 및 RX(Receive, 수신)의 초당 패킷 수를 측정합니다. 녹색 TX 실선, 파란색 RX 점선입니다. 다른 메뉴로 이동하면 측정 및 화면 갱신을 중지하며 다시 선택하면 새로 시작합니다.'),('집계 방식','기존 프로그램 카운터 차이를 실제 경과 시간으로 나눕니다. 1초마다 갱신하고 최근 60초만 메모리에 유지합니다. 별도의 파일 저장은 하지 않습니다.'),('통신 판단','TX는 시리얼 전송 성공이며 실제 CAN ACK 보장이 아닙니다. RX는 기존 앱 수신 카운터 기준입니다. 패킷이 있어도 HB/HBR, 오류, 제어 상태를 별도로 확인해야 합니다.')],
'CAN 로그':[('화면 추적','스크롤을 위로 이동하면 화면 고정, 맨 아래로 이동하면 자동 추적 복귀. 일시정지 체크 또는 최신 로그로 이동 버튼도 사용 가능합니다.'),('메모리 관리','최근 10,000행, 화면 최대 2,000행, 100ms 갱신. CSV 저장은 메모리 로그를 저장하며 지우기는 저장 파일을 삭제하지 않습니다.'),('실시간 저장','폴더와 보관 파일 수 지정 후 체크. 신규 로그부터 파일당 최대 5MB로 분할. 기본 20개, 현재 세션에서만 오래된 파일 삭제. 저장 큐 초과 시 누락 표시.'),('로그 방향','TX/RX는 송수신, ERR는 오류, TIMEOUT은 응답 지연, DROP은 장애 주입, SYS는 시스템 이벤트입니다. TX는 시리얼 전송 수락이며 실제 CAN ACK 보장이 아닙니다.')],
'USB2CANFD / SLCAN 연결':[('COM 포트','각 프로그램은 서로 다른 USB2CANFD COM 포트를 사용합니다. 연결/해제는 물리 어댑터 관리입니다.'),('속도','Serial baud와 CAN kbps는 별개입니다. 양쪽 CAN 속도를 일치시키십시오. 기본 250kbps, 500kbps 선택 가능.'),('전원','응용 전원 OFF는 USB 장치를 물리적으로 끄지 않습니다. CAN 하드웨어 ACK는 남을 수 있습니다.')]
}

def show_help(root,name,sections=None):
    sections = glossary_sections(sections or [(name, HELP.get(name, []))])
    win=tk.Toplevel(root)
    win.title(name+' | 내용 설명')
    win.geometry('850x680' if sections else '690x580')
    win.minsize(480,360)
    win.transient(root)
    head=tk.Frame(win,bg=HEADER,padx=18,pady=14)
    head.pack(fill='x')
    tk.Label(head,text=name,fg='white',bg=HEADER,font=('Malgun Gothic',17,'bold')).pack(anchor='w')
    tk.Label(head,text='CAN Rev 0.3  |  메뉴 사용 가이드',fg='#85F0AC',bg=HEADER).pack(anchor='w')
    foot=ttk.Frame(win,padding=8)
    foot.pack(side='bottom',fill='x')
    ttk.Button(foot,text='닫기',command=win.destroy).pack(side='right')
    body=ttk.Frame(win)
    body.pack(fill='both',expand=True)
    text=tk.Text(body,wrap='word',bg='#F6F8FB',fg='#263C50',padx=18,pady=12,relief='flat',font=('Malgun Gothic',11))
    scroll=ttk.Scrollbar(body,command=text.yview)
    text.configure(yscrollcommand=scroll.set)
    scroll.pack(side='right',fill='y')
    text.pack(fill='both',expand=True)
    text.tag_configure('heading',font=('Malgun Gothic',12,'bold'),foreground='#235989',spacing1=12,spacing3=4)
    text.tag_configure('body',spacing3=8,lmargin1=8,lmargin2=8)
    if sections:
        text.tag_configure('section',font=('Malgun Gothic',13,'bold'),foreground='#17334d',background='#DDECFB',spacing1=16,spacing3=8)
        nav=ttk.Frame(head); nav.pack(fill='x',pady=(10,0))
        choice=tk.StringVar(value=sections[0][0])
        combo=ttk.Combobox(nav,textvariable=choice,values=[x[0] for x in sections],state='readonly',width=42); combo.pack(side='left',fill='x',expand=True)
        def jump(event=None):
            index=[x[0] for x in sections].index(choice.get()); text.yview('section_'+str(index))
        combo.bind('<<ComboboxSelected>>',jump)
        ttk.Button(nav,text='이동',command=jump).pack(side='left',padx=5)
        for i,(section,entries) in enumerate(sections):
            text.mark_set('section_'+str(i),'end-1c'); text.mark_gravity('section_'+str(i),'left')
            text.insert('end',section+'\n','section')
            for title,desc in entries:
                text.insert('end',title+'\n','heading'); text.insert('end',desc+'\n','body')
    else:
        for title,desc in HELP.get(name,[]):
            text.insert('end',title+'\n','heading')
            text.insert('end',desc+'\n','body')
    text.configure(state='disabled')
    return win


def show_action_notice(root, label, detail='버튼을 선택했습니다. ACK 결과는 별도 확인하십시오.'):
    """Non-modal notice; the CAN event loop continues during the one-second display."""
    previous=getattr(root,'_action_notice',None)
    if previous is not None and previous.winfo_exists():
        previous.destroy()
    win=tk.Toplevel(root)
    root._action_notice=win
    win.title('제어 버튼 알림')
    win.transient(root)
    win.resizable(False,False)
    win.configure(bg='#F6F8FB')
    head=tk.Label(win,text=label+' 버튼 클릭',bg=HEADER,fg='#85F0AC',font=('Malgun Gothic',13,'bold'),padx=18,pady=12)
    head.pack(fill='x')
    tk.Label(win,text=detail,bg='#F6F8FB',fg='#263C50',wraplength=350,justify='center',padx=18,pady=12).pack(fill='x')
    timer=None
    def dismiss():
        if timer is not None:
            try: win.after_cancel(timer)
            except tk.TclError: pass
        if win.winfo_exists(): win.destroy()
    button=ttk.Button(win,text='확인',command=dismiss)
    button.pack(pady=(0,10))
    win.protocol('WM_DELETE_WINDOW',dismiss)
    win.update_idletasks()
    w=max(380,win.winfo_reqwidth()); h=win.winfo_reqheight()
    x=root.winfo_rootx()+(root.winfo_width()-w)//2
    y=root.winfo_rooty()+(root.winfo_height()-h)//2
    win.geometry(f'{w}x{h}+{max(0,x)}+{max(0,y)}')
    win.lift()
    timer=win.after(1000,dismiss)
    return win


def configure_menu_tabs(style):
    """Keep the original clam palette except for the selected menu tab."""
    tab = 'TNotebook.Tab'
    for option, color in (('background', '#BCEBD0'), ('foreground', '#18583C')):
        original = style.map(tab, query_opt=option) or style.map('.', query_opt=option)
        style.map(tab, **{option: [('selected', '!disabled', color)] + original})


def set_window_icon(root, role):
    """Use the packaged icon regardless of the current working directory."""
    from pathlib import Path
    import sys
    base = Path(getattr(sys, '_MEIPASS', Path(__file__).resolve().parent)) / 'icons'
    try:
        if sys.platform == 'win32':
            root.iconbitmap(default=str(base / (role + '.ico')))
        else:
            root._app_icon = tk.PhotoImage(file=str(base / (role + '.png')))
            root.iconphoto(True, root._app_icon)
    except (tk.TclError, OSError) as exc:
        # Missing icon must not prevent CAN simulator startup.
        print(f'Window icon unavailable: {exc}', file=sys.stderr)
