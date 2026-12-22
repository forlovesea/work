import os,sys
if '--smoke' in sys.argv:
    import tempfile
    os.environ['BLOG_HOME']=tempfile.mkdtemp(prefix='BlogSmoke-',dir=os.environ.get('BLOG_HOME'))
    import traceback
    def log_exception(t,v,tb):
        with open(os.path.join(os.environ['BLOG_HOME'],'errors.txt'),'a',encoding='utf8') as out:traceback.print_exception(t,v,tb,file=out)
        sys.exit(1)
    sys.excepthook=log_exception
from ui import launch
if __name__=='__main__':launch()
