from PySide6.QtWidgets import *
from PySide6.QtCore import *
from PySide6.QtGui import *
from PySide6.QtWebEngineWidgets import QWebEngineView
from engine import *
from publisher import publish
from exports import render,plain
from blogstyle import MODES,mode
import winreg,shutil

CATS=list(TOPICS)
def box(parent=None,h=False):
    w=QWidget()
    l=(QHBoxLayout if h else QVBoxLayout)(w)
    l.setContentsMargins(6,5,6,5)
    l.container=w;
    if parent:parent.addWidget(w)
    return l
def add(l,w,stretch=0):
    l.addWidget(w,stretch)
    return w
def label(l,t):return add(l,QLabel(t))
def button(l,s,fn):
    b=add(l,QPushButton(s))
    b.clicked.connect(lambda:fn())
    return b
def combo(items):
    b=QComboBox();b.addItems(items);return b
def table(l,headers):
    w=add(l,QTableWidget(0,len(headers)),1)
    w.setHorizontalHeaderLabels(headers)
    w.setSelectionBehavior(QAbstractItemView.SelectRows)
    w.setEditTriggers(QAbstractItemView.NoEditTriggers)
    w.verticalHeader().hide()
    w.horizontalHeader().setStretchLastSection(True)
    w.setAlternatingRowColors(True)
    w.setColumnWidth(0,290)
    return w
def fill(w,rows):
    w.setRowCount(0)
    w.setRowCount(len(rows))
    for i,r in enumerate(rows):
        for j,x in enumerate(r):
            cell=QTableWidgetItem(str(x));cell.setToolTip(str(x))
            if x in ['실패','보류','진행','성공','완료']:cell.setForeground(QColor({'실패':'#bd3146','보류':'#bd3146','진행':'#b76a00'}.get(x,'#008666')))
            w.setItem(i,j,cell)
