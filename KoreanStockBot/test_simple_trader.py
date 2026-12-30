import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from simple_trader import Desk, D, Notice, now_kst, recommend, target


class Fake:
    live = False
    price = 1100
    filled = 0
    fail = False

    def __init__(self):
        self.sent = []

    def get(self, path, params=None, account=False):
        now = now_kst()
        if path == 'market-calendar/KR':
            return dict(today=dict(date=now.date().isoformat(),integrated=dict(regularMarket=dict(
                startTime=(now-timedelta(hours=1)).isoformat(),
                singlePriceAuctionStartTime=(now+timedelta(hours=1)).isoformat()))))
        if path == 'holdings':
            return dict(items=[dict(symbol='000001',currency='KRW',quantity=self.filled,
                                   averagePurchasePrice='1000',lastPrice=self.price)] if self.filled else [])
        if path == 'buying-power':
            return dict(cashBuyingPower=5000)
        if path == 'sellable-quantity':
            return dict(sellableQuantity=self.filled)
        return [dict(symbol=s,currency='KRW',market='KOSPI' if int(s)<10 else 'KOSDAQ',
                     koreanMarketDetail=dict(liquidationTrading=False,krxTradingSuspended=False),
                     securityType='STOCK',isCommonShare=True,status='ACTIVE',
                     timestamp=now.isoformat(),lastPrice=self.price) for s in params['symbols'].split(',')]

    def orders(self):
        return []

    def place(self,p):
        assert self.live
        self.sent.append(p)
        if self.fail:
            raise TimeoutError
        return dict(clientOrderId=p['clientOrderId'],orderId=str(len(self.sent)))

    def detail(self,oid):
        p = self.sent[int(oid)-1]
        return dict(p,currency='KRW',execution=dict(filledQuantity=self.filled),
                    status='FILLED' if self.filled==int(p['quantity']) else 'PARTIAL_FILLED')


class Tests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/'orders.json'
        self.b = Fake()
        self.d = Desk(self.b,self.path)

    def buy(self,n=2):
        self.d.submit('000001','BUY',n,1100,None)

    def test_threshold(self):
        self.assertTrue(target(D('1000'),1100))
        self.assertFalse(target(D('1000.01'),1100))

    def test_screen(self):
        rows = [(str(i),str(i),'KOSPI' if i<10 else 'KOSDAQ',100,1000,1e12,1100) for i in range(20)]
        picks = recommend(self.b,rows)
        self.assertEqual(len(picks),10)
        self.assertEqual(sum(r[2]=='KOSDAQ' for r in picks),5)

    def test_partial_restart_sell(self):
        self.buy()
        self.b.filled = 1
        self.d = Desk(self.b,self.path)
        self.assertEqual(self.d.positions()[0]['000001'],1)
        with self.assertRaises(Notice):
            self.buy()
        self.b.filled = 2
        self.b.price = 1099
        with self.assertRaises(Notice):
            self.d.submit('000001','SELL',2,1100,D(1000))
        self.b.price = 1100
        self.d.submit('000001','SELL',2,1100,D(1000))
        self.assertEqual([p['side'] for p in self.b.sent],['BUY','SELL'])
        self.assertEqual(self.d.positions()[0]['000001'],0)

    def test_unknown(self):
        self.b.fail = True
        with self.assertRaises(Notice):
            self.buy()
        self.d = Desk(self.b,self.path)
        with self.assertRaises(Notice):
            self.buy()
        self.assertEqual(len(self.b.sent),1)
        self.assertFalse(self.b.live)

    def test_invalid(self):
        for n in (0,-1,6):
            with self.assertRaises(Notice):
                self.buy(n)
        self.assertFalse(self.b.sent)

    def test_permission_revoked(self):
        from threading import Event
        with self.assertRaises(Notice):
            self.d.submit('000001','BUY',2,1100,None,D('5'),Event())
        self.assertEqual(self.b.sent,[])
        self.assertEqual(self.d.store.data,[])

    def test_custom_goal(self):
        self.d.submit('000001','BUY',2,1050,None,D('5'),automatic=True)
        self.assertEqual(self.b.sent[0]['price'],'1050')
        self.b.filled = 2
        self.b.price = 1050
        with self.assertRaises(Notice):
            self.d.submit('000001','BUY',2,1050,None,D('5'),automatic=True)
        self.d.submit('000001','SELL',2,1050,D(1000),D('5'),automatic=True)
        self.assertEqual(self.b.sent[-1]['side'],'SELL')
