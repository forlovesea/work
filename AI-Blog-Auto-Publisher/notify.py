from storage import *
import smtplib,ssl
from email.message import EmailMessage
def report():
    day=stamp()[:10]
    jobs=query("SELECT * FROM jobs WHERE scheduled LIKE ?",day+'%')
    ps=query("SELECT * FROM posts WHERE created LIKE ? OR published LIKE ?",day+'%',day+'%')
    return '\n'.join([f"예약 등록 {sum(j['id'].startswith('S') for j in jobs)} · 생성 {sum(p['created'].startswith(day) for p in ps)} · 실패 {sum(j['state']=='실패' for j in jobs)} · 발행 {sum(p['published'].startswith(day) for p in ps)} · 대기 {sum(p['status']=='대기' for p in ps)}",f"예상 USD {usage(day)['cost']:.5f}"]+[p['created']+' '+p['title']+' '+p['url'] for p in ps]+[j['error'] for j in jobs if j['error']])
def mail(c,event,body,p=None):
    if not c['recipient']:raise ValueError('recipient')
    msg=EmailMessage()
    msg['Subject']='[AI Blog] '+stamp()[:10]+' '+event
    msg['From']=c['sender'];msg['To']=c['recipient']
    msg.set_content(body)
    if p and c['attach']:
        for name in ['article.html']+([p['images'][0]['file']] if p['images'] else []):
            f=Path(p['folder'])/name
            msg.add_attachment(f.read_bytes(),maintype='image' if name.endswith('png') else 'text',subtype='png' if name.endswith('png') else 'html',filename=f.name)
    ctx=ssl.create_default_context()
    with (smtplib.SMTP_SSL(c['host'],c['port'],timeout=25,context=ctx) if c['security']=='SSL' else smtplib.SMTP(c['host'],c['port'],timeout=25)) as s:
        if c['security']=='STARTTLS':s.starttls(context=ctx)
        if c['login']:
            if c['security']=='없음':raise ValueError('TLS')
            s.login(c['login'],secret('smtp'))
        s.send_message(msg)