def openfile(f):QDesktopServices.openUrl(QUrl.fromLocalFile(str(f)))
class Window(QMainWindow):
    event=Signal(str,str)
    result=Signal(object)
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Blog Studio   /   AI Blog Auto Publisher")
        self.resize(1220,840)
        self.setStyleSheet("""
        QWidget{font:10pt 'Malgun Gothic';color:#183448;background:#f5f8fa}
        QLineEdit,QPlainTextEdit,QTextEdit,QComboBox,QTableWidget,QSpinBox,QDoubleSpinBox,QListWidget{background:white;border:1px solid #d6e1e6;border-radius:5px;padding:5px;selection-background-color:#197568;selection-color:white}
        QPushButton{background:#12695e;color:white;border-radius:5px;padding:7px 11px;font-weight:bold}
        QPushButton:hover{background:#108777} QPushButton:disabled{background:#a8b9bf}
        QTabBar::tab{padding:10px 18px;background:#e6eef1}QTabBar::tab:selected{background:#183448;color:white}
        QHeaderView::section{padding:6px;background:#dcebea;border:0}
        QGroupBox{font-weight:bold;margin-top:12px;padding-top:14px}
        """)
        self.c=config();self.fields={};self.keys={};self.items=[];self.p=None;self.connections={}
        self.event.connect(self.log);self.result.connect(lambda fn:fn(),Qt.QueuedConnection)
        self.engine=Engine(self.event.emit,lambda p:self.result.emit(lambda:self.generated(p)))
        l=box();self.setCentralWidget(l.parentWidget())
        head=box(l,True);label(head,'<b> BLOG STUDIO </b>　 /　콘텐츠 작업실');head.addStretch();self.status=label(head,'')
        self.tabs=add(l,QTabWidget(),1)
        pages=[]
        for title in ['대시보드','수동 모드','자동 모드','콘텐츠 관리','작업 이력','환경 설정']:
            page=box();pages.append(page);self.tabs.addTab(page.parentWidget(),title)
        dash,manual,auto,manage,jobs,settings=pages
        self.summary=label(dash,'');self.summary.setWordWrap(True)
        row=box(dash,True)
        button(row,'뉴스 수집 시작',lambda:self.tabs.setCurrentIndex(1));button(row,'즉시 실행',self.instant)
        row.addStretch()
        label(dash,'최근 콘텐츠')
        self.latest=table(dash,['제목','카테고리','검토','발행','생성 시각'])
        self.latest.doubleClicked.connect(lambda:self.loadrow(self.latest,self.recent))
        self.manual(manual)
        self.forms(auto,settings)
        bar=box(manage,True);self.search=add(bar,QLineEdit());self.search.setPlaceholderText('제목 · 본문 · 날짜 YYYY-MM-DD')
        self.filter=add(bar,combo(['전체']+CATS+['대기','승인','완료']))
        button(bar,'조회',self.refresh);button(bar,'열기',lambda:self.loadrow(self.library,self.filtered))
        self.library=table(manage,['제목','분류','검토','발행','생성 일시','게시글 URL'])
        self.library.doubleClicked.connect(lambda:self.loadrow(self.library,self.filtered))
        bar=box(jobs,True);button(bar,'새로고침',self.refresh);button(bar,'선택 실패 작업 재실행',self.retry)
        self.jobs=table(jobs,['작업 ID','예약 시각','상태','재시도','모델','토큰','USD','사유'])
        self.jobs.setColumnWidth(1,180)
        self.logs=add(l,QTextEdit());self.logs.setReadOnly(True);self.logs.setMaximumHeight(94);self.logs.document().setMaximumBlockCount(250)
        self.tray=QSystemTrayIcon(self.style().standardIcon(QStyle.SP_ComputerIcon),self)
        self.setWindowIcon(self.tray.icon())
        menu=QMenu(self);menu.addAction('열기',self.showNormal);menu.addAction('종료',self.close)
        self.tray.setContextMenu(menu);self.tray.activated.connect(lambda *_:self.showNormal());self.tray.show()
        self.timer=QTimer(self);self.timer.timeout.connect(self.clock);self.timer.start(1000)
        self.tabs.currentChanged.connect(self.refresh)
        self.engine.start();self.refresh();self.clock();self.log('성공','준비 완료 · '+str(ROOT))
    def manual(self,l):
        row=box(l,True)
        self.field(row,'hours','최근 시간',['1','3','6','12','24','48'])
        self.field(row,'category','분류',CATS)
        self.keyword=add(row,QLineEdit(),1);self.keyword.setPlaceholderText("검색어")
        self.order=add(row,combo(['화제성 추정','최신순','관련도']))
        self.order.currentIndexChanged.connect(self.sort)
        button(row,'뉴스 수집',self.fetch)
        self.news=table(l,['제목','매체','시간','분류','추정 점수','그룹','중복','요약','URL'])
        self.news.setColumnWidth(2,190);self.news.setColumnWidth(7,350)
        self.news.doubleClicked.connect(self.original)
        self.version=0
        self.fields['category'].currentTextChanged.connect(self.fetch)
        self.keyword.returnPressed.connect(self.fetch)
        row=box(l,True);self.count=label(row,'Ctrl로 여러 기사 선택 · 점수는 조회수가 아닌 추정값');row.addStretch()
        button(row,'원문 열기',self.original);button(row,'AI 추천',self.recommend);button(row,'선택 기사로 작성',self.generate)
        self.options=QGridLayout();l.addLayout(self.options)
        for i,(k,s) in enumerate(zip('length style purpose pictures titles tags size compression model'.split(),['목표 글자','문체','작성 목적','사진 수','제목 수','태그 수','가로 px','PNG 압축','텍스트 모델'])):
            b=box(h=True);self.field(b,k,s);self.options.addWidget(b.parentWidget(),i//3,i%3)
        r=box(l,True)
        self.photos=[]
        self.c.setdefault('blog_style',MODES[0]);self.field(r,'blog_style','블로그 문체',MODES)
        self.photo_count=label(r,'본문 사진 선택 가능')
        button(r,'내 사진 추가',self.pick_photos)
        button(r,'사진 초기화',lambda:self.set_photos([]))
        button(r,'작성 옵션 저장 · 자동 모드에도 적용',self.persist)
    def pick_photos(self):
        paths=QFileDialog.getOpenFileNames(self,'사용 권리가 있는 사진을 순서대로 선택','','Photos (*.png *.jpg *.jpeg *.webp)')[0]
        if paths:self.set_photos(paths)
    def set_photos(self,paths):
        self.photos=paths[:100]
        self.photo_count.setText(f'본문 사진 {len(self.photos)}장 · 나머지는 예시 사진')
    def field(self,l,k,s,choices=None):
        v=self.c[k]
        if choices:w=combo(choices);w.setCurrentText(str(v))
        elif isinstance(v,bool):w=QCheckBox();w.setChecked(v)
        elif isinstance(v,int):
            w=QSpinBox();w.setRange(*{'pictures':(0,10),'size':(480,2000),'length':(500,5000),'compression':(0,9),'tags':(1,20),'titles':(1,5),'port':(1,65535),'timeout':(5,300)}.get(k,(1,3650)));w.setValue(v)
        elif isinstance(v,float) or k in ['rateIn','rateOut','daily','monthly']:
            w=QDoubleSpinBox();w.setDecimals(5);w.setRange(0,100000);w.setValue(v)
        else:w=QLineEdit(v)
        self.fields[k]=w
        if isinstance(l,QFormLayout):l.addRow(s,w)
        else:label(l,s);add(l,w)
    def forms(self,auto,settings):
        label(auto,'<h2>매일 예약</h2>서울 시간 기준 · 1~10회 · 분류와 작성 옵션은 수동 모드에서 변경')
        form=QFormLayout();auto.addLayout(form)
        for k,s in zip('times days holiday extra recover priority exclude report'.split(),['시간 (쉼표 구분)','요일 (월 1 ~ 일 7)','공휴일에도 실행','추가 휴일 (YYYY-MM-DD,…)','누락 복구 (최대 30일)','우선 검색어','제외어 (쉼표 구분)','일일 보고 HH:MM']):self.field(form,k,s)
        r=box(auto,True)
        for s,f in [('저장',self.persist),('시작',lambda:self.mode(True)),('일시 정지',lambda:self.mode(False)),('종료',self.stop),('즉시 실행',self.instant),('다음 건너뛰기',lambda:query('UPDATE clock SET skip=1'))]:button(r,s,f)
        label(auto,'자동 실행은 프로그램이 켜져 있을 때 동작합니다. 최소화하면 트레이에서 계속 실행됩니다.');auto.addStretch()
        scroll=add(settings,QScrollArea());scroll.setWidgetResizable(True)
        w=QWidget();scroll.setWidget(w);f=QFormLayout(w)
        for k,s in zip('demo boot daysBack timeout ai news rss trusted editor rateIn rateOut daily monthly host port security login sender recipient attach'.split(),['데모 모드','로그인 시 실행','중복 검사 일수','통신 제한 초','OpenAI 기본 URL','네이버 검색 URL','RSS 2.0 주소 (쉼표)','신뢰 도메인 (쉼표)','블로그 편집기','입력 USD / 백만 토큰','출력 USD / 백만 토큰','일 한도 USD','월 한도 USD','SMTP 서버','포트','보안','SMTP 계정','발신자','수신자','HTML과 표지 첨부']):
            self.field(f,k,s,['STARTTLS','SSL','없음'] if k=='security' else None)
        for k,s in zip(['client','naver','openai','smtp'],['네이버 Client ID','네이버 Client Secret','OpenAI API Key','SMTP 비밀번호']):
            w=QLineEdit();w.setEchoMode(QLineEdit.Password);w.setPlaceholderText("빈칸은 기존 값 유지 · 삭제하려면 - 입력");self.keys[k]=w;f.addRow(s,w)
        row=box(settings,True);button(row,'전체 설정 저장',self.persist)
        for s in ['뉴스','AI','메일']:button(row,s+' 테스트',lambda s=s:self.test(s))
        button(row,'저장 위치',lambda:openfile(ROOT))
    def values(self):
        c=self.c.copy()
        for k,w in self.fields.items():
            if isinstance(w,QCheckBox):v=w.isChecked()
            elif isinstance(w,QLineEdit):v=w.text().strip()
            elif isinstance(w,QComboBox):v=w.currentText()
            else:v=w.value()
            c[k]=int(v) if k=='hours' else v
        times=[x.strip() for x in c['times'].split(',')]
        if not 1<=len(set(times))==len(times)<=10 or not re.fullmatch('[1-7]+',c['days']) or not all(re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d',x) for x in times+[c['report']]):raise Hold('요일 또는 예약 시각 확인')
        c['times']=','.join(sorted(times))
        return c
    def persist(self):
        try:
            c=self.values()
            if self.c['demo'] and not c['demo'] and c['auto']:c['auto']=False
            for k,w in self.keys.items():
                if w.text()=='-':
                    if secret(k):keyring.delete_password('AI Blog Auto Publisher',k)
                elif w.text():keyring.set_password('AI Blog Auto Publisher',k,w.text().strip())
                w.clear()
            if c['boot']!=self.c['boot']:
                with winreg.CreateKey(winreg.HKEY_CURRENT_USER,r'Software\Microsoft\Windows\CurrentVersion\Run') as k:
                    if c['boot']:winreg.SetValueEx(k,'BlogStudio',0,winreg.REG_SZ,'"'+sys.executable+'"'+('' if getattr(sys,'frozen',False) else ' "'+str(Path(__file__).with_name('main.py'))+'"'))
                    else:winreg.DeleteValue(k,'BlogStudio')
            save(c);self.c=c;self.connections.clear();self.log('성공','설정 저장 완료');return True
        except Exception as e:self.log('오류',str(e) if isinstance(e,Hold) else type(e).__name__)
    def mode(self,on):
        self.c=dict(self.c,auto=on)
        if not self.persist():self.c=config()
        else:query('UPDATE clock SET last=? WHERE id=1',now().replace(second=0,microsecond=0).isoformat())
    def stop(self):
        self.mode(False);query("UPDATE clock SET skip=0");query("UPDATE jobs SET state='취소' WHERE state='대기' AND id LIKE 'S%'")
    def instant(self):
        if self.persist():self.engine.submit(self.c)
    def retry(self):
        i=self.jobs.currentRow()
        if i>=0:self.engine.retry(self.jobs.item(i,0).text())
    def async_call(self,fn,cb,name):
        self.log('진행',name)
        def run():
            try:
                v=fn();self.result.emit(lambda:cb(v));self.event.emit('성공',name)
            except Exception as e:self.event.emit('오류',name+' · '+(str(e) if isinstance(e,Hold) else type(e).__name__))
        self.engine.pool.submit(run)
    def test(self,s):
        if not self.persist():return
        c=self.c
        def check():
            if s=='메일':return mail(c,'테스트','SMTP 연결 확인')
            if c['demo']:raise Hold('실제 연결은 데모 해제 후 가능')
            if s=='뉴스':return collect(c)
            return request(c,c['ai'].rstrip('/')+'/models/'+c['model'],headers={'Authorization':'Bearer '+secret('openai')})
        self.async_call(check,lambda _:self.connections.update({s:'연결됨'}),s+' 테스트')
    def fetch(self,*args):
        self.version+=1
        version=self.version
        self.items=[];self.sort()
        self.count.setText('수집 조건을 확인하세요')
        if not self.persist():return
        c=self.c;keyword=self.keyword.text().strip()
        self.count.setText(c['category']+' · 수집 중…')
        def receive(items):
            if version!=self.version:return
            self.items=items;self.origin=c;self.sort()
            note=' · 검색어·기간·제외어를 확인하세요' if len(items)<10 else ' · Ctrl 다중 선택 · 점수는 추정값'
            self.count.setText(f"{c['category']} · {len(items)}건"+note)
            self.log('성공',self.count.text())
        def work():
            if version!=self.version:return []
            try:return analyze(collect(c,keyword),c)
            except Exception:
                self.result.emit(lambda:self.count.setText('수집 실패 · 하단 로그 확인') if version==self.version else None)
                raise
        self.async_call(work,receive,'뉴스 수집')
    def sort(self):
        key=self.keyword.text()
        self.items.sort(key=lambda x:[x['score'],x['date'],x['title'].count(key) if key else 0][self.order.currentIndex()],reverse=True)
        fill(self.news,[[x[k] for k in ['title','media','date','category','score','group']]+['중복' if x['duplicate'] else '신규',x['summary'],x['url']] for x in self.items])
    def original(self):
        i=self.news.currentRow()
        if i>=0:QDesktopServices.openUrl(QUrl(self.items[i]['url']))
    def recommend(self):
        if self.items:
            items=self.items
            self.async_call(lambda:select(self.origin,'추천',items),lambda n:self.news.selectRow(items.index(n)) if items is self.items else None,'추천')
    def generate(self):
        s=[self.items[x.row()] for x in self.news.selectionModel().selectedRows()]
        if not s:return self.log('오류','기사를 먼저 선택하세요')
        if self.persist():
            if any(self.c[k]!=self.origin[k] for k in ('demo','category','hours')):return self.log('오류','변경된 조건으로 다시 수집하세요')
            self.engine.submit(dict(self.c,photos=self.photos[:self.c["pictures"]]),s);self.set_photos([])

    def generated(self,p):
        self.refresh()
        if self.tabs.currentIndex()==1 and not self.p and not p['id'].startswith('S'):self.edit(p)
    def loadrow(self,t,rows):
        if t.currentRow()>=0:self.edit(json.loads(rows[t.currentRow()]['data']))
    def log(self,s,msg):
        logging.info('%s %s',s,msg)
        color={'오류':'#be3941','성공':'#08785d'}.get(s,'#986205')
        self.logs.append(f'<span style="color:{color}">{stamp()[11:]}　{s}　{html.escape(msg)}</span>')
    def clock(self):
        t=now();day=str(t.date())
        self.status.setText(('DEMO   ' if self.c['demo'] else '실서비스   ')+('자동 실행' if self.c['auto'] else '예약 중지')+'　'+stamp()+' KST')
        if self.tabs.currentIndex()!=0:return
        a=usage(day);m=usage(day[:7])
        x=upcoming(self.c,t) if self.c['auto'] else None
        nexttime=x.strftime('%m/%d %H:%M')+' · '+str(x-t).split('.')[0]+' 남음' if x else '없음'
        stats=query("""SELECT sum(status='대기') wait,sum(status='완료') pub,sum(created LIKE ?) today FROM posts""",day+'%')[0]
        fails=query("SELECT count(*) n FROM jobs WHERE scheduled LIKE ? AND state='실패'",day+'%')[0]['n']
        conn=lambda k:'데모' if self.c['demo'] else self.connections.get(k,'미확인')
        self.summary.setText(f"""<h2>오늘의 작업　·　{day}</h2>
        <p>오늘 설정 예약　<b>{len(slots(self.c,t.date())) if self.c['auto'] else 0}</b>　　 생성　<b>{stats['today'] or 0}</b>　　 실패　<b>{fails}</b>　　 전체 발행 대기　<b>{stats['wait'] or 0}</b>　　 완료　<b>{stats['pub'] or 0}</b></p>
        <p>다음 예약　<b>{nexttime}</b>　　 AI　{conn('AI')}　　 뉴스　{conn('뉴스')}</p>
        <p>오늘 {a['tokens']:,} 토큰 · 예상 USD {a['cost']:.5f}　　 이번 달 USD {m['cost']:.5f}　　 무료 로컬 이미지 $0</p>""")
    def refresh(self,*args):
        rows=posts();self.recent=rows[:20]
        term=self.search.text();f=self.filter.currentText()
        self.filtered=[x for x in rows if term in x['title']+x['body']+x['created'] and f in ['전체',x['category'],x['status'],x['review']]]
        for t,data in [(self.latest,self.recent),(self.library,self.filtered)]:
            fill(t,[[x[k] for k in ['title','category','review','status','created','url'][:t.columnCount()]] for x in data])
        fill(self.jobs,[list(r.values()) for r in query("""SELECT j.id,scheduled,state,retry,coalesce(model,''),coalesce(sum(tokens),0),round(coalesce(sum(cost),0),6),error FROM jobs j LEFT JOIN usage ON job=j.id GROUP BY j.id ORDER BY scheduled DESC""")])
    def changeEvent(self,e):
        super().changeEvent(e)
        if e.type()==QEvent.WindowStateChange and self.isMinimized() and QSystemTrayIcon.isSystemTrayAvailable():QTimer.singleShot(0,self.hide)
    def closeEvent(self,e):
        self.engine.scheduler.shutdown(wait=False);self.engine.pool.shutdown(wait=False);self.tray.hide();e.accept()
    def edit(self,p):
        self.p=p
        try:Editor(self,p).exec()
        finally:self.p=None;self.refresh()

class Editor(QDialog):
    def __init__(self,owner,p):
        super().__init__(owner);self.owner=owner;self.p=p
        self.resize(1180,780);self.setWindowTitle("검토 및 내보내기")
        l=QVBoxLayout(self)
        row=box(l,True)
        self.title=add(row,combo(p['titles']),1);self.title.setEditable(True);self.title.setCurrentText(p['title'])
        button(row,'제목 복사',lambda:QApplication.clipboard().setText(self.title.currentText()))
        button(row,'모바일 / PC',lambda:self.view.setMaximumWidth(390 if self.view.maximumWidth()>400 else 16777215))
        cols=box(l,True);left=box(cols);cols.setStretch(0,1)
        self.voice=add(left,combo(MODES))
        self.voice.setCurrentText(p.get('blog_style',mode(owner.c)))
        self.voice.setToolTip('선택한 문체는 본문 재생성 시 적용됩니다.')
        self.body=add(left,QPlainTextEdit(p['body']),1)
        self.tags=add(left,QLineEdit(p['hashtags']))
        self.list=add(left,QListWidget());self.list.setMaximumHeight(116)
        self.view=add(cols,QWebEngineView(),1)
        self.view.setContextMenuPolicy(Qt.NoContextMenu)
        self.work=box(left,True)
        for s,fn in [('↑',lambda:self.move(-1)),('↓',lambda:self.move(1)),('삭제',self.remove),('교체',self.replace),('예시 사진',lambda:self.replace(True))]:button(self.work,s,fn)
        bar=box(l,True)
        for s,fn in [('저장',self.commit),('본문 재생성',self.rewrite),('본문 복사',self.copy),('태그 복사',lambda:QApplication.clipboard().setText(self.tags.text())),('독립 HTML',self.htmlfile),('Word',self.download),('이미지 저장',self.download_images),('폴더',lambda:openfile(p['folder']))]:button(bar,s,fn)
        self.info=label(l,'')
        row=box(l,True);button(row,'근거·권리 검토 후 승인',self.approve);button(row,'네이버 편집기',self.naver)
        self.url=add(row,QLineEdit(),1);self.url.setPlaceholderText('https://blog.naver.com/블로그ID/글번호')
        button(row,'실제 발행 확인',self.confirm)
        self.delay=QTimer(self);self.delay.setSingleShot(True);self.delay.timeout.connect(self.preview)
        for sig in [self.title.currentTextChanged,self.body.textChanged,self.tags.textChanged]:sig.connect(lambda:self.delay.start(400))
        self.reload();self.preview();self.state()
    def state(self):
        r=query("SELECT * FROM posts WHERE id=?",self.p['id'])[0]
        self.locked=r['status']=='완료'
        if self.locked:self.url.setText(r['url'])
        self.info.setText(r['review']+' · '+r['status']+'　'+('데모는 실제 발행 불가' if r['demo'] else '원문과 이미지 권리를 확인하세요. 건강·금융·법률 정보는 추가 검증이 필요합니다.'))
        self.work.parentWidget().setEnabled(not self.locked)
        for w in [self.body,self.tags,self.title]:w.setEnabled(not self.locked)
    def sync(self):
        self.p.update(title=self.title.currentText(),body=self.body.toPlainText(),hashtags=self.tags.text())
    def preview(self):
        self.sync()
        self.view.setHtml(render(self.p),QUrl.fromLocalFile(self.p['folder']+os.sep))
    def reload(self,i=0):
        self.list.clear()
        for m in self.p['images']:self.list.addItem(m['file']+'   ·   '+m['caption'])
        self.list.setCurrentRow(i)
    def commit(self):
        self.sync()
        if self.locked:return True
        if not self.p['title'].strip() or not self.p['body'].strip():return False
        try:
            if json.loads(query('SELECT data FROM posts WHERE id=?',self.p['id'])[0]['data'])!=self.p:
                export(self.p);remember(self.p)
            self.state();self.preview();return True
        except Exception as e:QMessageBox.warning(self,'저장 실패',type(e).__name__+' · 열려 있는 문서를 닫아 주세요.');return False
    def move(self,d):
        i=self.list.currentRow();a=self.p['images']
        if i>=0 and 0<=i+d<len(a):a.insert(i+d,a.pop(i));self.reload(i+d);self.preview()
    def remove(self):
        i=self.list.currentRow()
        if i>=0:self.p['images'].pop(i);self.reload();self.preview()
    def replace(self,generate=False):
        self.sync();i=self.list.currentRow()
        if i<0:return
        src=''
        if not generate:
            src=QFileDialog.getOpenFileName(self,'사용 권리가 있는 이미지 선택','','Images (*.png *.jpg *.jpeg *.webp)')[0]
            if not src:return
        try:
            a=self.p['images'];orig=a[i]['file']
            index=0 if 'cover' in orig else int(orig[-6:-4])
            a[i]=card(dict(self.p,photos=[]),index,self.p['settings'],src)
            self.reload(i);self.commit()
        except Exception as e:QMessageBox.warning(self,'이미지 오류',type(e).__name__)

    def rewrite(self):
        if self.locked or QMessageBox.question(self,'본문 재생성','현재 글의 본문과 기존 카드를 새 버전으로 교체하고 저장할까요?')!=QMessageBox.Yes:return
        p=self.p;c=dict(self.owner.c)
        if p['demo']!=c['demo']:return
        c['blog_style']=self.voice.currentText();c['category']=p['category']
        c.update({k:p['settings'][k] for k in ['length','purpose','style','titles','tags']})
        def work():
            data=write(c,p['sources'],p['id'],rewrite=True)
            validate(data,c);return data
        def done(data):
            if self.owner.p is p:
                p['blog_style']=mode(c)
                p.update({k:v for k,v in data.items() if k in ('feature','references','visuals')})
                self.body.setPlainText(data['body']);self.tags.setText(' '.join('#'+x.strip('#') for x in data['tags']))
                self.title.clear();self.title.addItems(data['titles']);p['titles']=data['titles']
                self.sync()
                for j,m in enumerate(p['images']):
                    if m['source']=='로컬 카드' or m['source'].startswith('https://images.unsplash.com/'):
                        idx=0 if 'cover' in m['file'] else int(m['file'][-6:-4])
                        p['images'][j]=card(dict(p,photos=[]),idx,p['settings'])
                self.reload();self.commit()
        self.owner.async_call(work,done,'본문 재생성')
        self.info.setText('재생성 중 · 창을 열어 두세요. 완료 후 본문과 사진가 자동 저장됩니다.')
    def copy(self):
        if self.commit():
            m=QMimeData();m.setHtml(render(self.p,True,copy=True));m.setText(plain(self.p));QApplication.clipboard().setMimeData(m)
    def htmlfile(self):
        if self.commit():
            f=QFileDialog.getSaveFileName(self,'이미지 내장','article.html','HTML (*.html)')[0]
            if f:Path(f).write_text(render(self.p,True),'utf8')
    def download(self):
        if self.commit():
            f=QFileDialog.getSaveFileName(self,'저장','article.docx','Word (*.docx)')[0]
            if f:shutil.copyfile(Path(self.p['folder'])/'article.docx',f)
    def download_images(self):
        d=QFileDialog.getExistingDirectory(self,'이미지 저장 위치')
        if d:
            dest=Path(d)/('images_'+uuid.uuid4().hex[:6]);dest.mkdir()
            for i,m in enumerate(self.p['images']):shutil.copyfile(Path(self.p['folder'])/m['file'],dest/f'{i:02}.png')
    def approve(self):
        if not self.locked and self.commit() and QMessageBox.question(self,'검토 승인','출처, 사실관계, 민감 정보와 이미지 사용 권리를 확인했습니까?')==QMessageBox.Yes:
            query("UPDATE posts SET review='승인' WHERE id=?",self.p['id']);self.state()
    def naver(self):
        if not self.p['demo'] and self.owner.c['editor'].startswith('https://'):QDesktopServices.openUrl(QUrl(self.owner.c['editor']))
    def confirm(self):
        url=self.url.text().strip()
        if self.locked or not self.commit():return
        if QMessageBox.question(self,'게시 확인','직접 게시하고 해당 URL의 게시물을 확인했습니까?')!=QMessageBox.Yes:return
        if publish(self.p['id'],url):
            self.state();self.owner.engine.pool.submit(self.owner.engine.notify,self.owner.c,'발행 완료',self.p['title']+'\n'+url)
        else:QMessageBox.warning(self,'발행 대기','실서비스 글 승인 및 네이버 게시물 주소를 확인하세요.')

def launch():
    app=QApplication(sys.argv)
    lock=QLockFile(str(ROOT/'studio.lock'));lock.setStaleLockTime(0)
    if not lock.tryLock(50):return
    init();window=Window()
    if '--smoke' in sys.argv and os.environ.get('BLOG_HOME') and window.c['demo']:
        window.fetch()
        def check():
            if not window.items:return
            window.news.selectRow(0);window.generate();poll.stop()
        poll=QTimer();poll.timeout.connect(check);poll.start(100)
        def verify():
            if not posts():return
            e=Editor(window,json.loads(posts()[0]['data']))
            e.body.appendPlainText('검증');e.copy()
            assert QApplication.clipboard().mimeData().hasHtml() and QApplication.clipboard().mimeData().hasText()
            assert 'Windows' in str(keyring.get_keyring())
            (ROOT/'smoke.ok').write_text(sys.version,'utf8')
            watch.stop();e.close();window.close();app.quit()
        watch=QTimer();watch.timeout.connect(verify);watch.start(500)
        QTimer.singleShot(30000,app.quit)
    else:window.show()
    app.exec()

