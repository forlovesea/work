import tkinter as tk
from tkinter import ttk
import cv2 as cv
import numpy as np
from .local_tls import LocalTLS,USERS
from .station import Station


class PairUI:
    def __init__(self,panel,field,code,info,photo):
        self.field,self.code,self.info,self.photo=field,code,info,photo
        self.local=self.timer=None
        roles=ttk.Frame(panel)
        roles.pack(fill='x',pady=5)
        ttk.Label(roles,text='휴대전화 등록 권한').pack(side='left')
        self.role=tk.StringVar(master=roles,value='viewer2')
        self.choices={}
        for user in USERS:
            label='operator (제어 요청)' if user=='operator' else user
            choice=ttk.Radiobutton(roles,text=label,variable=self.role,value=user,command=self.hide)
            choice.pack(side='left',padx=5)
            self.choices[user]=choice
        bar=ttk.Frame(panel)
        bar.pack(fill='x')
        self.legacy=tk.BooleanVar(value=False)
        self.old=ttk.Checkbutton(bar,text='기존 HTTP (비암호화)',variable=self.legacy)
        self.old.pack(side='right')
        for name,fn in [('QR 발급',self.register),('QR 숨기기',self.hide),('등록 취소',self.revoke)]:
            ttk.Button(bar,text=name,command=fn).pack(side='left',padx=2)
        self.roles=roles
        self.bar=bar

    def hide(self,event=None):
        if not self.local:return
        if self.timer:
            self.code.after_cancel(self.timer)
            self.timer=None
        self.code.configure(image='')
        self.code.image=None
        self.info.configure(text='역할 선택 후 QR 발급 · 같은 역할 재발급 시 기존 연결 해제')

    def revoke(self):
        if self.local:
            self.hide()
            self.local.revoke(self.role.get())
            self.info.configure(text=self.role.get()+' 등록 취소됨')

    def register(self):
        if not self.local:return
        self.hide()
        user=self.role.get()
        matrix=cv.QRCodeEncoder_create().encode(self.local.pairing(user))
        matrix=np.pad(matrix,4,constant_values=255)
        self.code.image=self.photo(cv.resize(matrix,None,fx=4,fy=4,interpolation=cv.INTER_NEAREST))
        self.code.configure(image=self.code.image)
        self.info.configure(text=f'{user} · 1회용 10분 · 앱에서 스캔 후 QR 숨기기')
        self.timer=self.code.after(600000,self.hide)

    def start(self,ip):
        self.local=LocalTLS(ip)
        self.field.station=Station(f'{ip}:11443',self.local.token,self.local.context)
        self.field.station.worker.start()
        self.field.ws.configure(state='disabled')
        self.hide()

    def stop(self):
        self.old.configure(state='normal')
        self.role.set('viewer2')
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
