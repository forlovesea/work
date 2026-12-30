from gui_demo import QApplication, Demo
from PySide6.QtTest import QTest


def test_demo_cycle():
    app = QApplication.instance() or QApplication([])
    w = Demo()
    w.show()
    app.processEvents()
    assert w.status.text() == 'NORMAL'
    w.timer.setInterval(20)
    w.play.click()
    assert w.mode.currentIndex() == 2
    QTest.qWait(55)
    assert w.mode.currentIndex() > 2
    w.select('111')
    assert not w.timer.isActive()
    w.play.click()
    w.buttons[0].click()
    assert not w.timer.isActive()
    w.select('DISCONNECT')
    w.advance()
    assert w.status.text() == 'NORMAL'
    w.close()


def test_led_events(tmp_path):
    from monitor import export
    app = QApplication.instance() or QApplication([])
    w = Demo()
    w.select('011')
    for button, name, state in zip(w.buttons, ('충전 차단', '방전 차단', '배터리 장애'),
                                   ('OPEN', 'CLOSE', 'CLOSE')):
        assert name in button.text().splitlines()[0]
        assert state in button.accessibleName()
        image = button.icon().pixmap(button.iconSize()).toImage()
        for y, label in [(18, 'OPEN'), (44, 'CLOSE')]:
            assert (image.pixelColor(19, y).name() != '#304052') == (state == label)
    for button, label in zip(w.buttons, ['보호(차단)', '정상', '장애(Fault)']):
        assert label in button.text()
        assert not button.icon().isNull()
    assert '충전 보호(차단) + 배터리 장애(Fault)' in w.log.toPlainText()
    w.select('110')
    path = tmp_path / 'events.csv'
    export(path, w.model.rows)
    data = path.read_text(encoding='utf-8-sig')
    assert '충전 보호(차단) 해제' in data and '배터리 장애(Fault) 해제' in data
    for value in ['000', 'TIMEOUT']:
        w.select(value)
        assert all('미확인' in button.text() for button in w.buttons)
    w.close()
