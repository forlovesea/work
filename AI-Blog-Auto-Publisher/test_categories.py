import test_app
from providers import *
import unittest
from unittest.mock import patch,MagicMock
from email.utils import format_datetime

class CategoryTests(unittest.TestCase):
    def setUp(self):
        init()
        self.c=dict(config(),demo=True,priority='',exclude='',hours=1,rss='')
    def test_all_categories(self):
        seen=set()
        self.assertEqual(len(TOPICS),12)
        for category in TOPICS:
            c=dict(self.c,category=category)
            items=analyze(collect(c),c)
            self.assertEqual(len(items),12)
            self.assertEqual({n['category'] for n in items},{category})
            seen.update(n['title'] for n in items)
        self.assertEqual(len(seen),144)
    def test_keyword(self):
        self.assertEqual(len(collect(dict(self.c,category='경제'),'금리')),1)
        self.assertEqual(collect(dict(self.c,category='스포츠'),'금리'),[])
    @patch('providers.secret',return_value='mock')
    @patch('providers.request')
    def test_topup(self,request,key):
        def response(c,url,params,headers):
            r=MagicMock()
            ids=range(4) if '경제' in params['query'] else range(3,12)
            r.json.return_value={'items':[dict(title=f"산업 소식 {i}",link=f"https://example.org/{i}",pubDate=format_datetime(now())) for i in ids]}
            return r
        request.side_effect=response
        items=collect(dict(self.c,demo=False,category='경제'),'산업')
        self.assertEqual(len(items),12)
        self.assertEqual([call.kwargs['params']['query'] for call in request.call_args_list],['경제 산업','금융 산업'])
    @patch('providers.secret',return_value='')
    @patch('providers.request')
    def test_rss_filter(self,request,key):
        request.return_value.content=('<rss><channel>'+''.join(f'<item><title>{t}</title><link>https://example.org/{i}</link><pubDate>{format_datetime(now())}</pubDate></item>' for i,t in enumerate(['야구 소식','금리 소식']))+'</channel></rss>').encode()
        items=collect(dict(self.c,demo=False,category='스포츠',rss='https://example.org/news'),'소식')
        self.assertEqual([x['title'] for x in items],['야구 소식'])
