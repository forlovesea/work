import tkinter as tk
from tkinter import ttk,messagebox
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
        bar=ttk.Frame(panel)
        bar.pack(fill='x')
        for name,fn in [('QR 발급',self.register),('QR 숨기기',self.hide),('등록 취소',self.revoke)]:
            ttk.Button(bar,text=name,command=fn).pack(side='left',padx=2)
        self.roles=roles
        self.bar=bar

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
        ttk.Label(page,text='휴대전화별 ID 등록 및 변경',font=('Malgun Gothic',15,'bold')).pack(anchor='w')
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
        def load(event=None):
            i=max(0,slot.current())
            slot['values']=self.select['values']
            slot.current(i)
            for b in boxes:b.delete(0,'end')
            name.insert(0,self.settings.data['accounts'].get(USERS[i],{}).get('name',''))
        slot.bind('<<ComboboxSelected>>',load)
        load()
        def change(delete=False):
            user=USERS[slot.current()]
            if delete and not messagebox.askyesno('삭제','선택한 앱 사용자를 삭제하시겠습니까?'):return
            try:
                if not delete and pw.get()!=again.get():raise ValueError('암호가 일치하지 않습니다.')
                def invalidate():
                    if self.local:
                        self.local.revoke(user)
                        self.hide()
                self.settings.update(user,None if delete else name.get().strip(),pw.get(),invalidate)
            except ValueError as exc:
                return messagebox.showerror('등록 확인',str(exc))
            except (OSError,RuntimeError):
                return messagebox.showerror('저장 실패','연결 및 설정 파일을 확인하세요.')
            self.role.set(user)
            self.sync()
            load()
            messagebox.showinfo('앱 사용자','삭제 완료' if delete else '저장 완료 · 첫 탭에서 시작 후 이 ID의 QR을 발급하세요.')
        bar=ttk.Frame(page)
        bar.pack(anchor='w',pady=16)
        ttk.Button(bar,text='등록 / 변경 저장',command=change).pack(side='left')
        ttk.Button(bar,text='사용자 삭제',command=lambda:change(True)).pack(side='left',padx=8)
        ttk.Button(bar,text='이 ID로 QR 발급',command=lambda:(self.role.set(USERS[slot.current()]),self.sync(),book.select(0),self.register())).pack(side='left')

    def hide(self,event=None):
        if not self.local:return
        if self.timer:
            self.code.after_cancel(self.timer)
            self.timer=None
        self.code.configure(image='')
        self.code.image=None
        self.info.configure(text='ID 선택 후 QR 발급 · 같은 ID 재발급 시 기존 연결 해제')

    def revoke(self):
        if self.local:
            self.hide()
            self.local.revoke(self.role.get())
            self.info.configure(text=self.role.get()+' 등록 취소됨')

    def register(self):
        if not self.local:return messagebox.showinfo('등록','먼저 카메라 연결 탭에서 시작을 누르세요.')
        self.hide()
        user=self.role.get()
        record=self.settings.data['accounts'].get(user)
        if not record:return messagebox.showinfo('등록','앱 사용자 관리에서 ID와 암호를 등록하세요.')
        matrix=cv.QRCodeEncoder_create().encode(self.local.pairing(user,record))
        matrix=np.pad(matrix,4,constant_values=255)
        self.code.image=self.photo(cv.resize(matrix,None,fx=4,fy=4,interpolation=cv.INTER_NEAREST))
        self.code.configure(image=self.code.image)
        self.info.configure(text=f'{record["name"]} · 1회용 10분 · 앱에서 스캔 후 QR 숨기기')
        self.timer=self.code.after(600000,self.hide)

    def start(self,ip):
        self.local=LocalTLS(ip)
        self.field.station=Station(f'{ip}:11443',self.local.token,self.local.context)
        self.field.station.worker.start()
        self.field.ws.configure(state='disabled')
        self.hide()

    def stop(self):
        self.sync()
        if not self.local:return
        self.hide()
        self.field.allow.set(False)
        self.field.test.set(False)
        self.field.disarm()
        self.field.station.stop.set()
        self.field.station=None
        self.local.close()
        self.local=None
        self.field.ws.configure(state='normal')
        self.field.ws_status.configure(text='현장 TLS 종료')
