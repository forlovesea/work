"""Exercise the actual Tk controls without a network plug or physical relay."""
import asyncio
from types import SimpleNamespace
import queue
import threading
import time
import tkinter as tk
from tkinter import ttk
from windows_client.field_panel import Panel, messagebox, simpledialog
from windows_client.field import Plug,bench_once
from windows_client.probe import Mock


def test_panel_cycle(monkeypatch):
    root=tk.Tk()
    root.withdraw()
    ui=Panel(ttk.Notebook(root),lambda _:True,':memory:')
    plug=Plug.__new__(Plug)
    plug.sample=('ON',7.2,'VALID',time.monotonic(),None,7.2)
    plug.error=''
    plug.commands=queue.Queue()
    plug.results=queue.Queue()
    plug.stop=threading.Event()
    plug.permit=threading.Event()
    ui.plug=plug
    st=SimpleNamespace(connected=True,incoming=queue.Queue(),offer=lambda *_:None,
                       status='test',stop=threading.Event())
    ui.station=st
    feed=SimpleNamespace(current=lambda:(0,b'frame'))
    monkeypatch.setattr(messagebox,'askyesno',lambda *a,**kw: True)
    monkeypatch.setattr(simpledialog,'askstring',lambda *a:'speaker')
    class Device(Mock):
        model='P110M'
        is_on=True
        async def query(self,packet,retry_count):
            assert retry_count==0
            self.is_on=packet['set_device_info']['device_on']
    dev=Device()
    dev.protocol=dev
    try:
        ui.test.set(True)
        ui.arm()
        ui.allow.set(True)
        ui.refresh(feed)
        assert ui.off.instate(['!disabled']) and ui.on.instate(['disabled'])
        assert st.blockers['on']
        for i in (0,1):
            ui.events.request(i,'DRY',time.monotonic()-4)
        ui.refresh(feed)
        for button,desired in [(ui.off,'OFF'),(ui.on,'ON')]:
            assert button.instate(['!disabled']) and st.bench
            button.invoke()
            key,target,expiry=plug.commands.get_nowait()
            assert target==desired and expiry>time.monotonic()
            result=asyncio.run(bench_once(dev,target,plug.permit.is_set,plug.record))
            plug.results.put((key,result))
            ui.refresh(feed)
            assert result=='SUCCEEDED' and plug.snapshot()['output']==desired
            assert ui.test.get() and st.bench and ui.on.instate(['!disabled'])
        ui.events.request(0,'WET',time.monotonic()-1)
        ui.refresh(feed)
        assert st.blockers['on'] and ui.on.instate(['disabled'])
        ui.events.request(0,'DRY',time.monotonic()-4)
        ui.refresh(feed)
        ui.list.selection_set(0)
        ui.action(False)
        ui.refresh(feed)
        assert ui.on.instate(['disabled']) and ui.list.curselection()==(0,)
        ui.action(True)
        ui.refresh(feed)
        assert ui.on.instate(['!disabled'])
        ui.armed_until=0
        ui.refresh(feed)
        assert not st.bench and not ui.test.get()
        assert ui.on.instate(['disabled']) and ui.off.instate(['disabled'])
    finally:
        ui.events.db.close()
        root.destroy()
