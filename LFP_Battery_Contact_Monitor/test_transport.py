from threading import Event
import pytest
from PySide6.QtTest import QTest
from PySide6.QtCore import QSettings
import application
import transport
from protocol import request, frame


class Port:
    def __init__(self, data):
        self.data = data

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def reset_input_buffer(self):
        pass

    def write(self, data):
        assert data == request()
        return len(data)

    def read(self, count):
        head, self.data = self.data[:1], self.data[1:]
        return head


def test_fragmented():
    assert transport.receive(Port(bytes.fromhex('01020103e189')), 1, Event()) == 3
    for data, error in [(frame(bytes([1,130,2])), 'exception'),
                        (bytes.fromhex('01020103e188'), 'CRC')]:
        with pytest.raises(ValueError, match=error):
            transport.receive(Port(data), 1, Event())
    with pytest.raises(TimeoutError):
        transport.receive(Port(b'\x01'), 1, Event(), .005)


def test_reconnect(monkeypatch):
    ports = iter([OSError('removed'), Port(bytes.fromhex('01020103e189'))])
    def open_port(*args, **kwargs):
        item = next(ports)
        if isinstance(item, OSError):
            raise item
        return item
    monkeypatch.setattr(transport.serial, 'Serial', open_port)
    worker = transport.Reader('fake', 9600, 1, True)
    seen = []
    def collect(status, raw, tx, ok):
        seen.append(status)
        if raw == 3:
            worker.stop.set()
    worker.sample.connect(collect)
    worker.run()
    assert seen == ['removed', 'CONNECTED']


def test_live_window(monkeypatch, tmp_path):
    app = application.QApplication.instance() or application.QApplication([])
    monkeypatch.setattr(application, 'comports', lambda: [])
    monkeypatch.setattr(application, 'QSettings', lambda *_: QSettings(str(tmp_path/'test.ini'), QSettings.IniFormat))
    monkeypatch.setattr(transport.serial, 'Serial', lambda *a, **k: Port(bytes.fromhex('01020103e189')*20))
    w = application.MonitorWindow()
    w.show()
    assert not w.model.rows and not w.windowIcon().isNull()
    w.port.addItem('fake')
    w.port.setCurrentIndex(0)
    w.link.click()
    try:
        for _ in range(50):
            QTest.qWait(20)
            if w.model.last == ('REAL', '110'):
                break
        assert w.model.last == ('REAL', '110')
        assert not w.sim.isEnabled() and not w.buttons[0].isEnabled()
        assert w.model.rows[-1][6] == 3
        worker = w.worker
        w.link.click()
        assert worker.wait(1000)
        app.processEvents()
        assert w.worker is None and 'UNKNOWN' in w.status.text()
        w.sim.click()
        assert w.model.last == ('SIMULATION', '110')
    finally:
        w.close()

