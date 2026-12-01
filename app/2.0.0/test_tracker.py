import unittest
from tracker import count_result, demo, preserve_on_failure, apply_audit
class Tests(unittest.TestCase):
    def test_ck3(self):
        schema=[{'name':str(i)} for i in range(218)];r=count_result({'appid':1158310},schema,schema,[{'apiname':str(i),'achieved':1} for i in range(198)]); self.assertEqual((r['unlocked'],r['total'],r['remaining']), (198,218,20)); self.assertAlmostEqual(r['pct'],90.825688,places=5); self.assertTrue(r['gap'])
    def test_missing_and_duplicate(self):
        r=count_result({'appid':1,'name':'test'},[{'name':'a'},{'name':'a'},{'name':'b'}],[{'name':'a'},{'name':'b'}],[{'apiname':'a','achieved':1}]); self.assertEqual((r['total'],r['remaining'],r['status']),(2,1,'ok'))
    def test_review(self):
        r=count_result({'appid':1},[{'name':'a'}],[{'name':'a'},{'name':'b'}],[{'apiname':'a','achieved':1}]); self.assertEqual((r['status'],r['total'],r['remaining']),('review',2,1))
    def test_error(self):
        r=count_result({'appid':1},[{'name':'a'}],[{'name':'a'}],None); self.assertEqual(r['status'],'error'); self.assertIsNone(r['pct'])
    def test_history(self):
        a=[{'name':'a'}]; b=a+[{'name':'b'}]; p=[{'apiname':'a','achieved':1}]; old=count_result({'appid':1},a,a,p); r=count_result({'appid':1},b,b,p,old); self.assertEqual(r['added'],1); self.assertTrue(r['lost'])
    def test_no_achievements(self):
        r=count_result({'appid':1},[],[],None); self.assertEqual(r['status'],'none')
    def test_hamster_official_30(self):
        schema=[{'name':str(i)} for i in range(30)];r=count_result({'appid':1442670},schema,schema,[{'apiname':str(i),'achieved':1} for i in range(30)]); self.assertEqual((r['unlocked'],r['total'],r['pct'],r['status']),(30,30,100,'ok'))
    def test_new_persists(self):
        a=[{'name':'a'}]; b=a+[{'name':'b'}]; p=[{'apiname':'a','achieved':1}]; old=count_result({'appid':1},a,a,p); first=count_result({'appid':1},b,b,p,old); second=count_result({'appid':1},b,b,p,first); self.assertEqual(second['added'],0); self.assertEqual(second['new_missing'],1); self.assertEqual(count_result({'appid':1},b,b,p+[{'apiname':'b','achieved':1}],second)['new_missing'],0)
    def test_stale(self):
        old=demo()['1942280']; r=preserve_on_failure({'status':'error','note':'network'},old); self.assertTrue(r['stale']); self.assertEqual((r['status'],r['pct']),('review',100))
    def test_empty_player(self):
        r=count_result({'appid':1},[{'name':'a'}],[{'name':'a'}],[]); self.assertEqual(r['status'],'review')
    def test_empty_global_unverified(self):
        r=count_result({'appid':1},[],None,None,global_error='HTTP 400'); self.assertEqual(r['status'],'review')
    def test_regression(self):
        a=[{'name':'a'},{'name':'b'}]; p=[{'apiname':'a','achieved':1},{'apiname':'b','achieved':1}]; old=count_result({'appid':1},a,a,p); r=count_result({'appid':1},a,a,p[:1],old); self.assertEqual(r['status'],'review')
    def test_audit(self):
        a=[{'name':'a'},{'name':'b'}]; r=count_result({'appid':1},a,a,[{'apiname':'a','achieved':1}]); r['audit']={'unlocked':2,'total':2}; apply_audit(r); self.assertTrue(r['audit_conflict']); self.assertEqual(r['status'],'review')
    def test_library_coverage_and_preserve(self):
        from unittest.mock import patch
        from tracker import fetch_library
        with patch('tracker.api',return_value={'response':{'games':[{'appid':4911360,'name':'Lockey','playtime_forever':48}]}}) as mock:
            games,n=fetch_library('key','sid',{'123':{'name':'Manual title','minutes':12}})
            self.assertEqual(n,1)
            self.assertEqual({g['appid'] for g in games},{123,4911360})
            self.assertEqual(mock.call_args.kwargs['skip_unvetted_apps'],0)
            self.assertEqual(mock.call_args.kwargs['include_free_sub'],1)
    def test_single_game_name(self):
        from unittest.mock import patch
        from tracker import scan_one
        responses=[{'game':{'gameName':'Lockey','availableGameStats':{'achievements':[{'name':str(i)} for i in range(15)]}}},{'achievementpercentages':{'achievements':[{'name':str(i)} for i in range(15)]}},{'playerstats':{'success':True,'achievements':[{'apiname':str(i),'achieved':int(i<11)} for i in range(15)]}}]
        with patch('tracker.api',side_effect=responses):
            r=scan_one({'appid':4911360,'name':'4911360'},'key','sid',{})
            self.assertEqual((r['name'],r['unlocked'],r['total'],r['remaining']),('Lockey',11,15,4))
