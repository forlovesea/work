"""Relay registration. Never store codes or SMTP credentials in audit records."""
import getpass
import secrets
import queue
import re
import smtplib
import ssl
import threading
import time
from email.message import EmailMessage
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog

from .field import utc
from .pair_ui import USERS, valid_unlock


def address(value):
    if len(value)>254 or not re.fullmatch(r"[\w.+%-]+@[\w.-]+\.[A-Za-z]{2,63}",value,re.ASCII):
        raise ValueError('이메일 주소를 확인하세요.')
    return value


def send(config,to,line):
    host,port=config['host'],int(config['port'])
    sender=address(config['sender'])
    message=EmailMessage()
    message['From']=sender
    message['To']=address(to)
    message['Subject']='챔버 누수 감시 · 휴대전화 등록'
    _,server,code,role=line.split('|')
    message.set_content(f"""서버 {server}   권한 {role}
{'공용 코드 · 10분 내 1회 사용' if role=='guest' else '개인 영구 코드 · 다른 기기에 등록하면 기존 휴대전화 연결이 해제됩니다.'} 다른 사람에게 전달하지 마세요.
아래 한 줄을 복사해 앱에서 ‘이메일 등록 정보 붙여넣기’를 누르고 서버 확인 후 등록하세요.

{line}

수동 입력용 코드
{code}
""")
    context=ssl.create_default_context()
    with (smtplib.SMTP_SSL(host,port,timeout=15,context=context) if port==465
          else smtplib.SMTP(host,port,timeout=15)) as client:
        if port!=465:client.starttls(context=context)
        client.login(config['user'],config['password'])
        client.send_message(message)


