from providers import *
def validate(p,c):
    if not p['titles'] or not p['body'].strip() or not p['tags']:raise Hold('글 구성 미완성')
    if not c['demo'] and (not .8*c['length']<=len(p['body'])<=1.2*c['length'] or len(p['body'].splitlines())<5 or '[1]' not in p['body']):raise Hold('분량·문단·출처 확인 필요')
    if any(digest(x['body'])==digest(p['body']) or norm(p['titles'][0])==norm(x['title']) for x in history(c)) and not c['demo']:raise Hold("글 중복")
