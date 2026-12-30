"""Domestic value screen and approval-only limit orders."""
import contextlib
import io
import os
import uuid
import sys
import time
from threading import Event
from app_version import VERSION
from decimal import Decimal as D
from broker import TossBroker
from live import ROOT, Store, LiveBot, SafetyStop, integer, now_kst, stamp, process_lock
from credentials import load_credentials, save_credentials

DATA = (ROOT / 'Release' if (ROOT / 'Release/runtime/credentials.dpapi').exists() else ROOT) / 'runtime'
KEY = DATA / 'credentials.dpapi'


class Notice(Exception):
    pass


def cash_buying_power(broker):
    data = broker.get('buying-power', {'currency': 'KRW'}, account=True)
    amount = str(data.get('cashBuyingPower', ''))
    if data.get('currency') != 'KRW' or not amount.isascii() or not amount.isdigit():
        raise Notice('원화 매수가능금액을 확인할 수 없습니다.')
    return int(amount)


def brokerage_accounts(records):
    choices = {}
    for item in records:
        if item.get('accountType') != 'BROKERAGE':
            continue
        seq = str(item.get('accountSeq', ''))
        if not seq.isascii() or not seq.isdigit() or seq in choices:
            raise Notice('위탁계좌 목록을 확인할 수 없습니다. 다시 조회하세요.')
        number = str(item.get('accountNo') or '').replace('-', '')
        suffix = ' • 끝자리 ' + number[-4:] if len(number) > 4 else ''
        choices[seq] = '위탁계좌 ' + seq + suffix
    if not choices:
        raise Notice('조회된 위탁계좌가 없습니다. 토스증권 설정을 확인하세요.')
    return choices


def preferred_account(choices, saved):
    if saved in choices:
        return saved
    if not saved and len(choices) == 1:
        return next(iter(choices))
    return None


def universe(b):
    day = b.get('market-calendar/KR', {'date': now_kst().date().isoformat()})['previousBusinessDay']['date']
    rows = []
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        from pykrx import stock
        for market in ('KOSPI', 'KOSDAQ'):
            b.checkpoint()
            sectors = stock.get_market_sector_classifications(day, market)
            b.checkpoint()
            fundamentals = stock.get_market_fundamental_by_ticker(day.replace('-', ''), market)
            before = len(rows)
            for symbol, r in sectors.join(fundamentals, how='inner').iterrows():
                cap, eps, bps = map(float, (r['시가총액'], r['EPS'], r['BPS']))
                if cap >= 100_000_000_000 and eps > 0 and bps > 0 and r['종가'] > 0:
                    rows.append((symbol, r['종목명'], market, eps, bps, cap, float(r['종가'])))
            if len(rows) == before:
                raise Notice(market + ' 재무자료가 없습니다. KRX 로그인을 확인하세요.')
    return day, sorted(rows, key=lambda r: -r[5])


def rank(rows, prices):
    result = []
    for s, name, market, eps, bps, cap, close in rows:
        p = prices.get(s, close)
        pe, pb = p / eps, p / bps
        if 2 <= pe <= 25 and 0.2 <= pb <= 3:
            score = 4 / pe + 0.3 / pb + min(eps / bps, 0.3)
            result.append((score, (s, name, market, p, pe, pb)))
    return [r for _, r in sorted(result, reverse=True)]


def recommend(b, rows):
    prices = {}
    # Reprice the leading candidates and take five eligible shares per exchange.
    for market in ('KOSPI', 'KOSDAQ'):
        pool = [r[0] for r in rank(rows, {}) if r[2] == market][:60]
        if not pool:
            continue
        params = {'symbols': ','.join(pool)}
        valid = set()
        for stock in b.get('stocks', params):
            try:
                LiveBot.check_stock(None, stock)
            except SafetyStop:
                continue
            if stock['market'] == market:
                valid.add(stock['symbol'])
        for q in b.get('prices', params):
            if q['symbol'] in valid and q['currency'] == 'KRW' and integer(q['lastPrice']) > 0:
                prices[q['symbol']] = integer(q['lastPrice'])
    ranked = rank([r for r in rows if r[0] in prices], prices)
    chosen = [r for m in ('KOSPI', 'KOSDAQ') for r in [x for x in ranked if x[2] == m][:5]]
    return (chosen + [r for r in ranked if r not in chosen])[:10]


def target(avg, price, goal=D(10)):
    return avg > 0 and price * 100 >= avg * (100 + goal)


def parse_goal(value):
    goal = D(value)
    if not goal.is_finite() or not D('0.01') <= goal <= 1000 or goal != goal.quantize(D('0.01')):
        raise ValueError()
    return goal


def in_session(today, now):
    session = (today.get('integrated') or {}).get('regularMarket')
    return bool(session and today['date'] == now.date().isoformat()
                and stamp(session['startTime']) <= now < stamp(session['singlePriceAuctionStartTime']))


