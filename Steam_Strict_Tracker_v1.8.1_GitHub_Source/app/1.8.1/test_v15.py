import json, tempfile, unittest, threading, urllib.request, urllib.error
from pathlib import Path
from unittest.mock import patch
from release_tools import accounts, parse_manifest, valid_sid, version_tuple
import tracker
A='76561197960265851';B='76561197960265852'
class V15Tests(unittest.TestCase):
    def test_detect_loginusers_and_cached(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/'Steam';(root/'config').mkdir(parents=True);data=Path(d)/'data';data.mkdir()
            (root/'config/loginusers.vdf').write_text(f'"users" {{ "{A}" {{ "AccountName" "private_login" "PersonaName" "Alice" }} }}')
            (data/(B+'.json')).write_text('{}')
            res=accounts(data,str(root));self.assertEqual([(x['sid'],x['label']) for x in res],[(A,'Alice'),(B,B)]);self.assertNotIn('private_login',str(res))
    def test_version(self):
        self.assertTrue(parse_manifest({'version':'1.10.0','download_url':'https://example.org/download'})['available'])
        self.assertFalse(parse_manifest({'version':'1.6.0','download_url':'https://example.org/download'})['available'])
        self.assertFalse(parse_manifest({'version':'1.4.9','download_url':'https://example.org/download'})['available'])
    def test_invalid_manifest(self):
        for v,u in [('1.5','https://example.org'),('1.6.0','http://example.org'),('1.6.0','https://secret@example.org'),('1.6.0','file:///local')]:
            with self.assertRaises(ValueError):parse_manifest({'version':v,'download_url':u})
    def test_sid(self):
        self.assertTrue(valid_sid(A)); self.assertFalse(valid_sid('../secret')); self.assertFalse(valid_sid('99999999999999999'))
    def test_http_switch_and_preferences(self):
        old=tracker.state.copy()
        with tempfile.TemporaryDirectory() as d:
            data=Path(d); (data/(A+'.json')).write_text(json.dumps({'1':{'id':1,'name':'Alice-only','status':'pending'}}));(data/(B+'.json')).write_text(json.dumps({'2':{'id':2,'name':'Bob-only','status':'pending'}}))
            with patch.object(tracker,'DATA',data),patch('tracker.sync_collections'):
                tracker.state.update(steamid='',rows={},demo=False,running=False)
                server=tracker.ThreadingHTTPServer(('127.0.0.1',0),tracker.Handler);t=threading.Thread(target=server.serve_forever,daemon=True);t.start();base=f'http://127.0.0.1:{server.server_port}'
                def call(path,body=None):
                    r=urllib.request.Request(base+path,data=json.dumps(body).encode() if body is not None else None,headers={'X-Tracker-Token':tracker.TOKEN,'Content-Type':'application/json'});return urllib.request.urlopen(r,timeout=5).read()
                try:
                    self.assertIn(b'English',call('/?lang=zh'));self.assertIn(b'Getting started',call('/?lang=en'))
                    call('/switch',{'sid':A});self.assertEqual(json.loads(call('/state'))['rows'][0]['name'],'Alice-only');self.assertIn(A.encode(),call('/export'))
                    call('/switch',{'sid':B}); self.assertEqual(json.loads(call('/state'))['rows'][0]['name'],'Bob-only');self.assertNotIn(b'Alice-only',call('/export'));self.assertIn(B.encode(),call('/export'))
                    call('/preferences',{'language':'en','client_count':42,'sid':B,'manifest':'https://example.org/latest.json','auto_update':True});pref=json.loads(call('/state'))['preferences'];self.assertEqual(pref['client_counts'][B],42);self.assertEqual(pref['language'],'en');self.assertTrue(pref['auto_update']);self.assertNotIn('key',pref)
                    with patch('tracker.check_update',return_value={'current':'1.5.0','latest':'1.6.0','available':True,'download_url':'https://example.org/download','notes':'test'}): self.assertTrue(json.loads(call('/updates',{'url':'https://example.org/latest.json'}))['available'])
                    tracker.state['running']=True
                    with self.assertRaises(urllib.error.HTTPError) as e: call('/switch',{'sid':A})
                    self.assertEqual(e.exception.code,409)
                finally:server.shutdown();server.server_close();tracker.state.clear();tracker.state.update(old)
if __name__=='__main__':unittest.main()
