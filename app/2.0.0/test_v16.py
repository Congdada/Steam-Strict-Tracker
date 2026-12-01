import json, tempfile, unittest, threading, urllib.request, urllib.error
from pathlib import Path
from unittest.mock import patch
import tracker
from type_overrides import correct,set_detected
from test_v14 import fixture_appinfo,cloud
A='76561197960265851'; B='76561197960265852'
class V16Tests(unittest.TestCase):
    def test_override_persists_across_detection(self):
        r={'app_type':'tool','type_source':'local'};correct(r,'game');set_detected(r,'demo','store');self.assertEqual(r['app_type'],'game');self.assertEqual(r['detected_type'],'demo');correct(r,None);self.assertEqual(r['app_type'],'demo');self.assertEqual(r['type_source'],'store')
    def test_unknown_and_bad_type(self):
        r={};correct(r,'game');correct(r,None);self.assertEqual(r['app_type'],'unknown')
        with self.assertRaises(ValueError):correct(r,'wrong')
    def test_override_survives_metadata(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'appcache').mkdir();fixture_appinfo(root/'appcache/appinfo.vdf');rows={'123':{'id':123,'name':'123'}};correct(rows['123'],'game');tracker.metadata(rows,root);self.assertEqual(rows['123']['app_type'],'game');self.assertEqual(rows['123']['detected_type'],'tool')
    def test_http_override_and_raw_members(self):
        old=tracker.state.copy()
        with tempfile.TemporaryDirectory() as d:
            data=Path(d);(data/(A+'.json')).write_text(json.dumps({'1':{'id':1,'name':'A','status':'pending','app_type':'tool'}}));(data/(B+'.json')).write_text(json.dumps({'1':{'id':1,'name':'B','status':'pending','app_type':'demo'}}))
            with patch.object(tracker,'DATA',data),patch('tracker.sync_collections'):
                tracker.state.update(steamid='',rows={},demo=False,running=False)
                server=tracker.ThreadingHTTPServer(('127.0.0.1',0),tracker.Handler);threading.Thread(target=server.serve_forever,daemon=True).start();base=f'http://127.0.0.1:{server.server_port}'
                def call(path,body=None):
                    req=urllib.request.Request(base+path,data=json.dumps(body).encode() if body is not None else None,headers={'X-Tracker-Token':tracker.TOKEN,'Content-Type':'application/json'});return urllib.request.urlopen(req,timeout=5).read()
                try:
                    call('/switch',{'sid':A});tracker.state['collections']={'x':{'name':'Same','ids':[1,2]},'y':{'name':'Same','ids':[2,3]}};st=json.loads(call('/state'));self.assertEqual(st['collection_members']['Same'],[1,2,3]);self.assertEqual(st['collection_counts']['Same'],3)
                    call('/type-override',{'id':1,'sid':A,'type':'game'});self.assertEqual(json.loads(call('/detail/1'))['app_type'],'game');self.assertEqual(tracker.read_cache(A)['1']['type_override'],'game');self.assertIn(b'README',call('/guide'))
                    call('/switch',{'sid':B});self.assertEqual(json.loads(call('/detail/1'))['app_type'],'demo')
                    with self.assertRaises(urllib.error.HTTPError) as e:call('/type-override',{'id':1,'sid':A,'type':'game'})
                    self.assertEqual(e.exception.code,409)
                    call('/switch',{'sid':A});call('/type-override',{'id':1,'sid':A,'type':None});self.assertEqual(json.loads(call('/detail/1'))['app_type'],'tool')
                finally:server.shutdown();server.server_close();tracker.state.clear();tracker.state.update(old)
if __name__=='__main__':unittest.main()
