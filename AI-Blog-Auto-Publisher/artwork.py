from PIL import Image,ImageDraw,ImageFont
from functools import lru_cache
import re
@lru_cache(80)
def font(n,b=True):return ImageFont.truetype('malgunbd.ttf' if b else 'malgun.ttf',n)
def draw(p,i,c):
    sections=[s.strip().splitlines() for s in p['body'].split('## ') if s.strip()]
    n=min(len(sections)-1,i*len(sections)//c['pictures'])
    section=sections[n]
    h=section[0].strip()
    dark=i in (0,2,5,8)
    bg,ink,accent,soft=('#102542','#f5faff','#79ebce','#213e5e') if dark else ('#f6f4ed','#102542','#006b60','#dbece4')
    gold='#ffb567';mint='#79ebce'
    im=Image.new('RGB',(1280,800),bg);d=ImageDraw.Draw(im)
    def text(x,y,s,size,color=None,b=True):
        d.text((x,y),s,font=font(size,b),fill=color or ink,anchor='lt')
    def rect(x,y,w,h,col,r=22):d.rounded_rectangle((x,y,x+w,y+h),r,fill=col)
    def wrap(s,w,size,limit):
        for z in range(size,22,-3):
            lines=['']
            for word in s.split():
                v=(lines[-1]+' '+word).strip()
                if d.textlength(v,font(z))>w and lines[-1]:lines.append(word)
                else:lines[-1]=v
            if len(lines)<=limit and all(d.textlength(l,font(z))<=w for l in lines):return lines,z
        return [s[:max(4,w//size)]+'…'],size
    def block(x,y,s,w,size,limit=3,col=None):
        lines,z=wrap(s,w,size,limit)
        for j,line in enumerate(lines):text(x,y+j*int(z*1.42),line,z,col)
    def chip(x,y):
        for j in range(7):
            k=j*28+28
            for a,b in [((x+k,y-19),(x+k,y+244)),((x-19,y+k),(x+244,y+k))]:d.line((a,b),mint,8)
        rect(x,y,225,225,'#427289',32);rect(x+13,y+13,199,199,'#122943',26)
        rect(x+34,y+34,157,157,mint,20);text(x+64,y+78,'AI',74,'#112944')
    def phone(x,y):
        rect(x+18,y+18,248,442,'#081b30',45);rect(x,y,248,442,'#9fc5d1',45)
        rect(x+8,y+8,232,426,'#173451',40);rect(x+86,y+20,76,16,'#081b30',8)
        rect(x+36,y+141,168,90,'#f5faff',15);rect(x+204,y+169,9,34,'#f5faff',4)
        rect(x+44,y+149,152,74,'#173451',10)
        for j in range(3):rect(x+52+j*47,y+157,42,58,mint,5)
        d.polygon([(x+142,y+251),(x+83,y+324),(x+120,y+324),(x+107,y+381),(x+167,y+300),(x+130,y+300)],fill=gold)
    def badge():
        rect(70,62,38,12,accent,6);text(130,50,p['category'],32,accent)
        text(1050,51,f"{i+1:02}   /   {c['pictures']:02}",30,accent)
    badge()
    feature=p.get('feature') and i<7
    caption=h
    if i==0:
        for r in range(315,100,-42):d.ellipse((939-r,415-r,939+r,415+r),outline='#234564',width=3)
        if feature:
            text(70,215,'온디바이스 AI',76);text(70,330,'배터리가 정말',72);text(70,435,'더 오래갈까?',80,mint)
            text(72,650,'전력과 시간으로 읽는 스마트폰 효율',33,ink,False)
            phone(840,185);caption='기기 안에서 처리할 때와 서버에 맡길 때의 차이'
        else:
            block(70,225,p['title'].replace('[데모] ',''),620,67,4)
            if p['category'] in ['AI 및 기술','IT 및 과학']:chip(835,307)
            else:
                rect(773,220,375,404,'#82cfc4',30);rect(745,195,375,404,'#fff8ec',30)
                d.ellipse((788,245,895,352),fill=gold)
                d.polygon([(770,468),(895,325),(970,413),(1030,350),(1090,468)],fill='#267d79')
                for j in range(2):rect(781,500+j*36,290-j*80,13,'#173451',6)
            text(70,673,'FIELD NOTES     /     '+p['created'][:10],26,accent)
    elif feature:
        captions=['','두 처리 경로에서 휴대폰이 맡는 일','같은 작업 한 번에 필요한 에너지 · 가상 계산','제품 리뷰를 읽을 때 맞춰 볼 조건','내 기기에서 비교하는 순서','사용 환경에 따라 달라지는 우선순위','다음 비교를 위한 기록 양식']
        caption=captions[i]
        titles=['','연산은 어디서 이뤄질까?','4W가 2W보다 적게 쓴 이유','최대 성능보다 먼저 볼 세 가지','한 번의 차이로 단정하지 않기','내가 자주 하는 일부터','한 줄씩 채우는 비교 노트']
        text(70,145,titles[i],59)
        if i==1:
            for j,(a,b) in enumerate([('기기 안에서','입력    →    내 폰의 모델    →    결과'),('서버를 통해','전송    →    서버 연산    →    수신')]):
                y=285+j*195;rect(70,y,1140,165,soft if not j else '#f2dfc9')
                text(108,y+58,a,38);text(456,y+58,b,35)
            text(72,700,'같은 앱에서도 기능마다 처리 경로가 달라질 수 있어요.',30,accent)
        elif i==2:
            for j,(a,v) in enumerate([('A     4 W  ×  3초',12),('B     2 W  ×  8초',16)]):
                y=290+160*j;text(72,y,a,35);rect(70,y+56,v*58,58,[mint,gold][j],10);text(96+v*58,y+65,str(v)+' J',37)
            text(70,660,'가상 예시   /   평균 전력(W) × 시간(s) = 에너지(J)',34,accent)
        else:
            data={3:[('입력','같은 길이와 난이도인가요?'),('품질','날짜와 금액이 정확한가요?'),('반복','첫 실행과 반복 실행을 구분했나요?')],4:[('준비','모델 다운로드를 먼저 끝내기'),('조건','밝기와 절전 모드 고정하기'),('비교','같은 자료로 순서를 바꿔 반복하기')],5:[('이동 중 번역','새 문장으로 오프라인 작동 확인'),('회의록 요약','결정 사항과 담당자 누락 확인'),('민감한 자료','외부 전송과 동기화 정책 확인')],6:[('작업과 분량','예시   /   녹음 30분, 기기 내 처리'),('시간과 잔량','걸린 시간  _____    시작  ____    종료  ____'),('결과 품질','빠진 정보와 수정한 부분  ______________')]}[i]
            for j,(a,b) in enumerate(data):
                y=276+j*144;rect(70,y,1140,122,soft)
                text(104,y+41,f'0{j+1}',33,accent);text(197,y+39,a,36);block(500,y+38,b,665,34,1)
    else:
        ideas=p.get('visuals') or []
        v=ideas[n] if n<len(ideas) and isinstance(ideas[n],dict) else {}
        heading=str(v.get('heading') or h)
        items=[x for x in v.get('points',[]) if isinstance(x,str) and x.strip()][:3]
        if not items:items=[re.sub(r'\[\d+\]','',s).strip() for s in section[1:] if s.strip()][:2] or [h]
        block(70,135,heading,1130,54,2)
        if len(items)==1:
            rect(70,310,1140,405,soft)
            text(109,340,'“',82,accent)
            block(146,408,items[0].split('. ')[0],990,43,5)
        else:
            for j,s in enumerate(items):
                y=300+j*146;rect(70,y,1140,132,soft);text(104,y+43,f'0{j+1}',36,accent)
                block(210,y+22,s,955,35,2)
        caption=heading
    return im.resize((c['size'],round(c['size']*.625)),Image.Resampling.LANCZOS),caption
