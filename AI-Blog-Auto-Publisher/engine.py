from validator import *
from images import card
from exports import export
from notify import mail,report
import uuid,holidays
from concurrent.futures import ThreadPoolExecutor
from apscheduler.schedulers.background import BackgroundScheduler

KR=holidays.KR()
def slots(c,date):
    if str(date.isoweekday()) not in c['days'] or (not c['holiday'] and (date in KR or str(date) in c['extra'].split(','))):return []
    return [datetime.fromisoformat(str(date)+'T'+t).replace(tzinfo=ZONE) for t in sorted(c['times'].split(','))]
def upcoming(c,t):
    return next((x for i in range(32) for x in slots(c,t.date()+timedelta(days=i)) if x>t),None)
class Engine:
    def __init__(self,log,done,news=collect,writer=write,image=card):
        self.log,self.done,self.news,self.writer,self.image=log,done,news,writer,image
        self.pool=ThreadPoolExecutor(1)
        self.scheduler=BackgroundScheduler(timezone=ZONE)
        self.scheduler.add_job(self.tick,'interval',seconds=15,max_instances=1,coalesce=True)
    def start(self):
        self.scheduler.start()
        for j in query("SELECT id FROM jobs WHERE state='대기' ORDER BY scheduled"):self.pool.submit(self.run,j['id'])
        self.tick()
    def tick(self):
        c=config()
        t=now().replace(second=0,microsecond=0)
        with database() as db:
            db.execute("BEGIN IMMEDIATE")
            row=db.execute('SELECT * FROM clock').fetchone()
            last=datetime.fromisoformat(row['last']) if row else t-timedelta(minutes=1)
            skip=row['skip'] if row else 0
            ids=[]
            for i in reversed(range(min(30,(t.date()-last.date()).days)+1)):
                day=t.date()-timedelta(days=i)
                if c['auto']:
                    for x in slots(c,day):
                        if last<x<=t:
                            id=x.strftime('S%Y%m%d%H%M')
                            state='건너뜀' if skip or (x<t and not c['recover']) else '대기'
                            skip=0
                            if db.execute("INSERT OR IGNORE INTO jobs(id,scheduled,state,args) VALUES(?,?,?,?)",(id,x.strftime('%Y-%m-%d %H:%M:%S'),state,json.dumps([c,[]]))).rowcount and state=='대기':ids.append(id)
            db.execute("INSERT OR REPLACE INTO clock VALUES(1,?,?)",(t.isoformat(),skip))
            daily=c['recipient'] and not c['demo'] and t.strftime('%H:%M')==c['report'] and t>last
        for id in sorted(ids):self.pool.submit(self.run,id)
        if daily:self.pool.submit(self.notify,c,'블로그 일일 작업 결과',report())
    def submit(self,c,sources=None):
        id=uuid.uuid4().hex[:12]
        query("INSERT INTO jobs(id,scheduled,state,args) VALUES(?,?,'대기',?)",id,stamp(),json.dumps([c,sources or []]))
        self.pool.submit(self.run,id)
        return id
    def retry(self,id):
        with database() as db:
            if db.execute("UPDATE jobs SET state='대기',retry=retry+1,error='' WHERE id=? AND state='실패'",(id,)).rowcount:self.pool.submit(self.run,id)
    def notify(self,c,event,body,p=None):
        if c['recipient'] and not c['demo']:
            try: mail(c,event,body,p)
            except Exception:self.log("오류","메일 전송 실패 · "+event)
    def run(self,id):
        with database() as db:
            if not db.execute("UPDATE jobs SET state='진행' WHERE id=? AND state='대기'",(id,)).rowcount:return
            c,sources=json.loads(db.execute("SELECT args FROM jobs WHERE id=?",(id,)).fetchone()[0])
        self.log('진행',id+' · 뉴스 검토')
        try:
            if not sources:
                items=analyze(self.news(c),c)
                best=select(c,id,items)
                extra=[] if c['demo'] else self.news(c,' '.join(best['title'].split()[:3]))
                sources=[x for x in analyze([best]+items+extra,c) if x['group']==1][:6]
                if not c['demo'] and not any(s['trust'] for s in sources) and len({s['media'] for s in sources})<2:raise Hold("교차 확인 자료 부족")
            if not sources or len(analyze(sources,c))!=len(sources) or (not c['demo'] and any(x['duplicate'] for x in analyze(sources,c))):raise Hold('중복 또는 제외 주제')
            self.log('진행',id+' · 본문 작성')
            p=self.writer(c,sources,id)
            validate(p,c)
            title=p['titles'][0]
            p['photos']=c.get('photos',[]);p['blog_style']=mode(c)
            folder=ROOT/'output'/stamp()[:10]/(id+'_'+re.sub(r'[^\w -]','',title)[:32].strip())
            folder.mkdir(exist_ok=True,parents=True)
            p.update(id=id,created=stamp(),category=c['category'],demo=c['demo'],title=title,folder=str(folder),sources=sources,model='Demo' if c['demo'] else c['model'],hashtags=' '.join('#'+s.strip('# ').replace(' ','') for s in p['tags']),images=[],settings={k:v for k,v in c.items() if k not in ("login","recipient","sender","host")})
            self.log('진행',id+' · 무료 이미지 및 문서 저장')
            for i in range(c['pictures']):p['images'].append(self.image(p,i,c))
            export(p)
            remember(p)
        except Exception as e:
            state='보류' if isinstance(e,Hold) else '실패'
            reason=str(e) if isinstance(e,Hold) else type(e).__name__
            query("UPDATE jobs SET state=?,error=? WHERE id=?",state,reason,id)
            self.log('오류',id+' '+state+' · '+reason)
            self.notify(c,'작업 '+state,reason)
            return
        query("UPDATE jobs SET state='성공' WHERE id=?",id)
        self.log('성공',title+' · 발행 대기')
        self.done(p)
        self.notify(c,'생성 완료 · 발행 대기',title+'\n'+p['created'],p)
