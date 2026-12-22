from storage import *
from difflib import SequenceMatcher

def similar(a,b):
    x,y=(set(re.findall(r'\w{2,}',s.lower())) for s in (a,b))
    return len(x&y)/max(1,min(len(x),len(y)))>=.55 or SequenceMatcher(None,norm(a),norm(b)).ratio()>.65

def history(c):
    return [json.loads(r['data']) for r in query("SELECT data FROM posts WHERE created>=? AND demo=?",str((now()-timedelta(days=c['daysBack'])).date()),c['demo'])]
def analyze(items,c):
    past=[s for p in history(c) for s in p['sources']]
    groups=[]
    seen=set()
    for n in items:
        if n['url'] in seen or any(k.strip() in n['title']+n['summary'] for k in c['exclude'].split(',') if k.strip()): continue
        seen.add(n['url'])
        group=next((g for g in groups if similar(g[0]['title'],n['title'])),None)
        if group is None: group=[];groups.append(group)
        group.append(n)
    for i,g in enumerate(groups,1):
        dup=any(n['url']==s['url'] or similar(n['title'],s['title']) for s in past for n in g)
        for n in g:
            age=(now()-datetime.fromisoformat(n['date'])).total_seconds()/3600
            trust=any(n['media']==d.strip() or n['media'].endswith('.'+d.strip()) for d in c['trusted'].split(',') if d.strip())
            n.update(group=i,duplicate=dup,trust=trust,score=round(max(0,30-age*30/c['hours'])+min(30,10*len({s['media'] for s in g}))+20*trust+10*bool(c['priority'] and c['priority'] in n['title'])+10*(len(n['summary'])>60)))
    return sorted(sum(groups,[]),key=lambda n:n['score'],reverse=True)
