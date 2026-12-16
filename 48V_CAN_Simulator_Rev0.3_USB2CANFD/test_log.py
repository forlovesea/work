# -*- coding: utf-8 -*-
import csv, tempfile, time, tkinter as tk
from pathlib import Path
from can_log import LogPanel, Recorder, FILE_BYTES, MEMORY_ROWS, VIEW_ROWS

def row(i, note='test'):
    return (str(i),'RX','0x181','00 00 00 00 00 00 00 00',note)

def pump(root, duration=.15):
    end=time.monotonic()+duration
    while time.monotonic()<end:
        root.update(); time.sleep(.005)

root=tk.Tk(); root.geometry('1100x650'); p=LogPanel(root,'test'); pump(root)
for i in range(100): p.add(row(i))
pump(root); assert p.bottom() and len(p.rows)==100
p.tree.yview_moveto(.3); pump(root); assert p.frozen
before=p.tree.get_children(); pos=p.tree.yview()
for i in range(100,500): p.add(row(i))
pump(root); assert p.tree.get_children()==before and p.tree.yview()==pos
p.tree.yview_moveto(1); pump(root); assert not p.frozen and p.bottom() and len(p.rows)==500
assert p.tree.item(p.rows[-1],'values')[0]=='499'
p.pause.set(True); p.pause_changed(); pump(root); before=p.tree.get_children()
for i in range(500,12000): p.add(row(i))
pump(root); assert p.tree.get_children()==before and len(p.records)==MEMORY_ROWS and len(p.pending)==VIEW_ROWS
p.pause.set(False); p.pause_changed(); pump(root,.4); assert len(p.rows)==VIEW_ROWS and p.bottom() and p.tree.item(p.rows[-1],'values')[0]=='11999'
for i in range(12000,12200): p.add(row(i))
pump(root); assert len(p.rows)==VIEW_ROWS and p.tree.item(p.rows[-1],'values')[0]=='12199'
with tempfile.TemporaryDirectory() as folder:
    p.folder.set(folder); p.keep.set('20'); p.live.set(True); p.toggle(); r=p.rec
    p.pause.set(True); p.pause_changed()
    for i in range(100): p.add(row(i,'저장 시험'))
    p.live.set(False); p.toggle(); r.thread.join(5); pump(root)
    assert r.written==100 and not r.error and r.dropped==0
    with next(Path(folder).glob('*.csv')).open(encoding='utf-8-sig',newline='') as f: assert len(list(csv.reader(f)))==101
p.close(); root.destroy()
print('PASS: scroll freeze/resume, manual pause, 10,000 memory / 2,000 view rotation, live recording while paused')
with tempfile.TemporaryDirectory() as folder:
    r=Recorder(folder,'rectifier',keep=2)
    for i in range(9000):
        while r.q.full(): time.sleep(.001)
        r.submit(row(i,'한글'*900))
    r.finish(); r.thread.join(15)
    assert not r.thread.is_alive() and not r.error and not r.dropped and r.written==9000
    files=sorted(Path(folder).glob('*.csv')); assert len(files)==2 and r.index>2
    assert all(f.stat().st_size<=FILE_BYTES for f in files)
    for f in files:
        with f.open(encoding='utf-8-sig',newline='') as h:
            data=list(csv.reader(h)); assert data[0]==['Time','Direction','CAN ID','Data','Note'] and all(len(x)==5 for x in data)
    assert data[-1][0]=='8999'
    print('PASS: actual 5,000,000-byte limit, CSV integrity, session file retention, final queue flush; sizes:',[f.stat().st_size for f in files])
with tempfile.TemporaryDirectory() as folder:
    r=Recorder(Path(folder)/'missing','battery'); r.submit(row(1)); r.finish(); r.thread.join(3); assert r.error
print('PASS: recording error reporting')
