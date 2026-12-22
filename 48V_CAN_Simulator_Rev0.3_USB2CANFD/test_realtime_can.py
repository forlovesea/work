"""Mock serial integration test with actual Tk timers; no hardware required."""
import sys, types, time
serial=types.ModuleType('serial'); tools=types.ModuleType('serial.tools'); lp=types.ModuleType('serial.tools.list_ports'); lp.comports=lambda:[]; tools.list_ports=lp; serial.tools=tools
sys.modules.update({'serial':serial,'serial.tools':tools,'serial.tools.list_ports':lp})
class Fake:
    all={}
    def __init__(self,port,*a,**k): self.port=port; self.is_open=True; self.buf=bytearray(); self.all[port]=self
    def reset_input_buffer(self): self.buf.clear()
    def write(self,d):
        if d.startswith(b't'):
            for p in self.all.values():
                if p is not self and p.is_open: p.buf.extend(d)
            self.buf.extend(b'z\r')
        else: self.buf.extend(b'\r')
        return len(d)
    def read_all(self): d=bytes(self.buf); self.buf.clear(); return d
    def close(self): self.is_open=False
serial.Serial=Fake
import tkinter as tk
from rectifier_sim import Rectifier
from battery_sim import Battery
from realtime_can import TAB_NAME
r=tk.Tk(); b=tk.Toplevel(r); rect=Rectifier(r); bat=Battery(b)
apps=(rect,bat)
for app,previous in zip(apps,('통신 진단','접점 / 장애 주입')):
    names=[app.tabs.tab(t,'text') for t in app.tabs.tabs()]
    assert names[-2:]==[previous,TAB_NAME]
    assert not app.traffic_graph.active and app.traffic_graph.timer is None
    app.open_bus(); app.power_btn.invoke(); app.root.after(0,app.tick)
def cycle(seconds):
    until=time.monotonic()+seconds
    while time.monotonic()<until:
        r.update(); time.sleep(.002)
cycle(2.5); assert all(a.ready() for a in apps)
for app in apps: app.tabs.select(app.traffic_graph.tab)
cycle(3.2)
for app in apps:
    g=app.traffic_graph
    assert g.active and len(g.samples)>=3 and all(p[1]>0 and p[2]>0 for p in g.samples)
    print(type(app).__name__, list(g.samples))
    assert g.canvas.find_all() and app.ready()
rect.buttons[0].invoke(); cycle(.4); assert bat.allow[0] and rect.pending is None
bat.hbr_drop.set(True); cycle(2.0); assert not rect.ready()
bat.hbr_drop.set(False); cycle(2.5); assert all(a.ready() for a in apps)
rect.disconnect(); bat.disconnect(); cycle(2.2)
for app in apps:
    g=app.traffic_graph; assert g.samples[-1][1:]==(0,0)
    app.tabs.select(app.tabs.tabs()[0])
cycle(.1)
for app in apps:
    g=app.traffic_graph; assert not g.active and g.timer is None
    old=list(g.samples); cycle(1.1); assert list(g.samples)==old
    app.tabs.select(g.tab); cycle(.1); assert g.active and not g.samples
    # bounded retention even when many samples are added
    for i in range(1000): g.samples.append((i,1,2))
    assert len(g.samples)==61
    g.stop()
print('PASS: tab position, start/stop/restart, both directions, zero traffic, bounded history, HB and command ACK with graph active, timeout/recovery')
for app in apps: app.logpanel.close()
r.destroy()
