import tkinter as tk
from tkinter import ttk,messagebox,simpledialog
import secrets
from .preferences import derive

def valid_unlock(value):
    return bool(value and secrets.compare_digest(derive(value,'89a643c0ecd99849313383ad609e0fb4'),'f810a7ec7b4f84d10183085904db5a092067fb5a7443311c2feea7bf2ae7a620'))

import cv2 as cv
import numpy as np
from .local_tls import LocalTLS,USERS
from .station import Station


class PairUI:
    def __init__(self,panel,field,code,info,photo,settings):
        self.settings=settings
        self.field,self.code,self.info,self.photo=field,code,info,photo
        self.local=self.timer=None
        roles=ttk.Frame(panel)
        roles.pack(fill='x',pady=5)
        ttk.Label(roles,text='앱 ID').pack(side='left')
        self.role=tk.StringVar(master=roles,value='viewer2')
        self.select=ttk.Combobox(roles,state='readonly',width=34)
        self.select.pack(side='left',padx=6)
        self.select.bind('<<ComboboxSelected>>',self.choose)
        self.sync()
        self.open_mode=tk.BooleanVar(master=roles,value=False)
        self.unlock=ttk.Checkbutton(roles,text='앱 사용자 제한 없음',variable=self.open_mode,command=self.toggle_public)
        self.unlock.pack(side='left',padx=4)
        ttk.Button(roles,text='공용 QR',command=self.show_public).pack(side='left')
        bar=ttk.Frame(panel)
        bar.pack(fill='x')
        self.lan_actions=ttk.Frame(bar)
        self.lan_actions.pack(side='left')
        for name,fn in [('QR 발급',self.register),('QR 숨기기',self.hide),('등록 취소',self.revoke)]:
            ttk.Button(self.lan_actions,text=name,command=fn).pack(side='left',padx=2)
        self.roles=roles
        self.bar=bar

    def toggle_public(self):
        if self.open_mode.get():
            self.open_mode.set(False)
            value=simpledialog.askstring('공용 접속 허용','같은 네트워크에서 공용 QR로 영상·상태·알람 조회 및 실제 P110M 전원 제어가 가능합니다.\n설정 암호를 입력하세요.',show='*',parent=self.roles)
            if value is None:return
            if not valid_unlock(value):
                return messagebox.showerror('인증 실패','설정 암호가 일치하지 않습니다.')
            self.open_mode.set(True)
            if self.local:self.show_public()
            else:self.info.configure(text='공용 접속 허용 · 시작하면 공용 QR이 표시됩니다.')
        else:
            self.hide()
            if self.local:
                self.field.station.shared_generation=None
                if getattr(self.field,'guest_pending',False):self.field.disarm()
                try:self.local.shared(False)
                except (RuntimeError,TimeoutError):
                    self.stop()
                    return messagebox.showerror('공용 접속','공용 접속 해제를 확인할 수 없어 TLS 연결을 종료했습니다.')
            self.info.configure(text='공용 접속 종료 · ID와 암호 필요')

    def show_public(self):
        if not self.open_mode.get():
            return messagebox.showinfo('공용 QR','앱 사용자 제한 없음에 체크하고 설정 암호를 입력하세요.')
        if not self.local:return messagebox.showinfo('공용 QR','먼저 시작을 누르세요.')
        self.hide()
        payload=self.local.shared(True)
        self.field.station.shared_generation=self.local.backend.state.mobile.guests.generation
        self.display(payload)
        self.info.configure(text='공용 10분 내 1회 · 다음 기기는 새 QR 발급 · 체크 해제 시 모두 종료')

    def sync(self):
        accounts=self.settings.data['accounts']
        self.select['values']=[('제어' if u=='operator' else '조회 '+u[-1])+'  /  '+accounts.get(u,{}).get('name','미등록') for u in USERS]
        self.select.current(USERS.index(self.role.get()))

    def choose(self,event=None):
        self.role.set(USERS[self.select.current()])
        self.hide()

    def manage(self,book):
        page=ttk.Frame(book,padding=20)
        book.add(page,text=' 앱 사용자 관리 ')
        ttk.Label(page,text='휴대전화별 ID 등록 및 변경',style='Heading.TLabel').pack(anchor='w')
        ttk.Label(page,text='제어 1명 · 조회 4명   /   저장 또는 삭제하면 해당 ID의 기존 연결이 해제됩니다.').pack(anchor='w',pady=10)
        slot=ttk.Combobox(page,state='readonly',width=38)
        slot.pack(anchor='w')
        boxes=[]
        for label in ('사용자 ID (영문, 숫자, . _ -)','새 암호 (8~128자)','암호 다시 입력'):
            ttk.Label(page,text=label).pack(anchor='w',pady=(10,2))
            box=ttk.Entry(page,width=40,show='*' if boxes else '')
            box.pack(anchor='w')
            boxes.append(box)
        name,pw,again=boxes
        ttk.Label(page,text='이메일 · 주소만 변경할 때 암호는 비워 두세요').pack(anchor='w')
        email=ttk.Entry(page,width=40)
        email.pack(anchor='w')
        def load(event=None):
            i=max(0,slot.current())
            slot['values']=self.select['values']
            slot.current(i)
            for b in boxes:b.delete(0,'end')
            email.delete(0,'end')
            email.insert(0,self.settings.data['accounts'].get(USERS[i],{}).get('email',''))
            name.insert(0,self.settings.data['accounts'].get(USERS[i],{}).get('name',''))
        slot.bind('<<ComboboxSelected>>',load)
        load()
        def change(delete=False):
            user=USERS[slot.current()]
            if delete and not messagebox.askyesno('삭제','선택한 앱 사용자를 삭제하시겠습니까?'):return
            try:
                if not delete and pw.get()!=again.get():raise ValueError('암호가 일치하지 않습니다.')
                def invalidate():
                    if self.local and (delete or pw.get()):
                        self.local.revoke(user)
                        self.hide()
                self.settings.update(user,None if delete else name.get().strip(),pw.get(),invalidate,email.get().strip())
            except ValueError as exc:
                return messagebox.showerror('등록 확인',str(exc))
            except (OSError,RuntimeError):
                return messagebox.showerror('저장 실패','연결 및 설정 파일을 확인하세요.')
            self.role.set(user)
            self.sync()
            load()
            messagebox.showinfo('앱 사용자','삭제 완료' if delete else '저장 완료 · Ubuntu는 등록 코드 탭, 현장 TLS는 첫 탭에서 발급하세요.')
        bar=ttk.Frame(page)
        bar.pack(anchor='w',pady=16)
        ttk.Button(bar,text='등록 / 변경 저장',style='Sea.TButton',command=change).pack(side='left')
        ttk.Button(bar,text='사용자 삭제',command=lambda:change(True)).pack(side='left',padx=8)
        ttk.Button(bar,text='현장 TLS QR 발급',command=lambda:(self.role.set(USERS[slot.current()]),self.sync(),book.select(0),self.register())).pack(side='left')

    def hide(self,event=None):
        if not self.local:return
        if self.timer:
            self.code.after_cancel(self.timer)
            self.timer=None
        self.code.configure(image='')
        self.code.image=None
        self.info.configure(text='ID 선택 후 QR 발급 · 개인 코드는 계속 사용 가능')

    def revoke(self):
        if self.local:
            self.hide()
            user=self.role.get()
            self.local.revoke(user)
            record=self.settings.data['accounts'].get(user)
            if record:
                record.pop('lan_code',None)
                self.settings.save(accounts=self.settings.data['accounts'])
            self.info.configure(text=self.role.get()+' 등록 취소됨')

    def register(self):
        if not self.local:return messagebox.showinfo('등록','먼저 카메라 연결 탭에서 시작을 누르세요.')
        self.hide()
        user=self.role.get()
        record=self.settings.data['accounts'].get(user)
        if not record:return messagebox.showinfo('등록','앱 사용자 관리에서 ID와 암호를 등록하세요.')
        if 'lan_code' not in record:
            record={**record,'lan_code':secrets.token_urlsafe(24)}
            self.settings.save(accounts={**self.settings.data['accounts'],user:record})
        self.display(self.local.pairing(user,record))
        self.info.configure(text=f'{record["name"]} · 개인 영구 코드 · 화면만 10분 후 닫힙니다.')
        self.timer=self.code.after(600000,self.hide)

    def display(self,payload):
        matrix=cv.QRCodeEncoder_create().encode(payload)
        matrix=np.pad(matrix,4,constant_values=255)
        self.code.image=self.photo(cv.resize(matrix,None,fx=4,fy=4,interpolation=cv.INTER_NEAREST))
        self.code.configure(image=self.code.image)

    def start(self,ip):
        self.local=LocalTLS(ip,journal_path=self.field.events.path,settings=self.settings)
        self.field.station=Station(f'{ip}:11443',self.local.token,self.local.context)
        self.field.station.worker.start()
        self.field.ws.configure(state='disabled')
        self.hide()
        if self.open_mode.get():self.show_public()

    def stop(self):
        self.open_mode.set(False)
        self.sync()
        if not self.local:return
        self.hide()
        self.field.disarm()
        self.field.station.request_stop()
        self.field.station=None
        self.local.close()
        self.local=None
        self.field.ws.configure(state='normal')
        self.field.ws_status.configure(text='현장 TLS 종료')
