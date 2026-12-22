import test_app
from engine import *
from unittest.mock import patch
import unittest
from PIL import Image
from docx import Document
from exports import render

class Editorial(unittest.TestCase):
    def setUp(self):
        init()
        self.c=dict(config(),demo=True,category='AI 및 기술',pictures=7,size=720,priority='',exclude='')
        self.src=collect(self.c,'온디바이스')
    def test_article(self):
        e=Engine(lambda *_:None,lambda *_:None)
        id=e.submit(self.c,self.src)
        e.pool.shutdown()
        p=json.loads(query('select data from posts where id=?',id)[0]['data'])
        self.assertTrue(2000 <=len(p['body'])<=3000)
        self.assertNotIn('휴무',p['body'])
        self.assertIn('12J',p['body'])
        markup=render(p,True)
        self.assertNotIn('example.org',markup)
        self.assertEqual(markup.count('data:image/png'),7)
        self.assertEqual(len(Document(Path(p['folder'])/'article.docx').inline_shapes),7)
        self.assertEqual(len({(Path(p['folder'])/m['file']).read_bytes() for m in p['images']}),7)
    def test_photos(self):
        photo=ROOT/'test.png'
        Image.new('RGB',(301,400),'red').save(photo)
        e=Engine(lambda *_:None,lambda *_:None)
        id=e.submit(dict(self.c,photos=[str(photo)]),self.src)
        e.pool.shutdown()
        p=json.loads(query('select data from posts where id=?',id)[0]['data'])
        self.assertEqual(p['images'][0]['source'],'test.png')
        self.assertIn('unsplash.com',p['images'][2]['source'])
    def test_guides(self):
        from categories import TOPICS
        guides=set()
        for cat in TOPICS:
            c=dict(self.c,category=cat)
            guides.add(write(c,collect(c)[:1],'x')['body'].split('바로 ')[1])
        self.assertEqual(len(guides),12)
    @patch('providers.ai')
    def test_editor(self,m):
        m.side_effect=[dict(body='first'),dict(ok=False,reason='근거 부족'),dict(body='second'),dict(ok=True)]
        result=write(dict(self.c,demo=False),self.src,'rewrite',True)
        self.assertEqual(result['body'],'second')
        self.assertEqual(m.call_count,4)
    @patch('providers.ai')
    def test_hold(self,m):
        m.side_effect=[dict(body='first'),dict(ok=False),dict(body='second'),dict(ok=False)]
        with self.assertRaises(Hold):write(dict(self.c,demo=False),self.src,'rewrite',True)
