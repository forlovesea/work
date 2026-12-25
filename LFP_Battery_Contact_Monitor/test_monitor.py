import pytest
from main import QApplication, Window
from monitor import Monitor, STATES, export
from protocol import request, decode, frame, normalize


def test_vectors():
    assert request() == bytes.fromhex('01020000000879CC')
    for packet, raw in [('01020103E189',3), ('01020100A188',0), ('01020107E04A',7)]:
        assert decode(bytes.fromhex(packet)) == raw
    assert normalize(3) == '110'
    assert normalize(3, (True, False, True)) == '011'


@pytest.mark.parametrize('packet', [frame(bytes.fromhex(p)) for p in
    ['02020103','01030103','01020203','018202']] + [b'',bytes.fromhex('01020103E188')])
def test_invalid(packet):
    with pytest.raises(ValueError):
        decode(packet)


def test_session(tmp_path):
    m = Monitor()
    for value in ['110','110','TIMEOUT','110']:
        m.update('SIMULATION', value)
    assert len(m.rows) == 9
    assert m.rows[-1][7] == 'INITIAL'
    m.update('REAL','001')
    assert m.rows[-1][7] == 'INITIAL'
    path = tmp_path/'events.csv'
    export(path,m.rows)
    assert path.read_bytes().startswith(bytes.fromhex('efbbbf'))
    assert 'SIMULATION' in path.read_text(encoding='utf-8-sig')


def test_window():
    app = QApplication.instance() or QApplication([])
    w = Window()
    w.show()
    app.processEvents()
    assert 'UNKNOWN' in w.status.text() and not w.model.rows
    assert len(STATES) == 8
    for i, title in enumerate(STATES.values(), 1):
        w.mode.setCurrentIndex(i)
        assert w.status.text() == title
    w.mode.setCurrentIndex(1)
    w.buttons[0].click()
    assert w.status.text() == 'CHARGE PROTECTION'
    for i in [9,10,11,0]:
        w.mode.setCurrentIndex(i)
        assert 'UNKNOWN' in w.status.text()
        assert not any(b.isEnabled() for b in w.buttons)
    w.close()

