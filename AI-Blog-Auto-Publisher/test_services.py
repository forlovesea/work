import test_app
from engine import *
from unittest.mock import patch,MagicMock
from email.utils import format_datetime
from publisher import publish
import unittest
class Services(unittest.TestCase):
    def setUp(self):
        init()
        for table in ('jobs','posts','usage','clock'):query('DELETE FROM '+table)
        self.c=dict(config(),demo=False,auto=False,rateIn=1,rateOut=4,daily=1,monthly=10,rss='',recipient='reader@example.org',sender='studio@example.org')
        save(self.c)
        self.e=Engine(lambda *_:None,lambda *_:None)
    def tearDown(self):self.e.pool.shutdown()
    @patch('providers.secret',return_value='fake')
    @patch('providers.requests.request')
    @patch('notify.smtplib.SMTP')
    def test_pipeline(self,smtp,http,key):
        def fake(method,url,**kwargs):
            r=MagicMock(status_code=200)
            if method=='GET':
                r.json.return_value=dict(items=[dict(title='도서관 공지',link='https://library.go.kr/news',description='자료',pubDate=format_datetime(now()))])
            else:
                instruction=kwargs['json']['messages'][0]['content']
                content=dict(index=0) if 'index' in instruction else dict(ok=True) if 'ok=' in instruction else dict(titles=['자료 해설'],body='자료를 읽다 보니 궁금해져요.\n[1] '+('자료 확인 '*55)+'\n\n')
                if 'body' in content:content.update(body=content['body']*7,tags=['자료'])
                r.json.return_value=dict(usage=dict(prompt_tokens=10,completion_tokens=10,total_tokens=20),choices=[dict(message=dict(content=json.dumps(content)))])
            return r
        http.side_effect=fake
        smtp.return_value.__enter__.return_value.send_message.side_effect=OSError()
        id=self.e.submit(self.c)
        self.e.pool.shutdown()
        self.assertEqual(query('SELECT state FROM jobs')[0]['state'],'성공')
        self.assertEqual(usage(stamp()[:10])['tokens'],60)
        smtp.return_value.__enter__.return_value.send_message.assert_called_once()
        url='https://blog.naver.com/sample/123'
        self.assertFalse(publish(id,url))
        query("UPDATE posts SET review='승인'")
        self.assertFalse(publish(id,'https://invalid.example/blog/123'))
        self.assertTrue(publish(id,url))
        self.assertFalse(publish(id,url))
    @patch('providers.secret',return_value='fake')
    @patch('providers.requests.request')
    def test_budget(self,http,key):
        with self.assertRaises(Hold):ai(dict(self.c,daily=0),'id','test',[])
        http.assert_not_called()
    @patch('providers.requests.request')
    @patch('providers.secret',return_value='')
    def test_rss(self,key,http):
        http.return_value.status_code=200
        http.return_value.content=f'<rss><channel><item><title>도서관</title><link>https://example.org/story</link><pubDate>{format_datetime(now())}</pubDate></item></channel></rss>'.encode()
        self.assertEqual(len(collect(dict(self.c,rss='https://example.org/feed'),'도서관')),1)
    def test_skip(self):
        save(dict(self.c,auto=True,times=now().strftime('%H:%M'),holiday=True))
        query("INSERT INTO clock VALUES(1,?,1)",(now()-timedelta(minutes=1)).isoformat())
        self.e.tick()
        self.assertEqual(query("SELECT state FROM jobs")[0]['state'],'건너뜀')
    def test_recover(self):
        query("INSERT INTO jobs VALUES('test',?,'진행','',0,'')",stamp())
        init()
        self.assertEqual(query("SELECT state FROM jobs")[0]['state'],'실패')
