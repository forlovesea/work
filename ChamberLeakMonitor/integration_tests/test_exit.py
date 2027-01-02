import asyncio
import queue
import threading
from types import SimpleNamespace

from windows_client.field import Incidents
from windows_client.field_panel import Panel
from windows_client.shutdown import ExitSequence
from windows_client.station import Station


class Worker:
    def __init__(self):
        self.worker=self
        self.stopped=False
        self.permit=threading.Event()
        self.permit.set()
        self.stop=threading.Event()
        self.results=queue.Queue()
        self.connected=True
        self.pending={}
        self.result=None
        self.bench=True
        self.sent=[]

    def is_alive(self):return not self.stopped
    def request_stop(self):
        self.stopped=True
        self.stop.set()
    def snapshot(self):return {}
    def offer(self,*args):self.sent.append(self.result)


def panel(tmp_path):
    field=Panel.__new__(Panel)
    field.events=Incidents(tmp_path/'shutdown.sqlite')
    field.plug=Worker()
    field.station=Worker()
    field.remote=field.station
    field.keep_awake=field.busy=False
    field.result=SimpleNamespace(configure=lambda **kwargs:None)
    field.pending='order'
    field.events.reserve('order','OFF')
    return field


def read_result(tmp_path):
    import sqlite3
    from contextlib import closing
    with closing(sqlite3.connect(tmp_path/'shutdown.sqlite')) as db:
        return db.execute('select result from bench').fetchone()[0],db.execute('select detail from audit order by rowid desc').fetchone()[0]


def test_exit_waits_and_flushes(tmp_path):
    field=panel(tmp_path)
    feed=Worker()
    feed.stopped=True
    seq=ExitSequence(field,feed,None,SimpleNamespace(busy=False))
    assert seq.step() and field.closing and not field.station.bench and feed.stop.is_set()
    assert not field.plug.stopped
    field.plug.results.put(('order','SUCCEEDED'))
    assert seq.step() and field.station.sent==[dict(command_id='order',state='SUCCEEDED')]
    field.station.result=None
    assert not seq.step() and seq.done and field.station.stopped
    assert not seq.step()
    assert read_result(tmp_path)==('SUCCEEDED','EXIT OK')


def test_exit_stalled_command_camera_and_mail(tmp_path):
    field=panel(tmp_path)
    clock=[0]
    seq=ExitSequence(field,Worker(),None,SimpleNamespace(busy=True),lambda:clock[0])
    assert seq.step()
    clock[0]=12
    assert seq.step() and not field.plug.permit.is_set()
    clock[0]=16
    assert seq.step() and field.station.stopped
    clock[0]=26
    assert not seq.step() and seq.done
    result,detail=read_result(tmp_path)
    assert result=='UNKNOWN' and '카메라' in detail and '등록·메일' in detail


def test_shutdown_does_not_join_tls_on_ui(tmp_path):
    field=panel(tmp_path)
    field.station.connected=False
    field.plug.results.put(('order','FAILED'))
    gate=threading.Event()
    def close():
        assert threading.current_thread()!=threading.main_thread()
        gate.wait(3)
    seq=ExitSequence(field,None,SimpleNamespace(close=close),SimpleNamespace(busy=False))
    assert seq.step() and not seq.done
    gate.set()
    seq.workers['TLS'].join(2)
    assert not seq.step() and seq.done


def test_async_stop_interrupts_io():
    st=Station('127.0.0.1:11443','dummy')
    started=threading.Event()
    closed=threading.Event()
    async def hanging():
        started.set()
        try:await asyncio.sleep(600)
        finally:closed.set()
    st.loop=hanging
    st.worker.start()
    assert started.wait(2)
    st.request_stop()
    st.worker.join(2)
    assert closed.is_set() and not st.worker.is_alive()


def test_window_close_and_layout(monkeypatch,tmp_path):
    import gc
    import tkinter as tk
    from tkinter import ttk
    from windows_client.webcam_lan import main
    monkeypatch.setenv('LOCALAPPDATA',str(tmp_path))
    real=tk.Tk.mainloop
    checks=[]
    def loop(root):
        root.update_idletasks()
        book=next(w for w in root.winfo_children() if isinstance(w,ttk.Notebook))
        button=next(w for w in root.winfo_children() if isinstance(w,ttk.Button) and w['text']=='프로그램 종료')
        last=max(x for x in range(book.winfo_width()) if book.identify(x,button.winfo_y()+10))
        assert button.winfo_x()>last
        checks.append(button.winfo_x())
        root.after(80,lambda:root.tk.call(root.protocol('WM_DELETE_WINDOW')))
        root.after(4000,root.quit)
        real(root)
        assert tk._default_root is None
    monkeypatch.setattr(tk.Tk,'mainloop',loop)
    for _ in range(3):
        main()
        gc.collect()
    assert len(checks)==3
