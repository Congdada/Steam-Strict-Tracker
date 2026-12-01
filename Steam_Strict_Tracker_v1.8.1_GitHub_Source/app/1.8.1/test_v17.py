import json, os, subprocess, sys, tempfile, time, unittest, urllib.request
from pathlib import Path
from unittest.mock import patch
from desktop_bridge import publish_ready,publish_event,new_missing_count,watch_shutdown

class DesktopTests(unittest.TestCase):
    def test_verified_new_ids(self):
        old={'ids':['old'],'baseline_ids':['old'],'pending_new_ids':['previous']}
        row={'status':'ok','pending_new_ids':['previous','new']}
        self.assertEqual(new_missing_count(old,row),1)
        self.assertEqual(new_missing_count(old,dict(row,status='review')),0)
        self.assertEqual(new_missing_count(old,dict(row,stale=True)),0)
        self.assertEqual(new_missing_count({},row),0)
    def test_ready_and_event(self):
        with tempfile.TemporaryDirectory() as d,patch.dict(os.environ,{'SST_DESKTOP_SESSION':d}):
            publish_ready('http://127.0.0.1:12345/?lang=zh')
            self.assertIn('12345',(Path(d)/'ready.txt').read_text())
            publish_event('complete','all',2,2,1,3)
            publish_event('stopped','watch',1,5,0,0)
            events=[json.loads(x) for x in (Path(d)/'events.jsonl').read_text().splitlines()]
            self.assertEqual(events[0]['new_items'],3);self.assertEqual(events[1]['outcome'],'stopped')
            self.assertNotIn('key',events[0])
    def test_actual_headless_service_and_stop(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);ipc=root/'session';ipc.mkdir();data=root/'data'
            env=dict(os.environ,SST_DESKTOP_SESSION=str(ipc),STEAM_TRACKER_DATA_DIR=str(data))
            p=subprocess.Popen([sys.executable,str(Path(__file__).with_name('tracker.py'))],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            try:
                deadline=time.monotonic()+10
                while not (ipc/'ready.txt').exists() and time.monotonic()<deadline and p.poll() is None:time.sleep(.1)
                self.assertTrue((ipc/'ready.txt').exists(),'local service failed to publish readiness')
                url=(ipc/'ready.txt').read_text(); page=urllib.request.urlopen(url,timeout=5).read()
                self.assertIn(('V'+(Path(__file__).with_name('VERSION').read_text().strip())).encode(),page)
                self.assertIn(b'<svg',urllib.request.urlopen(url.split('/?')[0]+'/logo.svg',timeout=5).read())
                (ipc/'stop').touch();self.assertEqual(p.wait(timeout=10),0)
            finally:
                if p.poll() is None:p.kill()
                p.communicate(timeout=5)
    def test_without_desktop_no_event_files(self):
        with patch.dict(os.environ,{'SST_DESKTOP_SESSION':''}):
            publish_ready('unused');publish_event('complete','all',0,0,0,0)
if __name__=='__main__':unittest.main()
