from windows_client.main import QApplication,Dashboard
import sys
app=QApplication(sys.argv)
window=Dashboard(relay='--relay' in sys.argv)
window.show()
if '--smoke' in sys.argv:
    app.processEvents()
    sys.exit(0 if window.tabs.count()==4 else 1)
sys.exit(app.exec())