class Desk:
    def __init__(self, broker, path):
        self.b = broker
        self.store = Store(path)
        if self.store.data is None:
            self.store.data = []

    def positions(self):
        qty, pending = {}, {}
        for rec in self.store.data:
            p = rec['payload']
            s = p['symbol']
            if not rec.get('done'):
                if not rec.get('id'):
                    pending[s] = '접수 불명 • 토스 확인'
                else:
                    order = self.b.detail(rec['id'])
                    LiveBot.verify_order(None, rec, order)
                    n = integer(order['execution']['filledQuantity'])
                    if not rec.get('filled', 0) <= n <= integer(p['quantity']):
                        raise Notice('체결 수량 불일치 • 토스 확인')
                    rec.update(filled=n, done=order['status'] in ('FILLED','CANCELED','REJECTED')
                               or (order['status']=='PARTIAL_FILLED' and bool(order.get('canceledAt'))))
                    self.store.save()
                    if not rec['done']:
                        pending[s] = '주문 진행 중'
            qty[s] = qty.get(s, 0) + rec.get('filled', 0) * (1 if p['side']=='BUY' else -1)
        held = {h['symbol']: h for h in self.b.get('holdings', account=True)['items']
                if h['currency']=='KRW' and D(str(h['quantity'])) > 0}
        return qty, pending, held

    def submit(self, s, side, n, price, avg, goal=D(10), permit=None, automatic=False):
        b = self.b
        if side not in ('BUY','SELL') or n <= 0 or price <= 0:
            raise Notice('주문 내용을 확인하세요.')
        goal = parse_goal(goal)
        qty, pending, held = self.positions()
        h = held.get(s)
        owned = integer(h['quantity']) if h else 0
        if s in pending or owned != qty.get(s, 0) or any(o['symbol']==s for o in b.orders()):
            raise Notice('미체결 주문 또는 다른 거래의 보유 수량이 있습니다. 토스에서 확인하세요.')
        stock, = b.get('stocks', {'symbols':s})
        LiveBot.check_stock(None, stock)
        if stock['symbol'] != s:
            raise Notice('종목 코드 불일치')
        if automatic and side == 'BUY' and owned:
            raise Notice('자동 매도 예약은 신규 매수만 가능합니다. 기존 보유 종목은 매도 조건을 직접 설정하세요.')
        if side == 'SELL':
            available = integer(b.get('sellable-quantity', {'symbol':s}, account=True)['sellableQuantity'])
            if n != owned or n > available or D(str(h['averagePurchasePrice'])) != avg or not target(avg, price, goal):
                raise Notice('보유 수량 또는 매도 조건이 변경되었습니다.')
        elif D(str(b.get('buying-power', {'currency':'KRW'}, account=True)['cashBuyingPower'])) < price*n:
            raise Notice('매수 가능 금액이 부족합니다.')
        day = now_kst().date().isoformat()
        today = b.get('market-calendar/KR', {'date':day})['today']
        q, = b.get('prices', {'symbols':s})
        now = now_kst()
        if not in_session(today, now):
            raise Notice('정규장 연속매매 시간에만 주문할 수 있습니다.')
        if q['symbol'] != s or q['currency'] != 'KRW' or not 0 <= (now-stamp(q['timestamp'])).total_seconds() <= 30:
            raise Notice('최신 시세를 확인할 수 없습니다.')
        last = integer(q['lastPrice'])
        if last <= 0 or (side=='SELL' and not target(avg, last, goal)) or (side=='SELL' and abs(last-price)*100 > price) or (side=='BUY' and price > last*1.01):
            raise Notice('시세가 변했습니다. 새 가격을 확인하세요.')
        payload = dict(symbol=s, side=side, quantity=str(n), price=str(price), orderType='LIMIT',
                       timeInForce='DAY', clientOrderId=str(uuid.uuid4()))
        if permit is not None and not permit.is_set():
            raise Notice('거래 허용이 해제되어 주문을 중단했습니다.')
        rec = dict(payload=payload, goal=str(goal))
        self.store.data.append(rec)
        self.store.save()
        try:
            b.live = True
            result = b.place(payload)
            if result['clientOrderId'] != payload['clientOrderId'] or not result['orderId']:
                raise ValueError()
            rec['id'] = result['orderId']
            self.store.save()
        except Exception:
            raise Notice('접수 결과 불명 • 재주문하지 말고 토스 주문 내역을 확인하세요.') from None
        finally:
            b.live = False

import tkinter as tk
from tkinter import ttk, messagebox
from concurrent.futures import ThreadPoolExecutor