class Invitations:
    def __init__(self,book,field,settings,qr,photo):
        self.field,self.settings,self.qr,self.photo=field,settings,qr,photo
        self.db=field.events.db
        self.db.execute('create table if not exists delivery(ts,operator,role,name,recipient,channel,result)')
        self.busy=False
        self.windows={}
        page=self.page=ttk.Frame(book,padding=16)
        book.add(page,text=' 등록 코드 ')
        ttk.Label(page,text='Ubuntu Relay  /  휴대전화 등록',style='Heading.TLabel').pack(anchor='w')
        ttk.Label(page,text='개인 영구 코드 · ID당 휴대전화 1대  /  공용 코드 · 10분 내 1회').pack(anchor='w',pady=6)
        row=ttk.Frame(page)
        row.pack(fill='x')
        self.select=ttk.Combobox(row,state='readonly',width=31)
        self.select.pack(side='left')
        for text,action in [('QR 발급',lambda:self.start(False)),('이메일 전송',lambda:self.start(True)),('개인 등록 취소',lambda:self.start(False,True)),('SMTP 설정',self.configure)]:
            ttk.Button(row,text=text,command=action).pack(side='left',padx=4)
        self.status=ttk.Label(page,text='공용은 별도 제어 권한으로 발급됩니다.',style='Sea.TLabel')
        self.status.pack(anchor='w',pady=10)
        ttk.Label(page,text='전달 이력 · 최근 200건 (UTC)  /  메일 접수는 수신함 도착을 보장하지 않습니다.').pack(anchor='w')
        self.table=ttk.Treeview(page,columns=list('abcdefg'),show='headings',height=11)
        for key,title,w in zip('abcdefg',['시간','발급자','권한','ID','수신 주소','방식','결과'],[160,95,70,90,185,65,100]):
            self.table.heading(key,text=title)
            self.table.column(key,width=w,minwidth=40)
        scroll=ttk.Scrollbar(page,command=self.table.yview)
        scroll.pack(side='right',fill='y')
        self.table.configure(yscrollcommand=scroll.set)
        self.table.pack(fill='both',expand=True)
        def refresh(event=None):
            index=max(0,self.select.current())
            self.select['values']=[r+' / '+settings.data['accounts'].get(r,{}).get('name','미등록') for r in USERS]+['공용 / 제어 가능']
            self.select.current(index)
        book.bind('<<NotebookTabChanged>>',refresh,add='+')
        refresh()
        self.history()

    def history(self):
        self.table.delete(*self.table.get_children())
        for row in self.db.execute('select * from delivery order by rowid desc limit 200'):
            self.table.insert('','end',values=row)

    def configure(self):
        win=tk.Toplevel(self.page)
        win.title('발신 메일 설정 · TLS 필수')
        win.transient(self.page.winfo_toplevel())
        win.grab_set()
        boxes={}
        for key,title in zip(('host','port','sender','user','password'),('SMTP 서버','465 SSL / 587 STARTTLS','발신 이메일','로그인 ID','메일 앱 암호')):
            ttk.Label(win,text=title).pack(anchor='w',padx=16,pady=4)
            b=boxes[key]=ttk.Entry(win,width=44,show='*' if key=='password' else '')
            b.insert(0,self.settings.data.get('smtp',{}).get(key,'587' if key=='port' else ''))
            b.pack(padx=16)
        def save():
            values={k:b.get() if k=='password' else b.get().strip() for k,b in boxes.items()}
            try:
                address(values['sender'])
                if not all(values.values()) or values['port'] not in ('465','587') or not re.fullmatch('[a-zA-Z0-9.-]+',values['host']):
                    raise ValueError()
                self.settings.save(smtp=values)
            except (ValueError,OSError,RuntimeError):
                return messagebox.showerror('저장 실패','서버, 포트, 발신 주소, 인증 정보와 저장 권한을 확인하세요.',parent=win)
            win.destroy()
        ttk.Button(win,text='Windows 계정으로 암호화 저장',command=save).pack(pady=14)

    def start(self,mail,revoke=False):
        if self.busy:return
        st=self.field.station
        def notify(text):self.status.configure(text=text)
        if not st or not st.connected or not st.invite_ready:
            return notify('Ubuntu Relay WSS 연결 및 서버 v0.0.20 업데이트를 확인하세요.')
        role=(*USERS,'guest')[self.select.current()]
        row=self.settings.data['accounts'].get(role,{})
        name=row.get('name','공용' if role=='guest' else role)
        if role!='guest' and not st.personal:return notify('개인 영구 코드 사용 전 Ubuntu v0.0.20으로 업데이트하세요.')
        if revoke and role=='guest':return notify('개인 ID를 선택하세요.')
        config=self.settings.data.get('smtp')
        if mail and not config:return self.configure()
        if role=='guest':
            if not valid_unlock(simpledialog.askstring('공용 등록','공용 제어 발급 암호',show='*')):
                return notify('공용 발급 취소 또는 암호 오류')
        elif not row and not revoke:return notify('앱 사용자 관리에서 ID를 먼저 등록하세요.')
        to=''
        if mail:
            to=(simpledialog.askstring('공용 등록','받는 이메일 주소') or '').strip() if role=='guest' else row.get('email','')
            try:address(to)
            except ValueError:return notify('받는 이메일 주소를 확인하세요. 개인 이메일은 앱 사용자 관리에서 저장합니다.')
        channel='취소' if revoke else '이메일' if mail else 'QR'
        warning='공용 제어 권한이 부여됩니다.' if role=='guest' else '개인 영구 코드입니다. 다른 기기가 등록하면 기존 연결이 해제됩니다.'
        question='개인 코드와 연결을 즉시 해제할까요?' if revoke else f'{warning}\n{channel}로 코드를 전달할까요?'
        if not messagebox.askyesno('휴대전화 등록',f'{name} ({role})  {to}\n{question}'):return
        if self.field.station is not st or not st.connected:return notify('WSS 연결 확인 필요')
        def log(result):
            with self.db:
                self.db.execute('insert into delivery values(?,?,?,?,?,?,?)',(utc(),getpass.getuser(),role,name,to,channel,result))
            self.history()
            notify(name+' · '+channel+' · '+result)
        replies=queue.Queue()
        begin=time.monotonic()
        if st.invites.full():return notify('이전 발급 요청 처리 중')
        if role!='guest' and role in self.windows and self.windows[role].winfo_exists():
            self.windows[role].destroy()
        request=role
        if role!='guest':
            codes=dict(row.get('relay_codes',{}))
            if revoke:
                codes.pop(st.host,None)
                request=dict(slot=role,revoke=True)
            else:
                request=dict(slot=role,code=codes.setdefault(st.host,secrets.token_urlsafe(24)),name=name)
            if row and not revoke:
                try:self.settings.save(accounts={**self.settings.data['accounts'],role:{**row,'relay_codes':codes}})
                except (OSError,RuntimeError):return notify('개인 코드 암호화 저장 실패')
        self.busy=True
        log('취소 요청' if revoke else '발급 요청')
        st.invites.put_nowait((request,begin+8,replies))
        def finish(result):
            self.busy=False
            log(result)
        def poll():
            if time.monotonic()-begin>15:return finish('결과 미확인')
            if replies.empty():return self.page.after(150,poll)
            code=replies.get()
            if revoke:
                if code!='revoked':return finish('해제 실패')
                if row:
                    try:self.settings.save(accounts={**self.settings.data['accounts'],role:{**row,'relay_codes':codes}})
                    except (OSError,RuntimeError):return finish('서버 해제 · 저장 실패')
                return finish('해제 완료')
            if role!='guest' and code!=request['code']:return finish('코드 불일치')
            if not code or not re.fullmatch('[A-Za-z0-9_-]{32}',code):return finish('발급 실패')
            line=f'CLMR1|{st.host}|{code}|{role}'
            if getattr(self.field,'closing',False):return finish('종료로 전달 취소')
            if not mail:
                win=tk.Toplevel(self.page)
                if role!='guest':self.windows[role]=win
                win.title(name+' · '+role)
                image=self.photo(self.qr(line))
                label=ttk.Label(win,image=image)
                label.image=image
                label.pack()
                ttk.Label(win,text='공용 · 10분 내 1회 사용' if role=='guest' else '개인 영구 코드 · 화면만 10분 후 닫힙니다.').pack(padx=12,pady=8)
                win.after(max(1,int((begin+600-time.monotonic())*1000)),win.destroy)
                return finish('QR 표시')
            log('전송 중')
            done=queue.Queue()
            def worker():
                try:send(config,to,line)
                except Exception:done.put('전송 실패')
                else:done.put('SMTP 접수')
            def wait():
                if done.empty():self.page.after(200,wait)
                else:finish(done.get())
            threading.Thread(target=worker,daemon=True).start()
            wait()
        poll()
