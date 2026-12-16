# -*- coding: utf-8 -*-
"""Bounded CAN log view and asynchronous, size-limited CSV recording."""
import collections, csv, io, queue, threading, time
from datetime import datetime
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

MEMORY_ROWS = 10000
VIEW_ROWS = 2000
FILE_BYTES = 5_000_000
QUEUE_ROWS = 4096
HEADER = ('Time','Direction','CAN ID','Data','Note')

def csv_bytes(row):
    s = io.StringIO(newline='')
    csv.writer(s).writerow(row)
    return s.getvalue().encode('utf-8')

class Recorder:
    """One worker per recording session. Never blocks CAN loop on file writes."""
    def __init__(self, folder, role, keep=20, limit=FILE_BYTES):
        self.folder = Path(folder); self.role = role; self.keep = keep; self.limit = limit
        self.prefix = role + '_' + datetime.now().strftime('%Y%m%d_%H%M%S_%f')
        self.q = queue.Queue(maxsize=QUEUE_ROWS); self.stop = threading.Event()
        self.error = None; self.dropped = 0; self.files = collections.deque(); self.path = None
        self.written = 0; self.index = 0
        self.thread = threading.Thread(target=self.run, daemon=True); self.thread.start()
    def submit(self,row):
        if self.stop.is_set() or self.error: return
        try: self.q.put_nowait(row)
        except queue.Full:
            self.dropped += 1
    def finish(self): self.stop.set()
    def run(self):
        f = None
        header = b'\xef\xbb\xbf' + csv_bytes(HEADER)
        size = 0; last_flush = time.monotonic()
        try:
            while not self.stop.is_set() or not self.q.empty():
                try: row = self.q.get(timeout=.1)
                except queue.Empty: row = None
                if row is not None:
                    data = csv_bytes(row)
                    if len(header)+len(data)>self.limit:
                        raise ValueError('단일 로그 행이 파일 크기 제한을 초과했습니다.')
                    if f is None or size+len(data)>self.limit:
                        if f is not None: f.close(); f=None
                        self.index += 1
                        self.path = self.folder / f'{self.prefix}_{self.index:04d}.csv'
                        f = self.path.open('xb'); f.write(header); size=len(header)
                        self.files.append(self.path)
                        while len(self.files)>self.keep:
                            self.files[0].unlink(); self.files.popleft()
                    f.write(data); size+=len(data); self.written+=1
                if f is not None and time.monotonic()-last_flush>=1:
                    f.flush(); last_flush=time.monotonic()
        except Exception as exc: self.error=str(exc); self.stop.set()
        finally:
            if f is not None:
                try: f.close()
                except Exception as exc: self.error=str(exc)