class Window:
    def __init__(self, root, keys):
        self.root = root
        self.keys = keys
        self.cash_pending = False
        self.pool = ThreadPoolExecutor(1)
        self.closing = Event()
        self.order_pending = False
        self.exit_note = ''
        self.open_market = False
        self.busy = False
        self.desk = None
        self.today = {}
        self.rows = []
        self.alerted = set()
        self.positions = {}
        self.armed = {}
        self.permits = {side: Event() for side in ('BUY','SELL')}
        self.next_screen = 0
        self.cached = []
        root.title(f'KoreanStockBot v{VERSION}  |  국내주식 추천과 수익 관리')
        icon = getattr(sys, '_MEIPASS', ROOT)
        from pathlib import Path
        root.iconbitmap(str(Path(icon) / 'assets' / 'stock_chart.ico'))
        root.geometry('980x740')
        root.minsize(820, 690)
        root.configure(bg='#f2f5fa')
        style = ttk.Style()
        style.theme_use('clam')
        style.configure('Treeview', rowheight=23, font=('맑은 고딕', 10), background='white')
        style.configure('Treeview.Heading', font=('맑은 고딕', 10, 'bold'))
        style.map('Treeview', background=[('selected','#1858b8')])
        def bar():
            f = tk.Frame(root, bg='#f2f5fa')
            f.pack(fill='x', padx=22, pady=4)
            return f
        def label(f, text, size=10):
            w = tk.Label(f, text=text, bg='#f2f5fa', fg='#173256', font=('맑은 고딕',size,'bold'))
            w.pack(side='left')
            return w
        def button(f, text, fn):
            w = tk.Button(f, text=text, command=fn, bg='#1554b4', fg='white', relief='flat',
                          padx=16, pady=6, font=('맑은 고딕',10,'bold'))
            w.pack(side='right', padx=4)
            return w
        def table(headers, height):
            f = bar()
            t = ttk.Treeview(f, columns=headers, show='headings', height=height, selectmode='browse')
            for col in headers:
                t.heading(col, text=col)
                t.column(col, width=165 if col in ('기업명','상태') else 95, anchor='center')
            scroll = ttk.Scrollbar(f, command=t.yview)
            t.configure(yscrollcommand=scroll.set)
            scroll.pack(side='right', fill='y')
            t.pack(fill='x', expand=True)
            return t
        f = bar()
        self.title = label(f, '국내주식   /   실거래', 16)
        button(f, '토스증권 설정', self.settings)
        self.recommend_button = button(f, '추천종목', lambda:self.refresh(True))
        self.cash_button = button(f, '예수금', self.show_cash)
        self.connect_button = button(f, '연결', self.start_connection)
        self.recommend_button.config(state='disabled')
        self.cash_button.config(state='disabled')
        f = bar()
        label(f, '토스증권    ')
        self.buy_enabled = tk.BooleanVar()
        self.sell_enabled = tk.BooleanVar()
        self.auto = tk.BooleanVar()
        for text, var in [('매수 허용', self.buy_enabled), ('매도 허용', self.sell_enabled),
                          ('신규 매수 시 목표가 도달하면 확인 없이 전량 매도', self.auto)]:
            tk.Checkbutton(f, text=text, variable=var, command=self.permissions,
                           bg='#f2f5fa', font=('맑은 고딕',10)).pack(side='left')
        self.info = label(bar(), '코스피 · 코스닥   |   시가총액 1,000억 이상 · 흑자 · 저평가 순위')
        self.top = table(('코드','기업명','시장','현재가','PER','PBR'), 10)
        f = bar()
        label(f, '매수 수량  ')
        self.amount = ttk.Entry(f, width=10)
        self.amount.pack(side='left')
        label(f,' 주      매수 지정가  ')
        self.limit_value = tk.StringVar(master=root)
        self.limit_edited = False
        self.limit_value.trace_add('write', self.mark_limit_edited)
        self.limit = ttk.Entry(f,width=12,textvariable=self.limit_value)
        self.limit.pack(side='left')
        label(f,' 원 (기본값: 현재가)     목표 수익률  ')
        self.goal = ttk.Entry(f,width=7)
        self.goal.insert(0,'10')
        self.goal.pack(side='left')
        label(f,' %')
        self.top.bind('<<TreeviewSelect>>', self.select_stock)
        self.selected = None
        button(f,'매수하기',self.buy)
        f = bar()
        label(f,'내 매수 종목    •    평가손익 및 수익률', 13)
        button(f,'목표 도달 매도',self.sell)
        button(f,'매도 조건 설정',self.configure_sell)
        self.bottom = table(('기업명','수량','평균단가','현재가','평가손익','수익률','목표','상태'), 5)
        f = bar()
        label(f,'수수료·세금 제외  |  당일 지정가 주문  |  창을 닫으면 감시 종료')
        self.cash_label = label(f, '')
        self.status = label(bar(),'미연결 • 연결 버튼을 누르면 설정 확인과 계좌·시세 조회를 시작합니다.')
        root.protocol('WM_DELETE_WINDOW', self.close)
        root.after(5000, self.tick)

    def mark_limit_edited(self, *_):
        self.limit_edited = True

    def select_stock(self, event=None):
        selection = self.top.selection()
        symbol = selection[0] if selection else None
        if symbol == self.selected and self.limit_edited:
            return
        self.selected = symbol
        price = self.top.set(symbol, '현재가') if symbol else ''
        if self.limit_value.get() != price:
            self.limit_value.set(price)
        self.limit_edited = False

    def permissions(self):
        for side, var in [('BUY', self.buy_enabled), ('SELL', self.sell_enabled)]:
            permit = self.permits[side]
            if var.get():
                permit.set()
            else:
                permit.clear()
                self.permits[side] = Event()
        if not self.sell_enabled.get():
            self.auto.set(False)
            self.armed.clear()
            self.alerted.clear()
        self.status.config(text='매도 허용 해제 시 모든 자동 매도 예약 해제 • 이미 접수된 주문은 토스에서 취소')

    def configure_sell(self):
        if self.busy:
            return
        selection = self.bottom.selection()
        if not selection or selection[0] not in self.managed:
            return messagebox.showinfo('매도 조건','체결된 보유 종목을 선택하세요.')
        s = selection[0]
        name, n, avg = self.managed[s]
        from tkinter import simpledialog
        self.busy = True
        try:
            value = simpledialog.askstring('매도 조건',f'{name} {n}주 목표 수익률 (%)',initialvalue=str(self.goals[s]))
            if value is None:
                return
            goal = parse_goal(value)
            auto = self.sell_enabled.get() and messagebox.askyesno('자동 매도 사전 승인',
                f'토스 계좌 순번 {self.desk.b.account} • {name} ({s}) {n}주\n평균가 {avg:,}원 대비 +{goal}% 이상일 때\n'
                '현재가 지정가로 전량 매도할까요?\n예 • 이번 실행 중 추가 확인 없이 1회 주문\n아니요 • 목표 도달 시 다시 확인',default='no')
            rec = self.latest[s]
            rec['goal'] = str(goal)
            self.desk.store.save()
            self.armed.pop(s,None)
            if auto:
                self.armed[s] = (n, goal, avg)
            self.alerted.discard(s)
        except (ValueError, ArithmeticError):
            return messagebox.showinfo('수익률','0.01~1000 사이 숫자를 소수 둘째 자리까지 입력하세요.')
        finally:
            self.busy = False
        self.refresh()

    def close(self):
        if self.closing.is_set():
            return
        self.closing.set()
        for permit in self.permits.values():
            permit.clear()
        self.armed.clear()
        cash = getattr(self, 'cash_popup', None)
        if cash and cash.winfo_exists():
            cash.destroy()
        if not self.busy:
            self.pool.shutdown(wait=False, cancel_futures=True)
            self.root.destroy()
            return
        win = tk.Toplevel(self.root)
        win.title('프로그램 종료')
        win.transient(self.root)
        win.resizable(False, False)
        win.protocol('WM_DELETE_WINDOW', win.lift)
        win.grab_set()
        body = ttk.Frame(win, padding=24)
        body.pack()
        ttk.Label(body, text='종료 중입니다. 잠시만 기다려 주세요.',
                  font=('맑은 고딕', 13, 'bold')).pack(anchor='w')
        detail = ttk.Label(body)
        detail.pack(anchor='w', pady=12)
        bar = ttk.Progressbar(body, mode='indeterminate', length=390)
        bar.pack(fill='x')
        bar.start(15)
        started = time.monotonic()
        def wait_for_exit():
            if self.busy:
                stage = '주문 처리 및 기록 저장 대기' if self.order_pending else '진행 중인 조회 정리'
                detail.config(text=f'{stage}  •  {int(time.monotonic()-started)}초 경과  •  완료 후 자동 종료')
                win.after(200, wait_for_exit)
                return
            bar.stop()
            self.pool.shutdown(wait=False, cancel_futures=True)
            if self.exit_note:
                detail.config(text=self.exit_note + '\n5초 후 자동 종료합니다.')
                win.after(5000, self.root.destroy)
            else:
                self.root.destroy()
        wait_for_exit()

    def show_cash(self):
        previous = getattr(self, 'cash_popup', None)
        if previous and previous.winfo_exists() and getattr(previous, 'complete', False):
            previous.destroy()
        if previous and previous.winfo_exists():
            previous.deiconify()
            previous.lift()
            return
        win = self.cash_popup = tk.Toplevel(self.root)
        win.title('예수금 • 원화 현금 매수가능금액')
        win.transient(self.root)
        win.resizable(False, False)
        body = ttk.Frame(win, padding=22)
        body.pack()
        stage = ttk.Label(body, font=('맑은 고딕', 13, 'bold'))
        stage.pack(anchor='w')
        detail = ttk.Label(body)
        detail.pack(anchor='w', pady=8)
        bar = ttk.Progressbar(body, mode='indeterminate', length=410)
        bar.pack(fill='x')
        bar.start(15)
        ttk.Label(body, text='매수가능금액은 예수금과 다를 수 있습니다. 예수금은 토스증권 앱에서 확인하세요.').pack(pady=14)
        close = ttk.Button(body, text='닫기', command=win.destroy)
        close.pack(side='right')
        started = time.monotonic()
        query_start = None
        original = self.desk
        querying = finished = False

        def finish(title, note):
            nonlocal finished
            finished = True
            if not win.winfo_exists():
                return
            bar.stop()
            win.complete = True
            bar.pack_forget()
            stage.config(text=title)
            detail.config(text=note)

        def update():
            nonlocal querying, query_start
            if finished:
                return
            elapsed = int(time.monotonic() - started)
            if original is not None and self.desk is not original:
                finish('계좌가 변경되었습니다', '연결된 계좌를 확인하고 다시 조회하세요.')
                return
            if querying:
                auth = self.desk.b.operation == 'AUTH'
                stage.config(text='토스증권 인증 중…' if auth else '원화 현금 매수가능금액 조회 중…')
                detail.config(text=f'계좌 순번 {self.desk.b.account}  •  조회 {int(time.monotonic()-query_start)} / 25초  •  총 {elapsed}초 경과')
            elif elapsed >= 120:
                finish('대기 시간 초과', '기존 작업은 계속됩니다. 작업 완료 후 다시 조회하세요.')
                return
            elif self.busy or self.root.grab_current() is not None:
                stage.config(text='작업이 끝나면 자동으로 조회합니다')
                detail.config(text=f'{self.status.cget("text")[:32]}  •  대기 {elapsed} / 120초')
            elif not self.desk:
                finish('연결된 계좌가 없습니다', '토스증권 설정에서 계좌를 연결한 후 다시 조회하세요.')
                return
            else:
                querying = True
                query_start = time.monotonic()
                broker = self.desk.b
                def query():
                    old = broker.deadline
                    try:
                        broker.deadline = query_start + 25
                        return cash_buying_power(broker)
                    except Exception:
                        return None
                    finally:
                        broker.deadline = old
                def show(amount):
                    self.show_cash_summary(amount)
                    if amount is None:
                        finish('조회 실패', '계좌 연결과 네트워크 상태를 확인한 후 다시 조회하세요.')
                    else:
                        finish(f'원화 현금 매수가능금액  {amount:,}원',
                               f'계좌 순번 {broker.account}  •  {now_kst():%H:%M:%S} 기준  •  총 {int(time.monotonic()-started)}초 소요')
                stage.config(text='원화 현금 매수가능금액 조회 중…')
                detail.config(text=f'계좌 순번 {broker.account}  •  응답 대기 중')
                self.run(query, show)
            if not finished:
                win.after(200, update)
        update()

    def show_cash_summary(self, amount):
        result = '조회 실패' if amount is None else f'{amount:,}원'
        self.cash_label.config(text=f'    현금 매수가능 {result} ({now_kst():%H:%M:%S})')

    def read_settings(self):
        if self.keys is None:
            try:
                keys = load_credentials(KEY)
            except Exception:
                self.status.config(text='저장된 인증정보를 읽을 수 없습니다. Windows 사용자 계정을 확인하세요.')
                return False
            for k in ('TOSS_CLIENT_ID','TOSS_CLIENT_SECRET','TOSS_ACCOUNT_SEQ','KRX_ID','KRX_PW'):
                if keys.get(k):
                    os.environ[k] = keys[k]
                elif os.getenv(k):
                    keys[k] = os.environ[k]
            self.keys = keys
        return True

    def start_connection(self):
        if self.busy or self.desk or self.closing.is_set() or not self.read_settings():
            return
        if not all(self.keys.get(k, '').strip() for k in ('TOSS_CLIENT_ID','TOSS_CLIENT_SECRET','KRX_ID','KRX_PW')):
            self.status.config(text='토스증권과 KRX 정보를 저장한 후 연결을 눌러 주세요.')
            self.settings()
            return
        self.status.config(text='설정 확인 완료 • 토스증권 인증 및 계좌 조회 중…')
        def discover():
            broker = TossBroker()
            broker.stop_requested = self.closing.is_set
            return broker, brokerage_accounts(broker.get('accounts'))
        self.run(discover, lambda result: self.connect(result, True))

    def settings(self):
        if self.busy or self.closing.is_set() or not self.read_settings():
            return
        win = tk.Toplevel(self.root)
        win.title('연결 설정 • Windows 사용자 암호화 저장')
        win.grab_set()
        fields = {}
        for key, title in [('TOSS_CLIENT_ID','토스 Client ID'),('TOSS_CLIENT_SECRET','토스 Client Secret'),
                           ('KRX_ID','KRX 아이디'),('KRX_PW','KRX 비밀번호')]:
            f = ttk.Frame(win, padding=8)
            f.pack(fill='x')
            ttk.Label(f,text=title,width=30).pack(side='left')
            e = ttk.Entry(f,width=36, show='*')
            e.insert(0,self.keys.get(key,''))
            e.pack(side='right')
            fields[key] = e
        reset = tk.BooleanVar(master=win)
        ttk.Checkbutton(win, text='연결할 때 계좌 다시 선택', variable=reset).pack(pady=5)
        def save():
            if self.busy:
                return
            values = dict(self.keys, **{k:e.get().strip() for k,e in fields.items()})
            if reset.get() or values['TOSS_CLIENT_ID'] != self.keys.get('TOSS_CLIENT_ID'):
                values.pop('TOSS_ACCOUNT_SEQ', None)
            save_credentials(values,KEY)
            self.keys = values
            for k in fields:
                os.environ[k] = values[k]
            self.desk = None
            self.rows = []
            self.cached = []
            self.today = {}
            self.buy_enabled.set(False)
            self.sell_enabled.set(False)
            self.permissions()
            self.display_empty()
            win.destroy()
            self.cash_label.config(text='')
            self.connect_button.config(text='연결', state='normal')
            self.recommend_button.config(state='disabled')
            self.cash_button.config(state='disabled')
            self.status.config(text='설정 저장 완료 • 연결 버튼을 눌러 주세요.')
        ttk.Button(win,text='설정 저장',command=save).pack(pady=12)

    def display_empty(self):
        self.open_market = False
        self.positions.clear()
        self.top.delete(*self.top.get_children())
        self.select_stock()
        self.bottom.delete(*self.bottom.get_children())
        self.title.config(text='국내주식   /   실거래')

    def tick(self):
        if self.closing.is_set():
            return
        if not self.busy and self.desk and self.root.grab_current() is None:
            self.refresh()
        self.root.after(5000,self.tick)

    def run(self, task, done, *, order=False):
        if self.closing.is_set():
            return
        self.order_pending = order
        self.busy = True
        future = self.pool.submit(task)
        def poll():
            if not future.done():
                self.root.after(100,poll)
                return
            self.busy = False
            self.order_pending = False
            if self.closing.is_set():
                if order:
                    self.exit_note = ('주문 결과를 확인하세요. 재주문 전 토스 주문 내역을 확인해 주세요.'
                                      if future.exception() else '주문 접수 완료 • 체결 여부는 토스에서 확인하세요.')
                return
            try:
                result = future.result()
            except Exception as exc:
                self.open_market = False
                self.positions.clear()
                self.status.config(text=str(exc) if isinstance(exc,Notice) else '연결 실패 • 토스 키 및 네트워크 확인 ('+type(exc).__name__+')')
                return
            done(result)
        poll()

    def connect(self, result, force):
        broker, choices = result
        saved = self.keys.get('TOSS_ACCOUNT_SEQ')
        def activate(seq):
            try:
                broker.account = seq
                desk = Desk(broker, DATA / ('simple-'+seq+'.json'))
                if seq != saved:
                    stored = load_credentials(KEY)
                    stored['TOSS_ACCOUNT_SEQ'] = seq
                    save_credentials(stored, KEY)
            except Exception:
                self.status.config(text='계좌 기록 또는 암호화 저장 실패 • 연결을 중단했습니다.')
                return
            self.keys['TOSS_ACCOUNT_SEQ'] = seq
            self.desk = desk
            self.cash_pending = True
            self.connect_button.config(text='계좌 연결됨', state='disabled')
            self.recommend_button.config(state='normal')
            self.cash_button.config(state='normal')
            self.refresh(force)

        selected = preferred_account(choices, saved)
        if selected:
            activate(selected)
            return
        self.status.config(text='거래할 위탁계좌를 선택하세요.')
        win = tk.Toplevel(self.root)
        win.title('위탁계좌 선택')
        win.transient(self.root)
        win.grab_set()
        prompt = '이전 계좌가 조회되지 않습니다. 계좌를 확인하세요.' if saved else '거래할 계좌를 선택하세요.'
        ttk.Label(win, text=prompt).pack(padx=20, pady=12)
        box = ttk.Combobox(win, state='readonly', values=list(choices.values()), width=38)
        box.pack(padx=20)
        def confirm():
            index = box.current()
            if index >= 0:
                win.destroy()
                activate(list(choices)[index])
        def cancel():
            win.destroy()
            self.status.config(text='계좌 선택 취소 • 연결을 누르면 다시 조회합니다.')
        win.protocol('WM_DELETE_WINDOW', cancel)
        ttk.Button(win, text='선택 저장 후 연결', command=confirm).pack(pady=12)
        ttk.Button(win, text='취소', command=cancel).pack(pady=(0,12))

    def fetch(self, force):
        b = self.desk.b
        qty, pending, held = self.desk.positions()
        picks, warning = [], ''
        try:
            if force or not self.rows or self.date != now_kst().date():
                self.day, self.rows = universe(b)
                self.date = now_kst().date()
            if force or time.monotonic() >= self.next_screen:
                self.cached = recommend(b,self.rows)
                self.next_screen = time.monotonic() + 30
            picks = self.cached
            if len(picks)<10:
                warning = f'조건 충족 {len(picks)}개 • 시세 확인 필요'
        except Exception as err:
            warning = '추천 조회 실패 • KRX 로그인 및 시세 확인 ('+type(err).__name__+')'
        now = now_kst()
        if self.today.get('date') != now.date().isoformat():
            self.today = b.get('market-calendar/KR', {'date':now.date().isoformat()})['today']
        return qty,pending,held,picks,warning,in_session(self.today, now)

    def refresh(self, force=False):
        if self.busy or not self.desk or self.closing.is_set():
            return
        if self.cash_pending:
            self.cash_pending = False
            self.status.config(text='계좌 연결 완료 • 원화 현금 매수가능금액 조회 중…')
            def query():
                try:
                    return cash_buying_power(self.desk.b)
                except Exception:
                    return None
            def received(amount):
                self.show_cash_summary(amount)
                self.refresh(force)
            self.run(query, received)
            return
        self.status.config(text='잔고와 시세 조회 중…')
        self.run(lambda:self.fetch(force), self.display)

    def display(self, result):
        qty,pending,held,picks,warning,self.open_market = result
        self.title.config(text='국내주식   /   실거래   •   계좌 순번 '+self.desk.b.account)
        self.info.config(text=f"재무 기준 {getattr(self,'day','—')}    |    시가총액 1,000억 이상 · 흑자 · PER 2~25 · PBR 0.2~3")
        def fill(tree, rows):
            selected = tree.selection()
            tree.delete(*tree.get_children())
            for s, data in rows:
                tree.insert('', 'end', iid=s, values=data)
            if selected and tree.exists(selected[0]):
                tree.selection_set(selected[0])
        fill(self.top,[(s,(s,name,m,f'{p:,.0f}',f'{pe:.2f}',f'{pb:.2f}')) for s,name,m,p,pe,pb in picks])
        self.picks = {r[0]:r for r in picks}
        self.select_stock()
        lines = []
        self.managed = {}
        self.latest = {r['payload']['symbol']:r for r in self.desk.store.data
                       if r['payload']['side']=='BUY' and r.get('filled',0)}
        self.goals = {s:D(r.get('goal','10')) for s,r in self.latest.items()}
        for s in list(self.armed):
            if not qty.get(s) and s not in pending:
                self.armed.pop(s)
        
        self.positions = {}
        for s,n in qty.items():
            if not n and s not in pending:
                continue
            h = held.get(s,{})
            avg = D(str(h.get('averagePurchasePrice') or 0))
            price = integer(h.get('lastPrice') or 0)
            name = h.get('name',s)
            state = pending.get(s)
            if not state and (n!=integer(h.get('quantity',0)) or not avg or not price):
                state = '잔고 확인 필요'
            goal = self.goals.get(s,D(10))
            if not state:
                self.managed[s] = (name,n,avg)
                if s in self.armed and self.armed[s] not in ((n,goal,None),(n,goal,avg)):
                    self.armed.pop(s)
            if not state and not self.open_market:
                state = '장외'
            if not state and target(avg,price,goal):
                self.positions[s] = (name,n,price,avg)
                state = '매도 가능'
            lines.append((s,(name,n,f'{avg:,.2f}',f'{price:,}',f'{(price-avg)*n:+,.0f}' if avg and price else '—',
                             f'{price/avg-1:+.2%}' if avg and price else '—',f'{goal}%',state or ('자동 매도 예약' if s in self.armed else '감시 중'))))
        fill(self.bottom,lines)
        self.status.config(text=now_kst().strftime('%H:%M:%S 조회   ')+(warning or '잔고 5초 · 추천 30초 간격 조회 시도 • 장외에는 최근 시세 표시'))
        self.alerted.intersection_update(self.positions)
        if not self.sell_enabled.get():
            return
        for s in self.positions:
            if s in self.armed:
                self.armed.pop(s)
                self.alerted.add(s)
                self.send(s,'SELL',*self.positions[s],self.goals[s],True)
                return
        for s in self.positions:
            if s not in self.alerted:
                self.alerted.add(s)
                if self.confirm(s,'SELL',*self.positions[s]):
                    self.alerted.discard(s)
                    break

    def buy(self):
        if self.busy:
            return
        try:
            if not getattr(self,'open_market',False):
                return messagebox.showinfo('매수','정규장 연속매매 시간에 시세 조회 후 주문하세요.')
            s, = self.top.selection()
            n = int(self.amount.get())
            goal = parse_goal(self.goal.get())
            limit = int(self.limit.get().replace(',','').strip() or 0)
            if (self.limit.get().strip() and limit <= 0) or n<=0:
                raise ValueError()
        except (ValueError, ArithmeticError):
            return messagebox.showinfo('매수','종목, 수량, 지정가와 목표 수익률(0.01~1000%)을 확인하세요.')
        _,name,_,price,*_ = self.picks[s]
        self.confirm(s,'BUY',name,n,limit or price,None,goal)

    def sell(self):
        if self.busy:
            return
        selected = self.bottom.selection()
        if not selected or selected[0] not in self.positions:
            return messagebox.showinfo('매도','목표 수익률에 도달한 종목을 선택하세요.')
        self.confirm(selected[0],'SELL',*self.positions[selected[0]])

    def confirm(self,s,side,name,n,price,avg,goal=None):
        if not self.permits[side].is_set():
            return messagebox.showinfo('거래 설정','먼저 매수 또는 매도 허용에 체크하세요.')
        goal = goal if goal is not None else self.goals[s]
        automatic = side=='BUY' and self.auto.get() and self.sell_enabled.get()
        action = '매수' if side=='BUY' else '전량 매도'
        note = f'수익률 {price/avg-1:+.2%} (세전)\n' if avg else ''
        if side=='BUY':
            note = f'목표 +{goal}% (세전) • ' + ('이번 실행 중 도달 시 추가 확인 없이 전량 지정가 매도 1회' if automatic else '도달 시 매도 확인 (매도 허용 필요)') + '\n'
        self.busy = True
        ok = messagebox.askyesno('실제 '+action, f'{name} ({s})  •  계좌 순번 {self.desk.b.account}\n{note}'
            f'{n:,}주 × 지정가 {price:,}원 = {n*price:,}원\n\n{action} 주문을 보낼까요?',default='no')
        self.busy = False
        if ok:
            if side == 'SELL':
                self.armed.pop(s,None)
            self.send(s,side,name,n,price,avg,goal,automatic)
        return ok

    def send(self,s,side,name,n,price,avg,goal,automatic):
        permit = self.permits[side]
        sell_permit = self.permits['SELL']
        self.status.config(text=f'{name} 주문 조건 확인 중…')
        def accepted(_):
            self.armed.pop(s,None)
            if side=='BUY' and automatic and sell_permit.is_set():
                self.armed[s] = (n,goal,None)
            self.status.config(text=f'{name} 주문 접수 • 체결 확인 중')
            self.refresh()
        self.run(lambda:self.desk.submit(s,side,n,price,avg,goal,permit,automatic),accepted,order=True)


