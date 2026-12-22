import os,json,sqlite3,logging,sys,hashlib,re
from logging.handlers import RotatingFileHandler
from datetime import datetime,timedelta
from zoneinfo import ZoneInfo
from pathlib import Path
from contextlib import contextmanager
import keyring
from keyring.backends.Windows import WinVaultKeyring
keyring.set_keyring(WinVaultKeyring())

ZONE=ZoneInfo("Asia/Seoul")
ROOT=Path(os.environ.get("BLOG_HOME",Path(os.environ["LOCALAPPDATA"])/"AI Blog Auto Publisher"))
ROOT.mkdir(parents=True,exist_ok=True)
logging.basicConfig(level=logging.INFO,format="%(asctime)s %(message)s",handlers=[RotatingFileHandler(ROOT/"app.log",maxBytes=1000000,backupCount=5,encoding="utf8")])
def now(): return datetime.now(ZONE)
def stamp(): return now().strftime("%Y-%m-%d %H:%M:%S")
def norm(s): return re.sub(r'\W','',s.lower())
def digest(s): return hashlib.sha256(norm(s).encode()).hexdigest()
def config():
    c=json.loads(Path(__file__).with_name("defaults.json").read_text("utf8"))
    if (ROOT/"settings.json").exists(): c.update(json.loads((ROOT/"settings.json").read_text("utf8")))
    return c
def save(c):
    temp=ROOT/"settings.tmp"
    temp.write_text(json.dumps(c,ensure_ascii=False,indent=2),"utf8")
    temp.replace(ROOT/"settings.json")
def secret(k): return keyring.get_password("AI Blog Auto Publisher",k) or ""
@contextmanager
def database():
    db=sqlite3.connect(ROOT/"blog.sqlite",timeout=20)
    db.row_factory=sqlite3.Row
    try:
        with db: yield db
    finally: db.close()
def query(sql,*a):
    with database() as db: return [dict(x) for x in db.execute(sql,a)]
def init():
    with database() as db:
        db.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY,scheduled TEXT,state TEXT,error TEXT DEFAULT '',retry INTEGER DEFAULT 0,args TEXT);
        CREATE TABLE IF NOT EXISTS posts(id TEXT PRIMARY KEY,created TEXT,category TEXT,title TEXT,body TEXT,hash TEXT,folder TEXT,data TEXT,review TEXT,status TEXT,url TEXT DEFAULT '',published TEXT DEFAULT '',demo INTEGER);
        CREATE TABLE IF NOT EXISTS usage(job TEXT,at TEXT,model TEXT,tokens INTEGER,cost REAL);
        CREATE TABLE IF NOT EXISTS clock(id INTEGER PRIMARY KEY,last TEXT,skip INTEGER);
        """)
        db.execute("UPDATE jobs SET state='실패',error='이전 실행 중단' WHERE state='진행' AND id NOT IN (SELECT id FROM posts)")
        db.execute("UPDATE jobs SET state='성공' WHERE id IN (SELECT id FROM posts)")
def usage(period):
    return query("SELECT coalesce(sum(tokens),0) tokens,coalesce(sum(cost),0) cost FROM usage WHERE at LIKE ?",period+"%")[0]
def posts(): return query("SELECT * FROM posts ORDER BY created DESC")
def remember(p):
    with database() as db:
        db.execute("""INSERT INTO posts(id,created,category,title,body,hash,folder,data,review,status,demo)
        VALUES(?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET title=excluded.title,body=excluded.body,hash=excluded.hash,data=excluded.data,review=excluded.review WHERE posts.status='대기'""",
        (p["id"],p["created"],p["category"],p["title"],p["body"],digest(p["body"]),p["folder"],json.dumps(p,ensure_ascii=False),"검토 필요","대기",p["demo"]))
