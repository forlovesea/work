from storage import *
from docx import Document
from docx.shared import Inches,Pt,RGBColor
from docx.oxml.ns import qn
from jinja2 import Environment
from blogstyle import DIARY
import base64
template=Environment(autoescape=True).from_string("""<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>{{p.title}}</title><style>body{margin:0 auto;max-width:740px;padding:46px 16px 90px;color:#292929;font-family:'Malgun Gothic',sans-serif;word-break:keep-all;overflow-wrap:anywhere}h1{font-size:clamp(23px,4vw,30px);font-weight:600;line-height:1.55;margin:0 auto 14px}header{margin:0 0 42px;text-align:center}small{color:#888}img{display:block;margin:0 auto}a{color:#567769;text-decoration:none}footer{margin:65px auto 0;line-height:1.95;font-size:13px;color:#777;text-align:center}footer p{margin:6px} @media(max-width:480px){body{padding:24px 6px}article p{font-size:16px!important}}</style>
{% if not copy %}<header><h1>{{p.title}}</h1><small>{{p.category}}　·　{{p.created[:10]}}{% if p.demo %}　·　데모{% endif %}</small></header>{% endif %}
<article style="text-align:center;font-family:'Malgun Gothic',sans-serif">
{% for k,v in rows %}{% if k=='img' %}<p style="text-align:center;margin:36px auto"><img style="width:100%;max-width:720px;height:auto" src="{{v.src}}" alt="{{v.caption}}"></p>{% else %}<p style="text-align:center;font-size:17px;line-height:1.95;margin:0 auto 29px;word-break:keep-all">{% for line in v.splitlines() %}{{line}}{% if not loop.last %}<br>{% endif %}{% endfor %}</p>{% endif %}{% endfor %}
</article><footer>{% for s in refs %}<p>[{{loop.index}}] <a href="{{s.url}}">{{s.title}}</a> · {{s.media}}</p>{% endfor %}
{% if stock %}<p>본문 사진은 이해를 돕기 위한 예시입니다. Unsplash {% for s in stock %}<a href="{{s.source}}">{{loop.index}}</a> {% endfor %}</p>{% endif %}{% if p.demo and not refs %}<p>가상 주제로 작성한 연습용 글입니다.</p>{% endif %}<p style="text-align:center;color:#467564;font-size:16px;margin-top:28px">{{p.hashtags}}</p></footer></html>""")
def blocks(p):
    lines=re.split(r'\n\s*\n',p['body'].strip())
    if len(lines)<3:lines=p['body'].splitlines()
    return [re.sub(r'(?m)^#+\s*','',s.strip()) for s in lines if s.strip()]
def rows(p,embed=False):
    parts=blocks(p) or ['']
    n=len(p['images'])
    diary=p.get('blog_style')==DIARY
    for j,para in enumerate(parts):
        for i,m in enumerate(p['images']):
            offset=(i+1)/(n+1) if diary else i/n
            if min(len(parts)-1,int(offset*len(parts)))==j:
                path=Path(p['folder'])/m['file']
                src='data:image/png;base64,'+base64.b64encode(path.read_bytes()).decode() if embed else m['file']
                yield 'img',dict(m,src=src)
        yield 'p',para
def refs(p):return p.get('references',p['sources'])
def stock(p):return [m for m in p['images'] if m['source'].startswith('https://images.unsplash.com/')]
def render(p,embed=False,copy=False):return template.render(p=p,rows=rows(p,embed),refs=refs(p),stock=stock(p),copy=copy)
def plain(p):
    sources='\n'.join(f"[{i}] {x['title']} · {x['url']}" for i,x in enumerate(refs(p),1))
    note='본문 사진은 이해를 돕기 위한 예시입니다. 사진 제공 Unsplash.' if stock(p) else ''
    return '\n\n'.join(x for x in [*blocks(p),sources,note,p['hashtags']] if x)
def export(p):
    folder=Path(p['folder'])
    doc=Document()
    style=doc.styles['Normal'];style.font.name='Malgun Gothic';style.font.size=Pt(11)
    style.element.rPr.rFonts.set(qn('w:eastAsia'),'맑은 고딕')
    def para(s,size=11):
        b=doc.add_paragraph();b.alignment=1
        b.paragraph_format.line_spacing=1.65;b.paragraph_format.space_after=Pt(16)
        b.paragraph_format.keep_together=True
        r=b.add_run(s);r.font.size=Pt(size);r.bold=size>15
        if size<11:r.font.color.rgb=RGBColor.from_string('668076')
        return b
    para(p['title'],19)
    if p['demo']:para('데모 · '+p['category'],9)
    for k,v in rows(p):
        if k=='img':
            pic=doc.add_picture(str(folder/v['file']),width=Inches(5.5))
            if pic.height>Inches(6):
                pic.width=int(pic.width*Inches(6)/pic.height);pic.height=Inches(6)
            doc.paragraphs[-1].alignment=1
        else:para(v)
    for i,s in enumerate(refs(p),1):para(f"[{i}] "+s['title']+' '+s['url'],9)
    if stock(p):para('본문 사진은 이해를 돕기 위한 예시입니다. 사진 제공 Unsplash.',9)
    para(p['hashtags'],10);doc.save(folder/'article.docx')
    for name,data in [('article.html',render(p)),('article.txt',p['title']+'\n\n'+plain(p)),('sources.json',refs(p)),('metadata.json',{k:v for k,v in p.items() if k not in ('settings','photos')})]:
        (folder/name).write_text(data if isinstance(data,str) else json.dumps(data,ensure_ascii=False,indent=2),'utf8')
