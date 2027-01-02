import pytest
from windows_client.invitations import send,address
from windows_client.preferences import Settings
from windows_client.webcam_lan import qr
import cv2


def test_mail_and_qr(monkeypatch,tmp_path):
    settings=Settings(tmp_path/'prefs')
    settings.update('operator','kim','sample-secret',email='kim@example.org')
    before=settings.data['accounts']['operator']['check']
    settings.update('operator','kim','',email='new@example.org')
    row=Settings(settings.path).data['accounts']['operator']
    assert row['check']==before and row['email']=='new@example.org'
    with pytest.raises(ValueError):address('kim@example.org\nBcc:x@example.org')
    line='CLMR1|example.org:11443|'+'A'*32+'|operator'
    assert cv2.QRCodeDetector().detectAndDecode(qr(line))[0]==line
    calls=[]
    class Mail:
        def __init__(self,host,port,**kwargs):calls.append(port)
        def __enter__(self):return self
        def __exit__(self,*args):pass
        def starttls(self,context):calls.append('tls')
        def login(self,*args):calls.append('login')
        def send_message(self,msg):
            assert msg['To']==row['email'] and line in msg.get_content()
            calls.append('sent')
    monkeypatch.setattr('smtplib.SMTP',Mail)
    monkeypatch.setattr('smtplib.SMTP_SSL',Mail)
    for port in (587,465):
        send(dict(host='example.org',port=port,sender='a@example.org',user='a',password='sample'),row['email'],line)
    assert calls==[587,'tls','login','sent',465,'login','sent']


@pytest.fixture
def tk_cleanup():
    yield
    # Collect Tk objects on the UI thread before later ASGI worker tests.
    import gc
    gc.collect()


def test_delivery_audit(tk_cleanup,monkeypatch):
    import tkinter as tk
    from tkinter import ttk
    from types import SimpleNamespace
    from windows_client.field import Incidents
    from windows_client.invitations import Invitations
    from windows_client.webcam_lan import photo
    import queue,time
    root=tk.Tk()
    root.withdraw()
    events=Incidents(':memory:')
    code='Q'*32
    st=SimpleNamespace(host='relay.example.org:11443',connected=True,personal=True,invite_ready=True,invites=queue.Queue(1))
    field=SimpleNamespace(station=st,events=events)
    config=SimpleNamespace(data=dict(accounts={'operator':dict(name='kim',email='kim@example.org')},smtp={'user':'fake'}))
    config.save=lambda **kw:config.data.update(kw)
    personal=[]
    box=Invitations(ttk.Notebook(root),field,config,qr,photo)
    monkeypatch.setattr('tkinter.messagebox.askyesno',lambda *a,**kw:True)
    monkeypatch.setattr('windows_client.invitations.valid_unlock',lambda v:True)
    monkeypatch.setattr('tkinter.simpledialog.askstring',lambda *a,**kw:'guest@example.org')
    sent=[]
    def deliver(config,to,line):
        sent.append(to)
        if to.startswith('guest'):raise OSError(code)
    monkeypatch.setattr('windows_client.invitations.send',deliver)
    try:
        for index,mail in [(0,False),(0,True),(5,True)]:
            box.select.current(index)
            box.start(mail)
            role,expiry,reply=st.invites.get_nowait()
            if index:assert role=='guest'
            else:
                assert role['slot']=='operator'
                personal.append(role['code'])
            reply.put(code if index else role['code'])
            until=time.monotonic()+4
            while box.busy and time.monotonic()<until:
                root.update()
                time.sleep(.01)
            assert not box.busy
        rows=list(events.db.execute('select * from delivery'))
        assert personal[0]==personal[1] and personal[0] not in repr(rows)
        assert code not in repr(rows)
        assert sent==['kim@example.org','guest@example.org']
        assert {r[-1] for r in rows}>={'SMTP 접수','전송 실패','QR 표시'}
    finally:
        events.db.close()
        root.destroy()