class LogPanel:
    def __init__(self, parent, role):
        self.parent=parent; self.role=role; self.records=collections.deque(maxlen=MEMORY_ROWS)
        self.rows=collections.deque(); self.pending=collections.deque(maxlen=VIEW_ROWS)
        self.frozen=False; self.rebuild=False; self.rec=None; self.closing=False
        self.pause=tk.BooleanVar(master=parent); self.live=tk.BooleanVar(master=parent)
        self.folder=tk.StringVar(master=parent,value=str(Path.home()/'CAN_Logs'))
        self.keep=tk.StringVar(master=parent,value='20'); self.status=tk.StringVar(master=parent)
        self.disk_status=tk.StringVar(master=parent,value='실시간 저장 OFF')
        bar=ttk.Frame(parent); bar.pack(fill='x',pady=(0,4))
        ttk.Button(bar,text='CSV 저장',command=self.save).pack(side='left')
        ttk.Button(bar,text='로그 지우기',command=self.clear).pack(side='left')
        ttk.Checkbutton(bar,text='화면 로그 일시정지',variable=self.pause,command=self.pause_changed).pack(side='left',padx=5)
        ttk.Button(bar,text='최신 로그로 이동',command=self.resume).pack(side='left')
        ttk.Label(bar,textvariable=self.status).pack(side='right')
        opts=ttk.LabelFrame(parent,text='실시간 CSV 저장 옵션',padding=5); opts.pack(fill='x',pady=4)
        self.check=ttk.Checkbutton(opts,text='실시간 저장',variable=self.live,command=self.toggle); self.check.grid(row=0,column=0,sticky='w')
        self.entry=ttk.Entry(opts,textvariable=self.folder); self.entry.grid(row=0,column=1,sticky='ew',padx=5)
        self.browse_btn=ttk.Button(opts,text='폴더 선택',command=self.browse); self.browse_btn.grid(row=0,column=2)
        ttk.Label(opts,text='파일당 최대 5 MB / 세션당 보관 파일').grid(row=1,column=0,columnspan=2,sticky='w')
        self.keep_box=ttk.Spinbox(opts,from_=1,to=100,textvariable=self.keep,width=6); self.keep_box.grid(row=1,column=2,sticky='w')
        ttk.Label(opts,textvariable=self.disk_status,wraplength=780).grid(row=2,column=0,columnspan=3,sticky='w'); opts.columnconfigure(1,weight=1)
        area=ttk.Frame(parent); area.pack(fill='both',expand=True)
        self.tree=ttk.Treeview(area,columns=('time','dir','id','data','note'),show='headings',height=18)
        for k,t,w in [('time','시각',155),('dir','방향',65),('id','CAN ID',85),('data','HEX Data',240),('note','내용',350)]:
            self.tree.heading(k,text=t); self.tree.column(k,width=w)
        sb=ttk.Scrollbar(area,command=self.tree.yview); self.tree.configure(yscrollcommand=sb.set); sb.pack(side='right',fill='y')
        self.tree.pack(fill='both',expand=True)
        self.timer=parent.after(100,self.refresh)
    def add(self,row):
        # Bound even unusually long transport errors; keep memory predictable.
        row=tuple(str(x)[:2048] for x in row)
        self.records.append(row); self.pending.append(row)
        if self.rec and self.live.get(): self.rec.submit(row)
    def bottom(self): return self.tree.yview()[1]>=.999999
    def pause_changed(self):
        if self.pause.get(): self.frozen=True
        else: self.resume()
    def resume(self):
        self.pause.set(False); self.frozen=False; self.rebuild=True; self.tree.yview_moveto(1)
    def refresh(self):
        if self.closing: return
        # While reviewing old rows, freeze the displayed snapshot completely.
        # Capture and disk recording continue; reaching bottom resumes latest view.
        if self.pause.get() or not self.bottom(): self.frozen=True
        elif self.frozen: self.frozen=False; self.rebuild=True
        if not self.frozen:
            if self.rebuild or len(self.pending)==VIEW_ROWS:
                self.tree.delete(*self.tree.get_children()); self.rows.clear()
                incoming=list(self.records)[-VIEW_ROWS:]; self.rebuild=False
            else: incoming=list(self.pending)
            self.pending.clear()
            if incoming:
                for row in incoming:
                    if len(self.rows)>=VIEW_ROWS: self.tree.delete(self.rows.popleft())
                    self.rows.append(self.tree.insert('', 'end',values=row))
                self.tree.yview_moveto(1)
        self.status.set(('과거 로그 보기' if self.frozen else '실시간 추적')+f' | 메모리 {len(self.records):,}/{MEMORY_ROWS:,}')
        self.check_recorder()
        self.timer=self.parent.after(100,self.refresh)
    def browse(self):
        folder=filedialog.askdirectory(parent=self.parent,initialdir=self.folder.get())
        if folder: self.folder.set(folder)
    def settings(self, enabled):
        for w in (self.entry,self.browse_btn,self.keep_box): w.configure(state='normal' if enabled else 'disabled')
    def toggle(self):
        if not self.live.get():
            if self.rec: self.rec.finish(); self.check.configure(state='disabled')
            return
        if self.rec: self.live.set(False); return
        try:
            if not self.folder.get().strip(): raise ValueError('저장 폴더를 지정하세요.')
            folder=Path(self.folder.get()).expanduser(); folder.mkdir(parents=True,exist_ok=True)
            keep=int(self.keep.get())
            if not 1<=keep<=100: raise ValueError('보관 파일 수는 1~100입니다.')
            self.rec=Recorder(folder,self.role,keep); self.settings(False)
            self.disk_status.set('저장 시작: '+str(folder))
        except Exception as e:
            self.live.set(False); self.disk_status.set('저장 오류: '+str(e))
    def check_recorder(self):
        r=self.rec
        if not r: return
        if r.thread.is_alive():
            self.disk_status.set(('저장 중' if self.live.get() else '저장 종료 처리 중')+f' | {r.written:,}행 | 파일 {r.index} | 누락 {r.dropped} | '+(r.path.name if r.path else '첫 로그 대기'))
        else:
            self.live.set(False); self.rec=None; self.settings(True); self.check.configure(state='normal')
            self.disk_status.set(('저장 오류: '+r.error if r.error else '저장 종료')+f' | {r.written:,}행 | 큐 초과 누락 {r.dropped}'+(f' | 미저장 대기 {r.q.qsize()}행' if r.error else ''))
    def clear(self):
        self.records.clear(); self.pending.clear(); self.rows.clear(); self.tree.delete(*self.tree.get_children()); self.resume()
    def save(self):
        path=filedialog.asksaveasfilename(parent=self.parent,defaultextension='.csv',filetypes=[('CSV','*.csv')])
        if path:
            try:
                with open(path,'w',newline='',encoding='utf-8-sig') as f:
                    w=csv.writer(f); w.writerow(HEADER); w.writerows(self.records)
            except OSError as e: messagebox.showerror('CSV 저장 오류',str(e),parent=self.parent)
    def close(self):
        self.closing=True; self.parent.after_cancel(self.timer)
        if self.rec:
            self.rec.finish(); self.rec.thread.join(timeout=3)
            if self.rec.thread.is_alive() or self.rec.error:
                messagebox.showwarning('로그 저장', '저장 완료를 확인하지 못했습니다: '+str(self.rec.error or '종료 대기 시간 초과'),parent=self.parent)
