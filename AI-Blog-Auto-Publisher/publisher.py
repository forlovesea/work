from storage import *
from urllib.parse import urlsplit
def publish(id,url):
    u=urlsplit(url)
    if u.scheme!='https' or u.hostname not in ('blog.naver.com','m.blog.naver.com') or not re.fullmatch(r'/[\w.-]+/\d+/?',u.path):return False
    with database() as db:
        return db.execute("UPDATE posts SET status='완료',published=?,url=? WHERE id=? AND review='승인' AND status='대기' AND demo=0",(stamp(),url,id)).rowcount==1
