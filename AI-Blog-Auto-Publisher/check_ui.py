import tempfile,os,time
with tempfile.TemporaryDirectory() as tmp:
    os.environ['BLOG_HOME']=tmp
    os.environ['QT_QPA_PLATFORM']='offscreen'
    from interface import *
    app=QApplication([])
    init()
    w=Window()
    w.tabs.setCurrentIndex(1)
    def verify(cat):
        end=time.monotonic()+5
        while not w.items and time.monotonic()<end:
            app.processEvents()
            time.sleep(.01)
        assert w.news.rowCount()==12,(cat,w.count.text())
        assert all(w.news.item(i,3).text()==cat for i in range(12))
    try:
        for cat in CATS:
            w.fields['category'].setCurrentText(cat)
            verify(cat)
        for cat in CATS[::-1]:w.fields['category'].setCurrentText(cat)
        verify(CATS[0])
        print('12 categories and rapid switches OK')
    finally:
        w.close()
        logging.shutdown()