@contextlib.contextmanager
def single_window():
    if os.name != 'nt':
        yield lambda: False
        return
    import ctypes
    from ctypes import wintypes
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    create = kernel.CreateEventW
    create.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR]
    create.restype = wintypes.HANDLE
    kernel.SetEvent.argtypes = kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    # Keep the auto-reset event alive until the primary window closes.
    ctypes.set_last_error(0)
    handle = create(None, False, False, r'Local\KoreanStockBotStock.ShowWindow')
    error = ctypes.get_last_error()
    if not handle:
        raise ctypes.WinError(error)
    try:
        if error == 183:  # ERROR_ALREADY_EXISTS
            if not kernel.SetEvent(handle):
                raise ctypes.WinError(ctypes.get_last_error())
            yield None
        else:
            yield lambda: kernel.WaitForSingleObject(handle, 0) == 0
    finally:
        kernel.CloseHandle(handle)


def watch_activation(root, requested):
    if requested():
        root.deiconify()
        root.lift()
        target = root.grab_current() or root
        target.winfo_toplevel().lift()
        target.focus_force()
    root.after(200, watch_activation, root, requested)


def main():
    if sys.argv[1:] == ['--offline-check']:
        run_window(None)
        return
    with single_window() as requested:
        if requested is not None:
            run_window(requested)


