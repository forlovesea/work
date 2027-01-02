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
    from windows_client.ocean import apply_ocean
    apply_ocean(root)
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
    confirmations=[]
    def confirm(*args,**kwargs):
        assert kwargs['default']=='no'
        confirmations.append(args)
        return len(confirmations)>1
    monkeypatch.setattr(messagebox,'askyesno',confirm)
    monkeypatch.setattr(simpledialog,'askstring',lambda *a: (_ for _ in ()).throw(AssertionError('unexpected prompt')))
    class Device(Mock):
        model='P110M'
        is_on=True
        async def query(self,packet,retry_count):
            assert retry_count==0
            self.is_on=packet['set_device_info']['device_on']
    dev=Device()
    dev.protocol=dev
    try:
        assert ui.allow.get()
        ui.refresh(feed)
        assert ui.off.cget('state')=='normal' and ui.on.cget('state')=='disabled'
        assert ui.on.cget('text')=='전원 ON' and ui.off.cget('text')=='전원 OFF'
        assert ui.on.cget('bg')=='#E5E7EB'
        assert ui.off.cget('bg')=='#FFC7C7'
        assert '센서 상태 미확인' in ui.sensor_labels[0].cget('text')
        assert not st.blockers['on']
        ui.off.invoke()
        assert plug.commands.empty()
        ui.urgent()
        ui.off.invoke()
        assert len(confirmations)==1 and plug.commands.empty() and not ui.pending
        assert not ui.events.db.execute('select count(*) from bench').fetchone()[0]
        for i in (0,1):
            ui.events.request(i,'DRY',time.monotonic()-4)
        ui.refresh(feed)
        assert all('정상' in label.cget('text') for label in ui.sensor_labels)
        for button,desired in [(ui.off,'OFF'),(ui.on,'ON')]:
            assert button.cget('state')=='normal' and st.bench
            ui.urgent()
            button.invoke()
            key,target,expiry=plug.commands.get_nowait()
            assert target==desired and expiry>time.monotonic()
            result=asyncio.run(bench_once(dev,target,plug.permit.is_set,plug.record))
            plug.results.put((key,result))
            ui.refresh(feed)
            assert result=='SUCCEEDED' and plug.snapshot()['output']==desired
            assert button.cget('state')=='disabled'
            assert ui.power.cget('text')=='전원 '+desired
            assert st.bench and (ui.on if desired=='OFF' else ui.off).cget('state')=='normal'
        import uuid
        from datetime import datetime, timezone, timedelta
        st.sid=str(uuid.uuid4())
        def packet(desired):
            return dict(actor='operator',desired=desired,session_id=st.sid,
                        reason='Android operator direct '+desired,command_id=str(uuid.uuid4()),
                        expires_at=(datetime.now(timezone.utc)+timedelta(seconds=8)).isoformat())
        st.shared_generation='current'
        for desired in ('OFF','ON','OFF','ON'):
            cmd=packet(desired)
            if getattr(st,'guest_test',False):cmd.update(actor='guest',generation='current')
            if desired=='ON':st.guest_test=True
            ui.receive(st,dict(cmd,actor='guest',generation='old'))
            ui.receive(st,dict(cmd,actor='viewer2'))
            ui.receive(st,dict(cmd,session_id='stale'))
            ui.allow.set(False)
            ui.receive(st,cmd)
            ui.allow.set(True)
            assert plug.commands.empty()
            ui.receive(st,cmd)
            key,target,expiry=plug.commands.get_nowait()
            assert target==desired and key==cmd['command_id']
            result=asyncio.run(bench_once(dev,target,plug.permit.is_set,plug.record))
            plug.results.put((key,result))
            ui.refresh(feed)
            assert st.result==dict(command_id=key,state='SUCCEEDED')
            ui.receive(st,cmd)
            assert plug.commands.empty()
        bells=[]
        monkeypatch.setattr(ui.banner,'bell',lambda:bells.append(1))
        ui.events.request(0,'WET',time.monotonic()-1)
        ui.refresh(feed)
        assert '누수 발생' in ui.sensor_labels[0].cget('text')
        assert not st.blockers['on'] and ui.on.cget('state')=='disabled'
        assert ui.events.open() and len(bells)==1
        ui.refresh(feed)
        assert len(bells)==1
        ui.next_warning=0
        ui.refresh(feed)
        assert len(bells)==2
        st.connected=False
        ui.last_healthy=time.monotonic()-31
        ui.refresh(feed)
        assert len(bells)==3 and ui.next_fault>time.monotonic()
        st.connected=True
        ui.refresh(feed)
        assert ui.next_fault==0
        for target in ('OFF','ON'):
            ui.urgent()
            ui.command(target)
            key,desired,_=plug.commands.get_nowait()
            assert desired==target
            result=asyncio.run(bench_once(dev,target,plug.permit.is_set,plug.record))
            plug.results.put((key,result))
            ui.refresh(feed)
            assert ui.events.open() and result=='SUCCEEDED'
        from windows_client.journal import records,amend,desktop
        row=records(ui.events.db)[0]
        assert 'WET' in row['context'] and row['reason']=='긴급 조치'
        amend(ui.events.db,key,row['revision'],'설비 확인',desktop())
        assert records(ui.events.db)[1]['reason']=='긴급 조치'
        assert plug.commands.empty()
        ui.events.request(0,'DRY',time.monotonic()-4)
        ui.refresh(feed)
        ui.list.selection_set(0)
        ui.action(False)
        ui.refresh(feed)
        assert ui.on.cget('state')=='disabled' and ui.list.curselection()==(0,)
        ui.action(True)
        ui.refresh(feed)
        assert ui.on.cget('state')=='disabled'
        assert len(confirmations)==3
        ui.plug=None
        ui.refresh(feed)
        assert not st.bench
        assert ui.on.cget('state')=='disabled' and ui.off.cget('state')=='disabled'
    finally:
        ui.events.db.close()
        root.destroy()
