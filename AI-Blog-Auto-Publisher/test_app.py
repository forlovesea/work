import tempfile,os,unittest
tmp=tempfile.TemporaryDirectory()
os.environ['BLOG_HOME']=tmp.name
from engine import *
from publisher import publish
from docx import Document
from exports import render
from unittest.mock import patch
class Test(unittest.TestCase):
    def setUp(self):
        init()
        for table in ['jobs','posts','usage','clock']:query("DELETE FROM "+table)
        self.c=dict(config(),demo=True,auto=False,holiday=False,pictures=7,size=640)
        save(self.c)
        self.e=Engine(print,lambda p:None)
    def tearDown(self):self.e.pool.shutdown()
    def test_manual(self):
        id=self.e.submit(self.c,collect(self.c)[:1])
        self.e.pool.shutdown()
        p=json.loads(posts()[0]['data'])
        self.assertEqual(len(Document(Path(p['folder'])/'article.docx').inline_shapes),7)
        self.assertEqual(render(p,True).count('data:image/png'),7)
        self.assertTrue(analyze(collect(self.c)[:1],self.c)[0]['duplicate'])
        self.assertFalse(publish(id,'https://blog.naver.com/test/123'))
    def test_auto(self):
        save(dict(self.c,auto=True,holiday=True,times=now().strftime('%H:%M')))
        self.e.tick();self.e.tick()
        self.e.pool.shutdown()
        self.assertEqual(len(posts()),1)
        self.assertEqual(len(query("SELECT * FROM jobs")),1)
    def test_hold(self):
        self.e.news=lambda c:[]
        self.e.submit(self.c)
        self.e.pool.shutdown()
        self.assertEqual(query("SELECT state FROM jobs")[0]['state'],'보류')
    def test_group(self):
        a=collect(self.c)[0]
        self.assertEqual(analyze([a,dict(a,url='https://example.org/b')],self.c)[1]['group'],1)
    def test_holiday(self):
        self.assertFalse(slots(self.c,datetime(2026,12,25).date()))
if __name__=='__main__':unittest.main()

