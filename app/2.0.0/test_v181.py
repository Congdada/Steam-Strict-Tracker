import json, os, re, subprocess, sys, tempfile, time, unittest, urllib.request
from pathlib import Path
from release_tools import VERSION
ROOT=Path(__file__).resolve().parent
class Release181Tests(unittest.TestCase):
    def test_version_and_history_files(self):
        for name in ('CHANGELOG.md','CHANGELOG.en.md'):
            versions=re.findall(r'^- ([\d.]+)：', (ROOT/name).read_text(encoding='utf-8'),re.M)
            self.assertEqual(versions,[VERSION,'1.8.1','1.8.0','1.7.1','1.7.0','1.6.1','1.6.0','1.5.0','1.4','1.3','1.2','1.1'])
        self.assertEqual(json.loads((ROOT/'update-manifest.example.json').read_text())['version'],VERSION)
    def test_dashboard_assets_http(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); session=root/'session';session.mkdir()
            env=dict(os.environ,STEAM_TRACKER_DATA_DIR=str(root/'data'),SST_DESKTOP_SESSION=str(session))
            p=subprocess.Popen([sys.executable,str(ROOT/'tracker.py')],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            try:
                deadline=time.monotonic()+10
                while not (session/'ready.txt').exists() and p.poll() is None and time.monotonic()<deadline:time.sleep(.1)
                self.assertTrue((session/'ready.txt').exists())
                home=(session/'ready.txt').read_text().strip().split('?')[0]
                for lang in ('zh','en'):
                    page=urllib.request.urlopen(home+'?lang='+lang,timeout=5).read().decode()
                    self.assertEqual(page.count('V'+VERSION),2)
                    self.assertNotIn('__SST_',page);self.assertIn('href="/favicon.ico"',page)
                    self.assertIn('href="/manifest.webmanifest"',page)
                    for v in ('1.1','1.2','1.3','1.4','1.5.0','1.6.0','1.6.1','1.7.0','1.7.1','1.8.0','1.8.1',VERSION):self.assertIn('<p>'+v+'：',page)
                with urllib.request.urlopen(home+'favicon.ico') as r:
                    self.assertEqual(r.headers.get_content_type(),'image/x-icon');self.assertEqual(r.read(),(ROOT/'sst.ico').read_bytes())
                with urllib.request.urlopen(home+'manifest.webmanifest') as r:
                    m=json.load(r);self.assertEqual(m['name'],'Steam Strict Tracker');self.assertEqual(m['display'],'standalone')
                self.assertEqual(urllib.request.urlopen(home+'logo.png').read(),(ROOT/'logo.png').read_bytes())
                (session/'stop').touch();self.assertEqual(p.wait(timeout=10),0)
            finally:
                if p.poll() is None:p.kill()
                p.communicate(timeout=5)
