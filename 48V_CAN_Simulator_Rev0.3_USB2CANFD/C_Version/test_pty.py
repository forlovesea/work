"""Linux PTY SLCAN adapter pair; no physical CAN or Python runtime dependency for C apps."""
import os,pty,select,threading,subprocess,time,tempfile,json,tty
pairs=[pty.openpty() for _ in range(2)]
for m,s in pairs: tty.setraw(s)
stop=threading.Event(); frames=[]
def bridge():
    buffers=[b'',b'']; opened=[False,False]
    while not stop.is_set():
        for m in select.select([p[0] for p in pairs],[],[],.02)[0]:
            i=next(i for i,p in enumerate(pairs) if p[0]==m)
            try: buffers[i]+=os.read(m,4096)
            except OSError: continue
            while b'\r' in buffers[i]:
                raw,buffers[i]=buffers[i].split(b'\r',1)
                if raw==b'C': opened[i]=False
                elif raw==b'O': opened[i]=True
                elif raw.startswith(b't'):
                    frames.append((i,raw))
                    if opened[1-i]: os.write(pairs[1-i][0],raw+b'\r')
                os.write(m,b'\r')
thread=threading.Thread(target=bridge,daemon=True);thread.start()
with tempfile.TemporaryDirectory() as tmp:
    ps=[]; outputs=[]
    try:
        for i,name in enumerate(['rectifier','battery']):
            cfg=f'{tmp}/{name}.json';open(cfg,'w').write(json.dumps({'device':os.ttyname(pairs[i][1])}))
            out=open(f'{tmp}/{name}.txt','w+');outputs.append(out)
            p=subprocess.Popen(['./'+name+'_sim',cfg],stdin=subprocess.PIPE,stdout=out,stderr=subprocess.STDOUT,text=True);ps.append(p)
        def cmd(i,s): ps[i].stdin.write(s+'\n');ps[i].stdin.flush()
        for i in range(2):cmd(i,'connect')
        time.sleep(.6)
        for i in range(2):cmd(i,'on')
        time.sleep(2.8);cmd(0,'charge 1');time.sleep(.7);cmd(0,'status');time.sleep(.2)
        assert any(i==0 and x.startswith(b't1018') for i,x in frames)
        assert any(i==1 and x.startswith(b't1118') for i,x in frames)
        assert any(i==1 and x.startswith(b't2218') for i,x in frames)
        assert any(i==1 and x.startswith(b't1418') and x[11:13]==b'00' for i,x in frames)
        outputs[0].seek(0); text=outputs[0].read();assert 'Charge ALLOW' in text,text;assert 'rated_ah             10' in text,text
        cmd(1,'set drop_hbr 1');time.sleep(1.8);cmd(0,'status');time.sleep(.1);outputs[0].seek(0);assert 'DISCONNECTED' in outputs[0].read()
        cmd(1,'set drop_hbr 0');time.sleep(2.5);cmd(0,'status');time.sleep(.1);outputs[0].seek(0);assert 'NORMAL' in outputs[0].read()
        print('PASS: PTY SLCAN HB/HBR, INFO auto read, charge ACK/state, timeout and recovery')
    finally:
        for p in ps:
            if p.poll() is None:p.stdin.write('quit\n');p.stdin.flush();p.wait(timeout=3)
        for f in outputs:f.close()
stop.set();thread.join(timeout=1)
