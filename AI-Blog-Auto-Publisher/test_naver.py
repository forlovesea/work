import test_app,unittest
from engine import *
from blogstyle import MODES,scene
from exports import rows,render,plain
from categories import TOPICS
class BlogStyleTests(unittest.TestCase):
    def test_photos(self):
        for cat in TOPICS:
            paths=[scene(dict(category=cat,sources=[dict(title='example')]),i)[0] for i in range(10)]
            self.assertTrue(all(p.is_file() for p in paths))
            self.assertEqual(len(set(paths)),10)
    def test_modes(self):
        init()
        for i,voice in enumerate(MODES):
            c=dict(config(),demo=True,category='AI 및 기술',blog_style=voice,pictures=2,size=480)
            e=Engine(lambda *_:None,lambda *_:None)
            uid=e.submit(c,collect(c,'온디바이스'))
            e.pool.shutdown()
            p=json.loads(query('SELECT data FROM posts WHERE id=?',uid)[0]['data'])
            self.assertEqual(next(rows(p))[0],['img','p'][i])
            self.assertNotIn('##',p['body'])
            fragment=render(p,True,copy=True)
            self.assertNotIn('<h1>',fragment)
            self.assertIn('text-align:center',fragment)
            self.assertNotIn(p['title'],plain(p))
            self.assertEqual(fragment.count('data:image/png'),2)
