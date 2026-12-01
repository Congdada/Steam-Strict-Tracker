import json, os, struct, tempfile, unittest, shutil
from pathlib import Path
from unittest.mock import patch
from collections_reader import parse_collections, local_accounts, changes, STEAM64_BASE
from library_center import apply_groups, migrate
from app_metadata import read_appinfo, kind
import tracker

def fixture_appinfo(path, version=41):
    # three records: game, tool, demo. Binary KV fixtures exercise both key encodings.
    keys=['appinfo','common','name','type']
    key=lambda s: struct.pack('<I',keys.index(s)) if version==41 else s.encode()+b'\0'
    def blob(name,typ): return b'\x00'+key('appinfo')+b'\x00'+key('common')+b'\x01'+key('name')+name.encode()+b'\0'+b'\x01'+key('type')+typ.encode()+b'\0'+b'\x08\x08\x08'
    records=b''
    for aid,name,typ in [(4911360,'Lockey','Game'),(123,'Tool A','Tool'),(124,'Demo A','Demo')]:
        body=bytes(40 if version==39 else 60)+blob(name,typ);records+=struct.pack('<II',aid,len(body))+body
    records+=bytes(4)
    header=struct.pack('<II',0x07564400+version,1)
    if version==41: header+=struct.pack('<q',16+len(records));records+=struct.pack('<I',len(keys))+b'\0'.join(k.encode() for k in keys)+b'\0'
    path.write_bytes(header+records)

def cloud(groups): return [[f'user-collections.{k}',{'value':json.dumps({'name':n,'added':ids})}] for k,n,ids in groups]
class V14Tests(unittest.TestCase):
    def test_appinfo_versions(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'appinfo.vdf'
            for v in (39,40,41):
                fixture_appinfo(p,v);m=read_appinfo(p,[4911360,123,124,999]);self.assertEqual(m[4911360]['app_type'],'game');self.assertEqual(m[123]['app_type'],'tool');self.assertEqual(m[124]['app_type'],'demo');self.assertNotIn(999,m)
    def test_rename_and_remove(self):
        a,_=parse_collections(cloud([('1','old',[1,2]),('2','gone',[3])]))
        b,_=parse_collections(cloud([('1','new',[2,4]),('3','added',[5])]))
        d=changes(a,b);self.assertEqual(len(d),3);self.assertEqual(d[0]['added'],1);self.assertEqual(d[0]['removed'],1)
        r={'1':{'id':1,'groups':['old'],'status':'ok','pct':100}};apply_groups(r,b,set());self.assertEqual(r['1']['groups'],[]);self.assertEqual(r['1']['pct'],100);self.assertEqual(r['4']['groups'],['new'])
    def test_migrate_preserve(self):
        with tempfile.TemporaryDirectory() as d:
            a=Path(d)/'old';b=Path(d)/'new';a.mkdir();b.mkdir();name='76561197960265851.json'
            (a/name).write_text(json.dumps({'1':{'id':1,'status':'ok','pct':100},'2':{'id':2,'status':'ok','pct':50}}));(b/name).write_text(json.dumps({'1':{'id':1,'status':'ok','pct':90},'2':{'id':2,'status':'pending','groups':['g']}}));self.assertEqual(migrate(a,b),1);r=json.loads((b/name).read_text());self.assertEqual(r['1']['pct'],90);self.assertEqual(r['2']['pct'],50);self.assertEqual(r['2']['groups'],['g']);self.assertEqual(migrate(a,b),0)
    def test_local_sync_failure_and_change(self):
        old=tracker.state.copy()
        try:
            with tempfile.TemporaryDirectory() as d:
                root=Path(d)/'steam';p=root/'userdata/123/config/cloudstorage';p.mkdir(parents=True);data=Path(d)/'data';data.mkdir();cache=root/'appcache';cache.mkdir();fixture_appinfo(cache/'appinfo.vdf');f=p/'cloud-storage-namespace-1.json';f.write_text(json.dumps(cloud([('one','原组',[4911360,123,124])])))
                sid=str(STEAM64_BASE+123)
                with patch.object(tracker,'DATA',data):
                    tracker.state.update(steamid='',rows={},demo=False)
                    tracker.activate_local(sid,str(root));self.assertEqual(tracker.state['rows']['123']['app_type'],'tool');self.assertEqual(tracker.state['rows']['4911360']['name'],'Lockey');self.assertIn(sid,local_accounts(str(root)))
                    f.write_text('broken');tracker.sync_collections(sid,str(root),True);self.assertEqual(tracker.state['rows']['123']['groups'],['原组'])
                    f.write_text(json.dumps(cloud([('one','新组',[4911360])]))) ;tracker.sync_collections(sid,str(root),True);self.assertEqual(tracker.state['rows']['123']['groups'],[]);self.assertEqual(tracker.state['rows']['4911360']['groups'],['新组']);self.assertTrue(tracker.state['collection_log'])
        finally:tracker.state.clear();tracker.state.update(old)
    def test_kind(self):
        self.assertEqual(kind('application'),'software');self.assertEqual(kind('soundtrack'),'music');self.assertEqual(kind('nonsense'),'unknown')
    def test_real_file_if_available(self):
        path=os.environ.get('TRACKER_TEST_COLLECTIONS')
        if not path: self.skipTest('optional external real collection file not bundled')
        g,skip=parse_collections(json.loads(Path(path).read_text(encoding='utf-8-sig')));self.assertEqual(skip,0);self.assertTrue(g);self.assertTrue(all(isinstance(x['ids'],list) for x in g.values()))
if __name__=='__main__':unittest.main()
