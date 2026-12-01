import os,sys,tempfile,subprocess,time,unittest
from pathlib import Path
from library_center import data_directory
from unittest.mock import patch
class StartupTests(unittest.TestCase):
    def test_duplicate_service_exit_code(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);data=root/'data';a=root/'session1';b=root/'session2';a.mkdir();b.mkdir()
            env=dict(os.environ,STEAM_TRACKER_DATA_DIR=str(data),SST_DESKTOP_SESSION=str(a))
            cmd=[sys.executable,str(Path(__file__).with_name('tracker.py'))]
            p=subprocess.Popen(cmd,env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            try:
                deadline=time.monotonic()+10
                while not (a/'ready.txt').exists() and p.poll() is None and time.monotonic()<deadline:time.sleep(.1)
                self.assertTrue((a/'ready.txt').exists())
                q=subprocess.run(cmd,env=dict(env,SST_DESKTOP_SESSION=str(b)),capture_output=True,timeout=10)
                self.assertEqual(q.returncode,23);self.assertIn(b'Another Tracker instance',q.stdout);self.assertFalse((b/'ready.txt').exists())
                (a/'stop').touch();self.assertEqual(p.wait(timeout=10),0)
            finally:
                if p.poll() is None:p.kill()
                p.communicate(timeout=5)
    def test_portable_override(self):
        with tempfile.TemporaryDirectory() as d,patch.dict(os.environ,{'STEAM_TRACKER_DATA_DIR':d}):
            self.assertEqual(data_directory(Path(d)/'app'),Path(d))
