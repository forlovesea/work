import sys
from windows_client.webcam_lan import main,smoke

if __name__=='__main__':
    smoke() if '--smoke' in sys.argv else main()
