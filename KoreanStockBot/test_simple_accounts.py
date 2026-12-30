from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import gc
from unittest.mock import Mock, patch
import simple_trader as app


class AccountSelection(unittest.TestCase):
    def test_filter_and_mask(self):
        choices = app.brokerage_accounts([
            dict(accountType='OTHER', accountSeq=1),
            dict(accountType='BROKERAGE', accountSeq='002', accountNo='1234567890')])
        self.assertEqual(list(choices), ['002'])
        self.assertNotIn('123456', choices['002'])
        self.assertIn('7890', choices['002'])
        self.assertEqual(app.preferred_account(choices, None), '002')

    def test_invalid(self):
        for records in ([], [dict(accountType='BROKERAGE', accountSeq=None)],
                        [dict(accountType='BROKERAGE', accountSeq=1)] * 2):
            with self.assertRaises(app.Notice):
                app.brokerage_accounts(records)

    def test_selection(self):
        self.assertIsNone(app.preferred_account({'1':'a','2':'b'}, None))
        self.assertIsNone(app.preferred_account({'1':'a'}, '2'))
        self.assertEqual(app.preferred_account({'1':'a','2':'b'}, '2'), '2')


@unittest.skipUnless(app.os.name == 'nt', 'Windows GUI and DPAPI')
class AccountDialog(unittest.TestCase):
    def test_cancel_select_reconnect(self):
        root = app.tk.Tk()
        self.addCleanup(root.destroy)
        with TemporaryDirectory() as tmp, patch.object(app,'DATA',Path(tmp)), patch.object(app,'KEY',Path(tmp)/'test.dpapi'):
            window = app.Window(root, {})
            window.refresh = Mock()
            broker = Mock()
            choices = {'1':'A','2':'B'}
            def dialog():
                window.connect((broker, choices), True)
                return root.grab_current().winfo_children()
            def button(children, text):
                return next(w for w in children if isinstance(w, app.ttk.Button) and w['text']==text)
            button(dialog(), '취소').invoke()
            self.assertIsNone(window.desk)
            self.assertFalse(app.KEY.exists())
            children = dialog()
            combo = next(w for w in children if isinstance(w, app.ttk.Combobox))
            self.assertEqual(combo.current(), -1)
            combo.current(1)
            button(children, '선택 저장 후 연결').invoke()
            self.assertEqual(window.desk.b.account, '2')
            window.keys = app.load_credentials(app.KEY)
            self.assertEqual(window.keys['TOSS_ACCOUNT_SEQ'], '2')
            window.desk = None
            window.connect((Mock(),choices), False)
            self.assertEqual(window.desk.b.account, '2')
            self.assertEqual(window.refresh.call_count, 2)

class CashInquiry(unittest.TestCase):
    def test_amount(self):
        broker = Mock()
        for amount in ('0','1234567'):
            broker.get.return_value = dict(currency='KRW', cashBuyingPower=amount)
            self.assertEqual(app.cash_buying_power(broker),int(amount))
            broker.get.assert_called_with('buying-power', {'currency':'KRW'}, account=True)

    def test_unavailable(self):
        broker = Mock()
        for data in ({}, dict(currency='USD',cashBuyingPower='20'), dict(currency='KRW',cashBuyingPower='NaN')):
            broker.get.return_value = data
            with self.assertRaises(app.Notice):
                app.cash_buying_power(broker)

    @unittest.skipUnless(app.os.name == 'nt', 'Windows GUI')
    def test_popup(self):
        root = app.tk.Tk()
        self.addCleanup(root.destroy)
        window = app.Window(root, {})
        for timer in root.tk.call('after', 'info'):
            if 'settings' in str(root.tk.call('after', 'info', timer)):
                root.after_cancel(timer)
        broker = Mock(account='002', deadline=None, operation='BUYING_POWER')
        window.desk = Mock(b=broker)
        broker.get.return_value = dict(currency='KRW',cashBuyingPower='1234567')
        def labels():
            return ' '.join(w.cget('text') for w in window.cash_popup.winfo_children()[0].winfo_children()
                            if isinstance(w,app.ttk.Label))
        def wait(ms):
            root.after(ms,root.quit)
            root.mainloop()
        window.busy = True
        window.show_cash()
        popup = window.cash_popup
        self.assertIn('자동으로', labels())
        window.show_cash()
        self.assertIs(window.cash_popup,popup)
        broker.get.assert_not_called()
        window.busy = False
        wait(650)
        self.assertIs(window.cash_popup,popup)
        self.assertIn('1,234,567원',labels())
        self.assertIn('002',labels())
        self.assertIsNone(broker.deadline)
        broker.get.assert_called_once()
        broker.get.side_effect = TimeoutError
        window.show_cash()
        wait(400)
        self.assertIn('조회 실패',labels())
        self.assertNotIn('1,234,567',labels())
        window.busy = True
        window.show_cash()
        window.cash_popup.destroy()
        window.busy = False
        wait(350)
        self.assertEqual(broker.get.call_count,2)
