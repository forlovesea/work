# -*- coding: utf-8 -*-
"""Read-only CAN traffic chart; no work in the CAN send/receive path."""
import math
import time
from collections import deque
import tkinter as tk
from tkinter import ttk

TAB_NAME = '실시간 CAN 통신 상황'

class TrafficGraph:
    WINDOW = 60
    INTERVAL = 1000
    TX_COLOR = '#16834A'
    RX_COLOR = '#2563EB'

    def __init__(self, notebook, parent, counters, role):
        self.notebook = notebook
        self.tab = parent.master
        self.counters = counters
        self.samples = deque(maxlen=self.WINDOW + 1)
        self.timer = None
        self.active = False
        self.origin = self.previous_time = 0.0
        self.previous = (0, 0)
        ttk.Label(parent, text=f'{role} 기준 | 실시간 CAN 통신 상황',
                  font=('Malgun Gothic', 16, 'bold')).pack(anchor='w', pady=(8, 6))
        bar = ttk.Frame(parent)
        bar.pack(fill='x', pady=5)
        self.tx_text = tk.StringVar(value='TX 송신: —')
        self.rx_text = tk.StringVar(value='RX 수신: —')
        for var, color in ((self.tx_text, self.TX_COLOR), (self.rx_text, self.RX_COLOR)):
            ttk.Label(bar, textvariable=var, foreground=color,
                      font=('Malgun Gothic', 13, 'bold')).pack(side='left', padx=(8, 28))
        self.canvas = tk.Canvas(parent, bg='white', highlightthickness=1,
                                highlightbackground='#CBD5E1', height=320)
        self.canvas.pack(fill='both', expand=True, pady=6)
        ttk.Label(parent, text='최근 60초 | 1초 간격 | 단위: packets/s (초당 패킷 수) | 저장하지 않음',
                  foreground='#475569').pack(anchor='w', pady=4)
        ttk.Label(parent, text='TX: 시리얼 전송 성공 / RX: 기존 프로그램 수신 카운터 기준.\n'
                  '패킷 발생만으로 CAN 정상 여부를 확정할 수 없습니다. HB/HBR 및 오류 상태도 확인하세요.',
                  foreground='#475569', justify='left').pack(anchor='w', pady=(0, 8))
        notebook.bind('<<NotebookTabChanged>>', self.on_tab, add='+')
        self.canvas.bind('<Configure>', self.on_resize)
        self.canvas.bind('<Destroy>', self.on_destroy, add='+')

    def snapshot(self):
        return self.counters['TX'], self.counters['RX']

    def on_tab(self, event=None):
        if self.notebook.select() == str(self.tab):
            if not self.active:
                self.start()
        else:
            self.stop()

    def start(self):
        if self.active:
            return
        self.active = True
        self.samples.clear()
        self.origin = self.previous_time = time.monotonic()
        self.previous = self.snapshot()
        self.tx_text.set('TX 송신: 측정 중')
        self.rx_text.set('RX 수신: 측정 중')
        self.draw()
        self.timer = self.canvas.after(self.INTERVAL, self.sample)

    def stop(self):
        self.active = False
        if self.timer is not None:
            self.canvas.after_cancel(self.timer)
            self.timer = None

    def on_destroy(self, event):
        self.stop()

    def on_resize(self, event):
        if self.active:
            self.draw()

    def sample(self):
        self.timer = None
        if not self.active:
            return
        # Existing counters are updated in the same Tk event loop; no locks or I/O.
        t = time.monotonic()
        current = self.snapshot()
        elapsed = t - self.previous_time
        if elapsed > 0:
            rates = tuple(max(0, a-b)/elapsed for a,b in zip(current,self.previous))
            self.samples.append((t-self.origin, *rates))
            self.previous, self.previous_time = current, t
            self.tx_text.set(f'TX 송신: {rates[0]:.1f} packets/s')
            self.rx_text.set(f'RX 수신: {rates[1]:.1f} packets/s')
            self.draw()
        if self.active:
            self.timer = self.canvas.after(self.INTERVAL, self.sample)

    def draw(self):
        c = self.canvas
        w, h = c.winfo_width(), c.winfo_height()
        if w < 180 or h < 140:
            return
        c.delete('all')
        l, r, top, bottom = 65, w-25, 30, h-53
        end = max(self.WINDOW, self.samples[-1][0] if self.samples else 0)
        begin = end - self.WINDOW
        visible = [p for p in self.samples if p[0] >= begin]
        peak = max((max(p[1:]) for p in visible), default=0)
        step = max(1, math.ceil(peak/5))
        ymax = step*5
        def x(t): return l+(t-begin)/self.WINDOW*(r-l)
        def y(n): return bottom-n/ymax*(bottom-top)
        for i in range(6):
            yy = y(step*i)
            c.create_line(l, yy, r, yy, fill='#E2E8F0')
            c.create_text(l-9, yy, text=str(step*i), anchor='e', fill='#475569')
        for i in range(7):
            t = begin+10*i
            xx = x(t)
            c.create_line(xx, top, xx, bottom, fill='#E2E8F0')
            c.create_text(xx, bottom+17, text=f'{t:.0f}', fill='#475569')
        c.create_line(l, top, l, bottom, r, bottom, fill='#64748B', width=1)
        c.create_text(l, 12, anchor='w', text='packets/s', fill='#334155')
        c.create_text((l+r)/2, h-12, text='경과 시간 (초)', fill='#334155')
        for index, color, dash in ((1,self.TX_COLOR,None),(2,self.RX_COLOR,(5,3))):
            coords = [v for p in visible for v in (x(p[0]), y(p[index]))]
            if len(coords) >= 4:
                c.create_line(*coords, fill=color, width=2, dash=dash)
            elif coords:
                xx, yy = coords
                c.create_oval(xx-3,yy-3,xx+3,yy+3,fill=color,outline='')
        if not visible:
            c.create_text((l+r)/2,(top+bottom)/2,text='첫 번째 패킷 집계 대기 중',fill='#64748B')
