import subprocess, sys, unittest
from single_instance import instance_lock

class InstanceTests(unittest.TestCase):
    def probe(self, role):
        return subprocess.check_output([sys.executable, '-c', 'from single_instance import instance_lock; import sys\nwith instance_lock(sys.argv[1]) as ok: print(int(ok))', role], text=True).strip()
    def test_roles_and_release(self):
        for role, other in [('battery','rectifier'),('rectifier','battery')]:
            with instance_lock(role) as ok:
                self.assertTrue(ok)
                self.assertEqual(self.probe(role),'0')
                self.assertEqual(self.probe(other),'1')
            self.assertEqual(self.probe(role),'1')
    def test_kill_release(self):
        p=subprocess.Popen([sys.executable,'-u','-c','from single_instance import instance_lock; import time\nwith instance_lock("battery") as ok:\n print(int(ok)); time.sleep(60)'],stdout=subprocess.PIPE,text=True)
        try:
            self.assertEqual(p.stdout.readline().strip(),'1')
            self.assertEqual(self.probe('battery'),'0')
        finally:
            p.kill(); p.wait(); p.stdout.close()
        self.assertEqual(self.probe('battery'),'1')
if __name__=='__main__': unittest.main()
