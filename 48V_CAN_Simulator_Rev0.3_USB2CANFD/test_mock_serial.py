import sys, types, time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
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
from slcan_transport import slcan_frame
assert slcan_frame(0x101,bytes(8))==b't10180000000000000000\r'
r=tk.Tk(); b=tk.Toplevel(r); rect=Rectifier(r); bat=Battery(b)
rect.open_bus(); bat.open_bus(); assert rect.bus.opened and bat.bus.opened
rect.power_btn.invoke(); assert rect.local_power.get()
bat.power_btn.invoke(); assert bat.power.get() and bat.power_btn.cget("text")=="전원 OFF 하기"
def cycle(seconds):
    until=time.monotonic()+seconds
    while time.monotonic()<until:
        rect.receive(); rect.run_cycle(); bat.receive(); bat.run_cycle(); r.update_idletasks(); time.sleep(.005)
cycle(2.5); assert rect.ready() and bat.ready(), (rect.hb_good,bat.hb_count,rect.diag.get())
rect.buttons[0].invoke(); cycle(.35); assert bat.allow[0] and rect.pending is None
notice=r._action_notice; assert notice.winfo_exists()
assert '충전 허가' in notice.winfo_children()[0].cget('text')
notice.winfo_children()[-1].invoke(); assert not notice.winfo_exists()
rect.query_button.invoke(); notice=r._action_notice; assert notice.winfo_exists()
end=time.monotonic()+1.2
while time.monotonic()<end:
    rect.receive(); rect.run_cycle(); bat.receive(); bat.run_cycle(); r.update(); time.sleep(.005)
assert not notice.winfo_exists() and rect.ready()
for app in (rect,bat):
    app.root.update_idletasks()
    card=app.cards.cells['운전 모드'][0]; line=card.master
    assert card.grid_info()['column']==0 and card.grid_info()['columnspan']==1
    assert line.grid_columnconfigure(1)['weight']==1
    assert card.winfo_width() < line.winfo_width()*.6
print('PASS: actual control button click, manual dismissal, 1s auto dismissal, CAN remains ready, half-width mode cards')
bat.hbr_drop.set(True); cycle(1.8); assert not rect.ready() and not bat.ready() and not bat.allow[0]
bat.hbr_drop.set(False); cycle(2.5); assert rect.ready()
bat.power_btn.invoke(); assert not bat.power.get() and bat.power_btn.cget("text")=="전원 ON 하기"; cycle(.25); assert rect.power is False and not rect.ready()
bat.power_btn.invoke(); assert bat.power.get() and bat.power_btn.cget("text")=="전원 OFF 하기"; cycle(2.5); assert rect.ready()
rect.disconnect(); assert not rect.ready(); rect.open_bus(); cycle(2.5); assert rect.ready()
# Rectifier application power switch must stop application TX, cancel control and recover.
rect.power_btn.invoke(); assert not rect.local_power.get() and not rect.ready()
tx=rect.count['TX']; cycle(1.7); assert rect.count['TX']==tx and not bat.ready() and not bat.allow[0]
assert rect.ind.cget('text')=='● 전원 OFF'; assert str(rect.query_button.cget('state'))=='disabled'
rect.power_btn.invoke(); cycle(2.5); assert rect.ready() and bat.ready()
assert rect.ind.cget('fg')=='#85F0AC'; assert rect.cards.last['접점 1'][0]=='Close'
from ui_common import HELP, show_help
for app in (rect,bat):
    for tab in app.tabs.tabs():
        name=app.tabs.tab(tab,'text'); assert name in HELP
        win=show_help(app.root,name); r.update_idletasks(); win.destroy()
print('PASS: rectifier power OFF/ON, TX stop, peer timeout, status color/cards, all help dialogs')
# fragmented serial frames and BEL
p=rect.bus.port;p.buf.extend(b't1818C012'); assert rect.bus.poll()==[];p.buf.extend(b'0CFEA0BE2003\r\x07'); result=rect.bus.poll();assert result[0][0]==0x181 and len(result[0][1])==8 and result[1][2]
print('PASS: mock serial GUI startup, HB/HBR, CMD ACK, HBR drop, recovery, OFF/ON, reconnect, fragmented frame/BEL')
rect.bus.close();bat.bus.close();r.destroy()
