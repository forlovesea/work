import tempfile,os
from pathlib import Path
tmp=tempfile.TemporaryDirectory()
os.environ['BLOG_HOME']=tmp.name
from engine import *
from exports import render
from blogstyle import MODES
import shutil
init()
for i,name in enumerate(['review','diary']):
    c=dict(config(),demo=True,category='AI 및 기술',blog_style=MODES[i],size=900,pictures=7)
    e=Engine(lambda *_:None,lambda *_:None)
    id=e.submit(c,collect(c,'온디바이스'))
    e.pool.shutdown()
    p=json.loads(query('SELECT data FROM posts WHERE id=?',id)[0]['data'])
    dest=Path('blog_samples')/name
    shutil.copytree(p['folder'],dest,dirs_exist_ok=True)
    html=render(p,True)
    assert html.count('data:image/png')==7 and '##' not in html and '<h2' not in html
    (dest/'article.html').write_text(html,'utf8')
    m=json.loads((dest/'metadata.json').read_text('utf8'));m['folder']='.'
    (dest/'metadata.json').write_text(json.dumps(m,ensure_ascii=False,indent=2),'utf8')
    print(name,len(p['body']),len(html))