@unittest.skipUnless(app.os.name == 'nt', 'Windows GUI')
class AutomaticExit(unittest.TestCase):
    def exercise(self, order=False, failure=False):
        # Dispose previous Tk interpreters on the UI thread before starting a worker.
        gc.collect()
        root = app.tk.Tk()
        started = app.Event()
        release = app.Event()
        self.addCleanup(release.set)
        window = app.Window(root, {})
        callback = Mock()
        def work():
            started.set()
            release.wait(3)
            if failure:
                raise TimeoutError()
        window.permits['BUY'].set()
        window.armed['000001'] = True
        window.run(work, callback, order=order)
        self.assertTrue(started.wait(1))
        window.close()
        window.close()
        self.assertTrue(window.closing.is_set())
        self.assertFalse(window.permits['BUY'].is_set())
        self.assertFalse(window.armed)
        self.assertEqual(root.grab_current().title(), '프로그램 종료')
        window.run(callback,callback)
        root.after(300,release.set)
        expired = []
        def timeout():
            expired.append(True)
            root.destroy()
        root.after(8000,timeout)
        root.mainloop()
        self.assertFalse(expired)
        callback.assert_not_called()
        self.assertTrue(release.is_set())
        self.assertFalse(window.busy)
        return window.exit_note

    def test_read_exit(self):
        self.assertFalse(self.exercise())

    def test_order_exit(self):
        self.assertIn('접수 완료', self.exercise(order=True))

    def test_uncertain_order_exit(self):
        self.assertIn('재주문 전', self.exercise(order=True, failure=True))

@unittest.skipUnless(app.os.name == 'nt', 'Windows GUI')
class ManualConnection(unittest.TestCase):
    def test_manual_start(self):
        gc.collect()
        root = app.tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        keys = dict(TOSS_CLIENT_ID='test', TOSS_CLIENT_SECRET='test', KRX_ID='test',
                    KRX_PW='test', TOSS_ACCOUNT_SEQ='001')
        with patch.dict(app.os.environ, {}), patch.object(app, 'load_credentials', return_value=keys) as read, patch.object(app, 'TossBroker') as factory, patch.object(app, 'Desk'):
            window = app.Window(root, None)
            self.addCleanup(window.pool.shutdown)
            calls = []
            def get(path, *args, **kwargs):
                calls.append(path)
                if path == 'accounts':
                    return [dict(accountType='BROKERAGE',accountSeq='001')]
                return dict(currency='KRW',cashBuyingPower='1234567')
            factory.return_value.get.side_effect = get
            app.Desk.return_value.b = factory.return_value
            window.fetch = Mock(side_effect=lambda force: calls.append('quotes'))
            window.display = Mock()
            root.after(5200,root.quit)
            root.mainloop()
            window.refresh(True)
            window.recommend_button.invoke()
            window.cash_button.invoke()
            read.assert_not_called()
            factory.assert_not_called()
            self.assertIsNone(root.grab_current())
            window.connect_button.invoke()
            window.connect_button.invoke()
            root.after(850,root.quit)
            root.mainloop()
            self.assertEqual(calls, ['accounts','buying-power','quotes'])
            self.assertIn('1,234,567원',window.cash_label.cget('text'))
            self.assertFalse(window.busy)
            self.assertEqual(window.cash_button.cget('state'), 'normal')

    def test_missing_settings(self):
        root = app.tk.Tk()
        self.addCleanup(root.destroy)
        window = app.Window(root, {})
        with patch.object(app, 'TossBroker') as factory, patch.object(app, 'save_credentials'), patch.dict(app.os.environ, {}):
            window.connect_button.invoke()
            dialog = root.grab_current()
            self.assertIn('연결 설정', dialog.title())
            next(w for w in dialog.winfo_children() if isinstance(w,app.ttk.Button)).invoke()
            factory.assert_not_called()
            self.assertIsNone(window.desk)
