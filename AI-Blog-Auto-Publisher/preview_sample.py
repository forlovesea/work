import os,tempfile
from pathlib import Path
tmp=tempfile.TemporaryDirectory()
os.environ['BLOG_HOME']=tmp.name
from engine import *
from exports import render
init()
c=dict(config(),category='AI 및 기술',size=1280,demo=True)
e=Engine(print,lambda p:None)
e.submit(c,collect(c,'온디바이스'))
e.pool.shutdown()
p=json.loads(posts()[0]['data'])
print(len(p['body']))
import shutil
dest=Path('sample')
shutil.copytree(p['folder'],dest,dirs_exist_ok=True)
(dest/'article.html').write_text(render(p,True),'utf8')
from PIL import Image
sheet=Image.new('RGB',(960,800),'white')
for i,m in enumerate(p['images']):
    with Image.open(dest/m['file']) as im:sheet.paste(im.resize((320,200)),(i%3*320,i//3*200))
sheet.save('proof.png')