class CollectionTests(unittest.TestCase):
    def test_collection_parse(self):
        import json
        from collections_reader import parse_collections
        def e(name,added,removed=[],**extra): return {'value':json.dumps(dict(name=name,added=added,removed=removed,**extra))}
        groups,skipped=parse_collections([['user-collections.one',e('一步之遥',[1,'2',2,3,-1,True],[3])],['user-collections.two',e('NOW',[2,4],filterSpec={'x':1})],['user-collections.deleted',dict(e('old',[5]),is_deleted=True)],['unrelated',e('secret',[8])],['user-collections.bad',{'value':'bad'}]])
        self.assertEqual(groups['user-collections.one']['ids'],[1,2]);self.assertTrue(groups['user-collections.two']['partial']);self.assertEqual(skipped,1);self.assertEqual(len(groups),2)
    def test_local_discovery(self):
        import tempfile,json
        from pathlib import Path
        from collections_reader import read_local_library,STEAM64_BASE
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'userdata/123/config/cloudstorage';p.mkdir(parents=True)
            (p/'cloud-storage-namespace-1.json').write_text(json.dumps([['user-collections.one',{'value':json.dumps({'name':'NOW','added':[4911360]})}]]))
            stats=Path(d)/'appcache/stats';stats.mkdir(parents=True);(stats/'UserGameStats_123_456.bin').touch();(stats/'UserGameStats_999_666.bin').touch()
            local=read_local_library(str(STEAM64_BASE+123),d)
            self.assertEqual(local['stats'],{456});self.assertEqual(local['groups']['user-collections.one']['ids'],[4911360])
    def test_merge(self):
        from collections_reader import merge_local
        games=merge_local([{'appid':1,'name':'game','playtime_forever':1}],{}, {'groups':{'g':{'name':'NOW','ids':[1,2]},'h':{'name':'一步之遥','ids':[2]}},'stats':{2,3}})
        m={g['appid']:g for g in games};self.assertEqual(set(m),{1,2,3});self.assertEqual(set(m[2]['groups']),{'NOW','一步之遥'});self.assertEqual(m[3]['library_source'],'本地成就缓存补录')
    def test_missing_file_preserves_groups(self):
        from collections_reader import merge_local
        g=merge_local([{'appid':1}],{'1':{'groups':['NOW']}},{'groups':None,'stats':set()})[0]
        self.assertEqual(g['groups'],['NOW'])
    def test_import_scan_no_achievement_requests(self):
        from unittest.mock import patch
        from tracker import run_scan,state
        prior=state.copy()
        try:
            state.update(steamid='',rows={},demo=False)
            with patch('tracker.resolve',return_value='76561197960265851'),patch('tracker.read_cache',return_value={}),patch('tracker.fetch_library',return_value=([{'appid':1,'name':'one'}],1)),patch('tracker.read_local_library',return_value={'groups':{'g':{'name':'NOW','ids':[1,2],'partial':False}},'stats':{3}}),patch('tracker.persist'),patch('tracker.scan_one') as scan:
                run_scan('key','profile','import');scan.assert_not_called();self.assertEqual(len(state['rows']),3);self.assertEqual(state['rows']['2']['groups'],['NOW']);self.assertEqual(state['rows']['2']['status'],'pending');self.assertEqual(state['library_api_count'],1)
        finally: state.clear();state.update(prior)
if __name__=='__main__':unittest.main()
