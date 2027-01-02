"""Temporary webcam viewer for a trusted, isolated private LAN."""
import base64
from .field_panel import Panel
from .pair_ui import PairUI,LocalTLS
import ipaddress
import secrets
import socket
import sys
import threading
import time
import tkinter as tk
from tkinter import ttk
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import os
from urllib.parse import quote

os.environ['OPENCV_FFMPEG_CAPTURE_OPTIONS']='rtsp_transport;tcp'
os.environ['OPENCV_LOG_LEVEL']='SILENT'
os.environ['OPENCV_FFMPEG_LOGLEVEL']='-8'
import cv2 as cv
import numpy as np

PORT = 18080
NETWORKS = [ipaddress.ip_network(s) for s in ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16')]


def private(host):
    try:
        return any(ipaddress.IPv4Address(host) in net for net in NETWORKS)
    except ValueError:
        return False


def addresses():
    result = []
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(('192.0.2.1', 9))
            result.append(sock.getsockname()[0])
    except OSError:
        pass
    try:
        result.extend(socket.gethostbyname_ex(socket.gethostname())[2])
    except OSError:
        pass
    return list(dict.fromkeys(x for x in result if private(x)))


PAGE = r"""<!doctype html><html lang="ko"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Chamber · 현장 감시</title>
<style>
body{margin:0;background:#091725;color:#e7f3ff;font:16px system-ui;text-align:center}
header{display:flex;justify-content:space-between;padding:18px;color:#67ebcd}
img{width:100%;max-height:78vh;object-fit:contain}input,button{font:inherit;border:0;padding:12px;border-radius:8px;margin:5px}
button{background:#67ebcd}small{display:block;padding:12px;color:#a9b9cb}
</style><header><b>CHAMBER / FIELD</b><span id="status">연결 대기</span></header>
<div id="data" style="white-space:pre-line;padding:10px;line-height:1.7"></div><canvas id="plot" width="650" height="100" style="width:95%" hidden></canvas><form id="login"><input type="password" inputmode="numeric" maxlength="10" placeholder="노트북의 10자리 코드" required>
<button>보기</button></form><img id="cam" hidden alt="웹캠"><small>내부망 조회 전용 · 센서 모의 / 전력 실측 · 가로로 돌려 보세요</small>
<script>
const graph=document.querySelector('#plot');
const panel=document.querySelector('#data');
async function telemetry(){
 const ctrl=new AbortController(),timer=setTimeout(()=>ctrl.abort(),2300);
 try{
  if(!key || document.hidden){graph.hidden=true;panel.textContent='';return}
  const r=await fetch('/status',{headers:{Authorization:'Bearer '+key},cache:'no-store',signal:ctrl.signal});
  if(!r.ok)throw Error();
  const d=await r.json(),p=d.power;
  const g=graph.getContext('2d'),a=d.samples,peak=Math.max(1,...a);
  graph.hidden=!a.length;g.clearRect(0,0,650,100);g.fillStyle='#fff';g.fillText(peak.toFixed(1)+' W',5,12);
  g.beginPath();g.strokeStyle='#67ebcd';g.lineWidth=2;
  a.forEach((v,i)=>{if(v!=null)g[a[i-1]==null?'moveTo':'lineTo'](50+595*i/Math.max(a.length-1,1),95-85*v/peak)});g.stroke();
  panel.style.color=d.sensors.includes('WET')||d.count?'#ff938b':'#e7f3ff';
  const label=v=>v==='DRY'?'정상':v==='WET'?'누수 발생':'센서 상태 미확인';
  panel.textContent=['모의 센서   S1 '+label(d.sensors[0])+'  ·  S2 '+label(d.sensors[1]),
   'P110M  '+p.output+'   '+(p.watts??'--')+' W   '+p.meter_quality,
   '미종료 알람 '+d.count+'건',...d.alarms.slice(0,3)].join('\n');
 }catch(e){graph.hidden=true;panel.textContent='상태 수신 끊김 · 확인 필요'}
 finally{clearTimeout(timer);setTimeout(telemetry,650)}
}
let key=location.hash.slice(1),url='',last=0;
history.replaceState(null,'',location.pathname);
const form=document.querySelector('form'),cam=document.querySelector('img'),label=document.querySelector('#status');
form.onsubmit=e=>{e.preventDefault();key=form.elements[0].value.trim();form.reset()};
function clearFrame(){cam.hidden=true;cam.removeAttribute('src');URL.revokeObjectURL(url);url='';last=0}
setInterval(()=>{if(last && Date.now()-last>2200){clearFrame();label.textContent='신호 끊김'}},400);
async function poll(){
 let wait=100;
 if(key && !document.hidden){
  form.hidden=true;
  const ctrl=new AbortController(),timer=setTimeout(()=>ctrl.abort(),2500);
  try{
   const r=await fetch('/frame',{headers:{Authorization:'Bearer '+key},cache:'no-store',signal:ctrl.signal});
   if(r.status===401){key='';form.hidden=false;label.textContent='코드 확인';clearFrame()}
   else if(!r.ok)throw Error();
   else{
    const prev=url;url=URL.createObjectURL(await r.blob());cam.src=url;await cam.decode();
    URL.revokeObjectURL(prev);cam.hidden=false;last=Date.now();label.textContent='LIVE · '+new Date().toLocaleTimeString();
   }
  }catch(e){clearFrame();label.textContent='신호 없음 · 재시도';wait=900}
  finally{clearTimeout(timer)}
 }
 setTimeout(poll,wait)
}
document.addEventListener('visibilitychange',()=>{if(document.hidden)clearFrame()});
poll();telemetry()
</script></html>""".encode()


def tapo_url(ip,user,password,stream):
    if not private(ip) or not user or not password or stream not in ('stream1','stream2'):
        raise ValueError()
    return f"rtsp://{quote(user,safe='')}:{quote(password,safe='')}@{ip}:554/{stream}"


class Feed:
    def __init__(self):
        self.key = f'{secrets.randbelow(10**10):010d}'
        from .visual import Link
        self.link=Link()
        self.main_url=None
        self.limit=0
        self.telemetry=None
        self.frame = None
        self.stop = threading.Event()
        self.worker=None
        self.note = '카메라 연결 중'

    def network(self, ip, url):
        while not self.stop.is_set():
            cap=None
            try:
                self.note='C320WS · 연결 중'
                with socket.create_connection((ip,554),timeout=3):
                    pass
                if self.stop.is_set():break
                cap=cv.VideoCapture(url,cv.CAP_FFMPEG,[
                    cv.CAP_PROP_OPEN_TIMEOUT_MSEC,5000,cv.CAP_PROP_READ_TIMEOUT_MSEC,3500])
                if not cap.isOpened():
                    self.note='RTSP 연결 실패 · 카메라 계정과 스트림 확인 · 재시도 중'
                else:
                    last=0
                    while not self.stop.is_set():
                        ok,image=cap.read()
                        if not ok:
                            break
                        now=time.monotonic()
                        if now-last<.095:
                            continue
                        last=now
                        h,w=image.shape[:2]
                        ok,jpg=encode_frame(image if w<=1280 else cv.resize(image,(1280,round(h*1280/w))))
                        if ok:
                            self.frame=(now,jpg.tobytes(),image)
                            self.note=f'C320WS 연결됨 · 입력 {w}×{h} · 최대 10 fps'
                    self.note='영상 신호 없음 · 재연결 중'
            except OSError:
                self.note='카메라 IP 또는 554 포트 확인 · 재시도 중'
            except cv.error:
                self.note='RTSP 디코딩 실패 · 재시도 중'
            finally:
                self.frame=None
                if cap is not None:
                    cap.release()
            self.stop.wait(4)

    def capture(self, index):
        for backend in (cv.CAP_DSHOW, cv.CAP_MSMF):
            cap = None
            try:
                cap = cv.VideoCapture(index, backend)
                if not cap.isOpened():
                    continue
                cap.set(cv.CAP_PROP_FRAME_WIDTH, 960)
                cap.set(cv.CAP_PROP_FRAME_HEIGHT, 540)
                while not self.stop.is_set():
                    start = time.monotonic()
                    ok, image = cap.read()
                    if not ok:
                        break
                    h,w = image.shape[:2]
                    ok, jpg = encode_frame(image if w<=1280 else cv.resize(image,(1280,round(h*1280/w))))
                    if ok:
                        self.frame=(time.monotonic(),jpg.tobytes(),image)
                        self.note='송출 중 · 최대 10 fps'
                    self.stop.wait(max(0,.1-(time.monotonic()-start)))
            except cv.error:
                pass
            finally:
                if cap is not None:
                    cap.release()
            if self.stop.is_set():
                return
        self.note='카메라 오류 · 중지 후 다른 번호로 시작하세요'

    def current(self):
        frame=self.frame
        return frame if frame and time.monotonic()-frame[0]<1.5 and not self.stop.is_set() else None


def handler(feed):
    class Handler(BaseHTTPRequestHandler):
        timeout=4

        def log_message(self,*args):
            pass

        def reply(self,status,data=b'',mime='text/plain'):
            self.send_response(status)
            self.send_header('Content-Type',mime)
            self.send_header('Content-Length',str(len(data)))
            self.send_header('Cache-Control','no-store')
            self.send_header('Referrer-Policy','no-referrer')
            self.send_header('X-Frame-Options','DENY')
            self.send_header('Content-Security-Policy',"default-src 'none'; connect-src 'self'; img-src blob:; style-src 'unsafe-inline'; script-src 'unsafe-inline'; frame-ancestors 'none'")
            self.end_headers()
            try:
                self.wfile.write(data)
            except OSError:
                pass

        def do_GET(self):
            if self.headers.get('Host')!='%s:%s'%self.server.server_address:
                return self.reply(403)
            if self.path=='/':
                return self.reply(200,PAGE,'text/html; charset=utf-8')
            if self.path not in ('/frame','/status'):
                return self.reply(404)
            auth=self.headers.get('Authorization','').encode('latin1')
            if not secrets.compare_digest(auth,('Bearer '+feed.key).encode()):
                return self.reply(401)
            if self.path=='/status':
                sample=feed.telemetry
                if feed.stop.is_set() or not sample or time.monotonic()-sample[0]>2:
                    return self.reply(503)
                return self.reply(200,sample[1],'application/json')
            frame=feed.current()
            if frame is None:
                return self.reply(503)
            self.reply(200,frame[1],'image/jpeg')
    return Handler


class LAN(ThreadingHTTPServer):
    def verify_request(self,request,client_address):
        return private(client_address[0])


def encode_frame(image):
    for quality in (84,72,55,38,24,14):
        ok,jpg=cv.imencode('.jpg',image,[cv.IMWRITE_JPEG_QUALITY,quality])
        if ok and jpg.size<=262144:return ok,jpg
    return cv.imencode('.jpg',cv.resize(image,(480,270)),[cv.IMWRITE_JPEG_QUALITY,60])


def qr(url):
    matrix=cv.QRCodeEncoder_create().encode(url)
    return cv.resize(np.pad(matrix,4,constant_values=255),None,fx=6,fy=6,interpolation=cv.INTER_NEAREST)


def photo(image):
    return tk.PhotoImage(data=base64.b64encode(cv.imencode('.png',image)[1].tobytes()))


def main(test=False):
    root=tk.Tk()
    from pathlib import Path
    icon=str(Path(__file__).with_name('drop.ico'))
    root.iconbitmap(default=icon)
    root.iconbitmap(icon)
    root.title('Chamber Leak Monitor · 현장 v0.0.26')
    root.option_add('*Font','{Malgun Gothic} 11')
    from .ocean import apply_ocean
    apply_ocean(root)
    book=ttk.Notebook(root)
    book.pack(fill='both',expand=True)
    panel=ttk.Frame(book,padding=18)
    book.add(panel,text=' C320WS · S25 연결 ')
    field=Panel(book,private,":memory:" if test else None)
    ttk.Label(panel,text='Tapo C320WS   /   연결 방식',style='Heading.TLabel').pack(anchor='w')
    mode=ttk.Combobox(panel,values=['현장 TLS · QR 등록','Ubuntu Relay · 서버 등록 코드'],state='readonly',width=38)
    mode.current(0)
    mode.pack(anchor='w',pady=5)
    row=ttk.Frame(panel)
    row.pack(fill='x')
    ttk.Label(row,text='노트북 IPv4').pack(side='left')
    ips=addresses()
    host=ttk.Combobox(row,values=ips,width=17)
    host.set(ips[0] if ips else '')
    host.pack(side='left',padx=6)
    ttk.Label(row,text='카메라').pack(side='left')
    index=ttk.Combobox(row,values=['stream2','stream1']+[f'USB {i}' for i in range(6)],width=10,state='readonly')
    index.current(1)
    index.pack(side='left',padx=6)
    fields=ttk.Frame(panel)
    fields.pack(fill='x',pady=8)
    entries=[]
    for name in ('카메라 IPv4','카메라 계정','카메라 암호'):
        ttk.Label(fields,text=name).pack(side='left')
        box=ttk.Entry(fields,width=16,show='*' if len(entries)==2 else '')
        box.pack(side='left',padx=5)
        entries.append(box)
    camera,user,password=entries
    status=ttk.Label(panel,style='Sea.TLabel',text='앱 사용자 관리 → 시작 → ID 선택 → QR 발급 → 앱에서 스캔 후 암호 입력')
    status.pack(pady=10)
    from .visual import still,store,fit,WIDTHS
    import queue
    folder=Path.home()/'Pictures'/'ChamberLeakMonitor'
    results=queue.Queue()
    full=None
    tools=ttk.Frame(panel)
    tools.pack(fill='x')
    limits=(0,*WIDTHS)
    quality=ttk.Combobox(tools,state='readonly',width=12,values=['자동','640 px','1280 px','1920 px','2560 px'])
    quality.current(0)
    quality.pack(side='left')
    signal=ttk.Label(tools,text='영상 측정 대기')
    signal.pack(side='left',padx=5)
    def close_full(event=None):
        nonlocal full
        if full:full.destroy()
        full=None
    def fullscreen():
        nonlocal full
        if full or not feed:return
        full=tk.Toplevel(root,bg='black')
        full.attributes('-fullscreen',True)
        full.bind('<Escape>',close_full)
        full.protocol('WM_DELETE_WINDOW',close_full)
        full.canvas=tk.Label(full,bg='black',fg='white')
        full.canvas.pack(fill='both',expand=True)
        ttk.Button(full,text='전체 화면 닫기 · Esc',command=close_full).place(relx=.98,rely=.03,anchor='ne')
    def capture():
        source=feed
        if not source:
            info.configure(text='카메라를 먼저 시작하세요')
            return
        snap.configure(state='disabled')
        info.configure(text='고화질 캡처 중…')
        def save():
            try:results.put('저장 완료 · '+store(still(source),folder).name)
            except Exception:results.put('캡처 실패 · stream1 연결 및 저장 공간 확인')
        threading.Thread(target=save,daemon=True).start()
    def gallery():
        folder.mkdir(parents=True,exist_ok=True)
        os.startfile(str(folder))
    ttk.Button(tools,text='전체 화면',command=fullscreen).pack(side='right')
    snap=ttk.Button(tools,text='고화질 캡처',command=capture)
    snap.pack(side='right')
    ttk.Button(tools,text='사진 폴더',command=gallery).pack(side='right')
    view=ttk.Frame(panel)
    view.pack()
    preview=ttk.Label(view)
    preview.pack(side='left',padx=6)
    code=ttk.Label(view)
    code.pack(side='left')
    info=ttk.Label(panel,text='')
    info.pack(pady=8)
    from .preferences import Settings
    from tkinter import messagebox
    import tempfile
    temp=tempfile.TemporaryDirectory() if test else None
    try:
        settings=Settings(Path(temp.name)/'test.dat' if test else None)
    except (OSError,ValueError):
        messagebox.showerror('설정 열기 실패','Windows 사용자 계정과 보호된 settings.dat 파일을 확인하세요. 기존 파일은 유지됩니다.')
        root.destroy()
        return
    pair=PairUI(panel,field,code,info,photo,settings)
    pair.manage(book)
    from .invitations import Invitations
    invites=Invitations(book,field,settings,qr,photo)
    boxes=dict(mode=mode,host=host,source=index,camera=camera,user=user,password=password,
               plug=field.ip,account=field.user,secret=field.password,wss=field.host,token=field.token)
    def restore():
        if feed or field.plug or field.station:
            return messagebox.showinfo('설정','연결을 중지한 후 불러오세요.')
        for k,value in settings.data['devices'].items():
            if k not in boxes:continue
            b=boxes[k]
            if isinstance(b,ttk.Combobox):b.set(value)
            else:
                b.delete(0,'end')
                b.insert(0,value)
        switch()
    def save():
        try:
            settings.save(devices={k:b.get() for k,b in boxes.items()})
        except OSError:
            return messagebox.showerror('설정','저장 실패 · Windows 계정 및 폴더 권한을 확인하세요.')
        messagebox.showinfo('설정','카메라, P110M 및 Ubuntu Relay 설정을 현재 Windows 계정으로 암호화해 저장했습니다.')
    ttk.Button(pair.bar,text='장치 설정 저장',command=save).pack(side='right')
    ttk.Button(pair.bar,text='불러오기',command=restore).pack(side='right')
    feed=None
    pair.roles.pack_configure(before=view)
    pair.bar.pack_configure(before=view)
    relay_action=ttk.Button(pair.bar,text='등록 코드 · QR / 이메일',command=lambda:book.select(invites.page))
    def switch(event=None):
        relay=mode.current()==1
        host.configure(state='disabled' if relay else 'normal')
        if relay:
            pair.roles.pack_forget()
            pair.lan_actions.pack_forget()
            relay_action.pack(side='left')
        else:
            relay_action.pack_forget()
            pair.lan_actions.pack(side='left')
            pair.roles.pack(before=pair.bar,fill='x')
        status.configure(text='Ubuntu 주소와 토큰은 P110M 탭에서 설정 → 시작 → 등록 코드 탭' if relay else '현장 TLS · 시작 후 ID 선택 → QR 발급')
    mode.bind('<<ComboboxSelected>>',switch)
    restore()
    switch()
    def stop():
        nonlocal feed
        close_full()
        if feed:
            feed.stop.set()
            if pair.local:pair.stop()
            elif field.station:field.link()
            field.ws.configure(state='normal')
            pair.unlock.configure(state='normal')
            feed=None
        for item in (preview,code):
            item.configure(image='')
            item.image=None
        info.configure(text='')
        status.configure(text='송출 중지됨')
        start_button.configure(state='normal')
        switch()
        index.configure(state='readonly')
        mode.configure(state='readonly')
        for item in entries:
            item.configure(state='normal')

    def start():
        nonlocal feed
        ip=host.get().strip()
        if mode.current()!=1 and not private(ip):
            status.configure(text='노트북의 사설 IPv4 주소를 입력하세요.')
            return
        source=index.get()
        if source.startswith('USB'):
            args=(int(source[-1]),)
        else:
            cam=camera.get().strip()
            try:
                if mode.current()!=1 and cam==ip:
                    raise ValueError()
                args=(cam,tapo_url(cam,user.get().strip(),password.get(),source))
            except ValueError:
                status.configure(text='노트북과 다른 카메라 사설 IPv4 및 카메라 계정·암호를 확인하세요.')
                return
        new=Feed()
        if source=='stream2':new.main_url=args[1].rsplit('/',1)[0]+'/stream1'
        new.limit=limits[quality.current()]
        try:
            if field.station:
                status.configure(text='기존 WSS 연결을 먼저 종료하세요.')
                return
            if mode.current()==1:
                if not field.link():
                    status.configure(text='P110M 탭에서 Ubuntu 주소:포트 및 station 토큰을 입력하세요.')
                    return
                field.ws.configure(state='disabled')
                pair.open_mode.set(False)
                pair.unlock.configure(state='disabled')
                info.configure(text='Ubuntu Relay · 등록 코드 탭에서 QR 발급 또는 이메일 전송')
            else:pair.start(ip)
        except (OSError,RuntimeError,ValueError):
            status.configure(text='노트북 IPv4 주소 또는 포트 사용 여부를 확인하세요.')
            return
        feed=new
        target=feed.capture if source.startswith('USB') else feed.network
        feed.worker=threading.Thread(target=target,args=args,daemon=True)
        feed.worker.start()
        for item in (start_button,host,index,mode,*entries):
            item.configure(state='disabled')

    def refresh():
        if field.closing:return
        # Keep polling alive if a single preview frame or widget update fails.
        root.after(150,refresh)
        if not results.empty():
            info.configure(text=results.get_nowait())
            snap.configure(state='normal')
        if not feed:signal.configure(text='연결 대기')
        if feed:
            feed.limit=limits[quality.current()]
            width=feed.limit or WIDTHS[feed.link.level]
            signal.configure(text=feed.link.label()+f' · 최대 {width}px')
            frame=feed.current()
            if frame:
                image=frame[2]
                if full:
                    h,w=image.shape[:2]
                    size=min(feed.limit or w,full.winfo_screenwidth(),int(full.winfo_screenheight()*w/h))
                    rgb=cv.cvtColor(fit(image,size),cv.COLOR_BGR2RGB)
                    y,x=rgb.shape[:2]
                    full.canvas.image=tk.PhotoImage(data=f'P6 {x} {y} 255\n'.encode()+rgb.tobytes(),format='PPM')
                    full.canvas.configure(image=full.canvas.image)
                preview.image=photo(cv.resize(image,(384,round(384*image.shape[0]/image.shape[1]))))
                preview.configure(image=preview.image)
            else:
                if full:full.canvas.configure(image='',text='신호 없음')
                preview.configure(image='')
            note=feed.note if frame or not feed.frame else '신호 없음 · 중지 후 다시 시작하세요'
            diagnostic=f'{pair.local.ip}:11443 · {pair.local.mobile_status}' if pair.local else ('Ubuntu Relay · '+field.station.status if field.station else 'TLS 중지')
            status.configure(text=note+'\n'+diagnostic)
        field.refresh(feed)

    start_button=ttk.Button(row,text='시작',style='Sea.TButton',command=start)
    start_button.pack(side='left',padx=5)
    ttk.Button(row,text='중지',command=stop).pack(side='left')
    from .shutdown import ExitSequence
    from tkinter import font
    book.insert(3,invites.page)
    def exit_app():
        if field.closing:return
        sequence=ExitSequence(field,feed,pair.local,invites)
        exit_button.configure(state='disabled',text='종료 중…')
        # Hide auxiliary dialogs and keep the Tk event loop alive for queued results.
        for child in root.winfo_children():
            if isinstance(child,tk.Toplevel):child.withdraw()
        cover=ttk.Frame(root,padding=24)
        cover.place(x=0,y=0,relwidth=1,relheight=1)
        cover.grab_set()
        cover.focus_set()
        card=ttk.Frame(cover)
        card.place(relx=.5,rely=.5,anchor='center')
        ttk.Label(card,text='감시 프로그램 종료 중',style='Heading.TLabel').pack(pady=10)
        note=ttk.Label(card,text='새 제어 요청을 차단했습니다.')
        note.pack(pady=8)
        bar=ttk.Progressbar(card,mode='indeterminate',length=300)
        bar.pack(pady=12)
        bar.start(16)
        def advance():
            try:
                progress=sequence.step()
            except Exception:
                import logging
                logging.exception('Exit cleanup')
                sequence.issues.append('cleanup error')
                try:
                    sequence.abort()
                finally:
                    root.destroy()
                return
            if sequence.done:
                bar.stop()
                root.destroy()
            else:
                note.configure(text=progress)
                root.after(100,advance)
        root.after(50,advance)

    style=ttk.Style(root)
    style.configure('Exit.TButton',background='#FBD0CD',foreground='#782D35',
                    bordercolor='#E8B9B6',padding=(10,4))
    style.map('Exit.TButton',background=[('pressed','#ECAAA8'),('active','#FFE1DE')])
    exit_button=ttk.Button(root,text='프로그램 종료',style='Exit.TButton',command=exit_app)
    exit_button.place(in_=book,relx=1,x=-6,y=5,anchor='ne')
    root.protocol('WM_DELETE_WINDOW',exit_app)
    root.update_idletasks()
    tab_font=font.Font(root,font=style.lookup('TNotebook.Tab','font') or 'TkDefaultFont')
    tabs_width=sum(tab_font.measure(book.tab(tab,'text'))+26 for tab in book.tabs())
    root.minsize(tabs_width+exit_button.winfo_reqwidth()+20,book.winfo_reqheight()+12)
    root.geometry(f'{max(root.winfo_reqwidth(),root.minsize()[0])}x{root.minsize()[1]}')
    refresh()
    if test:
        root.withdraw()
        root.update_idletasks()
        assert len(book.tabs())==5
        mode.current(1)
        switch()
        assert pair.roles not in panel.pack_slaves() and pair.lan_actions not in pair.bar.pack_slaves()
        mode.current(0)
        switch()
        assert pair.role.get()=='viewer2'
        assert panel.pack_slaves().index(pair.roles)<panel.pack_slaves().index(view)
        pair.select.current(0)
        pair.choose()
        assert pair.role.get()=='operator'
        pair.stop()
        assert pair.role.get()=='operator'
        settings.save(devices={'camera':'192.168.1.2'})
        assert Settings(settings.path).data==settings.data
        assert book.tab(4,'text').strip()=='앱 사용자 관리'
        exit_button.invoke()
        exit_app()
        root.mainloop()
        assert field.closing
        temp.cleanup()
        return
    root.mainloop()


def smoke():
    import urllib.request
    import gc
    main(test=True)
    gc.collect()  # Dispose Tk callbacks on their owner thread before starting TLS.
    local=LocalTLS('127.0.0.1',0)
    try:
        endpoint=f'https://127.0.0.1:{local.port}/mobile/v1/enroll'
        from .preferences import account
        registration=local.pairing('viewer2',account('smoke','test-only'))
        req=urllib.request.Request(endpoint,data=b'',headers={'X-Chamber-Login':base64.b64encode(b'smoke:test-only').decode(),'Authorization':'Bearer '+registration.split('|')[2]})
        with urllib.request.build_opener(urllib.request.ProxyHandler({}),urllib.request.HTTPSHandler(context=local.context)).open(req,timeout=5) as reply:
            assert reply.status==200
    finally:
        local.close()
    assert cv.videoio_registry.hasBackend(cv.CAP_FFMPEG)
    assert tapo_url('192.168.0.2','a@b','p:/#','stream2')=='rtsp://a%40b:p%3A%2F%23@192.168.0.2:554/stream2'
    feed=Feed()
    url='http://192.168.1.10:18080/#'+feed.key
    assert cv.QRCodeDetector().detectAndDecode(qr(url))[0]==url
    root=tk.Tk()
    root.withdraw()
    photo(qr(url))
    panel=Panel(ttk.Notebook(root),private,':memory:')
    panel.refresh(feed)
    assert panel.shutdown()
    root.destroy()
    del panel,root
    gc.collect()
    with ThreadingHTTPServer(('127.0.0.1',0),handler(feed)) as server:
        threading.Thread(target=server.serve_forever,daemon=True).start()
        address='http://%s:%s/'%server.server_address
        client=urllib.request.build_opener(urllib.request.ProxyHandler({}))
        assert client.open(address).read()==PAGE
        def get(key,path='frame'):
            try:
                return client.open(urllib.request.Request(address+path,headers={'Authorization':'Bearer '+key}))
            except urllib.error.HTTPError as exc:
                return exc
        assert get('bad').code==401
        assert get('bad','status').code==401
        feed.telemetry=(time.monotonic(),b'{}')
        assert get(feed.key,'status').read()==b'{}'
        assert get(feed.key).code==503
        feed.frame=(time.monotonic(),cv.imencode('.jpg',qr(url))[1].tobytes(),None)
        assert get(feed.key).read()==feed.frame[1]
        feed.stop.set()
        assert get(feed.key).code==503
        server.shutdown()


if __name__=='__main__':
    smoke() if '--smoke' in sys.argv else main()