def run_window(requested):
    root = tk.Tk()
    if sys.argv[1:] == ['--offline-check']:
        root.withdraw()
        app = Window(root, None)
        root.update()
        assert app.keys is None and not app.busy and app.desk is None
        assert app.connect_button.cget('text') == '연결'
        app.desk = Desk(TossBroker(account='0000'), ROOT / 'offline-check-unused.json')
        app.display(({}, {}, {}, [('000001', '화면 테스트', 'KOSPI', 1000, 10, 1)], '', False))
        root.update()
        assert app.top.get_children() == ('000001',)
        app.top.selection_set('000001')
        root.update()
        assert app.limit.get() == '1,000'
        def prices(price):
            app.display(({}, {}, {}, [('000001','화면 테스트','KOSPI',price,10,1),
                                       ('000002','다른 종목','KOSDAQ',53000,9,1)], '', False))
            root.update()
        prices(1200)
        assert app.limit.get() == '1,200'
        app.limit.delete(0,'end')
        app.limit.insert(0,'1150')
        prices(1300)
        assert app.limit.get() == '1150'
        app.top.selection_set('000002')
        root.update()
        assert app.limit.get() == '53,000'
        assert VERSION in root.title()
        app.desk.store.data = [dict(payload=dict(symbol='000001',side='BUY'),filled=2,goal='5')]
        sample = ({'000001':2}, {}, {'000001':dict(quantity=2,averagePurchasePrice='1000',
                  lastPrice='1050',name='화면 테스트')}, [], '', True)
        sent = []
        app.send = lambda *args: sent.append(args)
        app.display(sample)
        assert app.limit.get() == ''
        assert '+5.00%' in app.bottom.item('000001','values') and not sent
        app.sell_enabled.set(True)
        app.permissions()
        app.armed['000001'] = (2,D(5),D(1000))
        app.display(sample)
        app.display(sample)
        assert len(sent)==1 and sent[0][1]=='SELL'
        app.sell_enabled.set(False)
        app.permissions()
        assert not app.permits['SELL'].is_set() and not app.armed
        root.destroy()
        return
    stage = '실행 잠금을 확인할 수 없습니다. 다른 버전이나 매매 프로그램이 실행 중인지 확인하세요.'
    try:
        with process_lock(DATA/'bot.lock'):
            stage = '매매 화면을 초기화할 수 없습니다.'
            Window(root,None)
            watch_activation(root, requested)
            root.mainloop()
    except Exception as exc:
        messagebox.showerror('시작 실패', f'{stage}\n({type(exc).__name__})', parent=root)


if __name__ == '__main__':
    main()

