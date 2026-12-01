# -*- coding: utf-8 -*-
"""Steam Strict Tracker — read-only local dashboard, Python 3.10+ standard library."""
import html, csv, io, json, os, re, secrets, threading, time, urllib.parse, urllib.request, urllib.error, webbrowser, sys
from pathlib import Path
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor, as_completed
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from collections_reader import read_local_library, merge_local, local_accounts, collection_file, changes
from library_center import data_directory, migrate, load_json, save_json, apply_groups, metadata
from app_metadata import store_type
from type_overrides import correct, set_detected, apply_type, TYPES
from release_tools import VERSION, accounts, valid_sid, check_update, https_url
from desktop_bridge import publish_ready, publish_event, watch_shutdown, new_missing_count

ROOT=Path(__file__).resolve().parent
DATA=data_directory(ROOT)
BASE='https://api.steampowered.com/'
TOKEN=secrets.token_urlsafe(24)
lock=threading.RLock(); rate_lock=threading.Lock(); stop=threading.Event()
last_request=0.0
state={'running':False,'done':0,'total':0,'message':'尚未同步。可先试扫 CK3。','steamid':'','rows':{},'demo':False}

class SteamError(Exception):
    def __init__(self,msg,code=None): super().__init__(msg); self.code=code

def now(): return datetime.now(timezone.utc).isoformat(timespec='seconds')
def api(path, **params):
    global last_request
    url=BASE+path+'/?'+urllib.parse.urlencode(params)
    for attempt in range(3):
        if stop.is_set(): raise SteamError('扫描已停止')
        with rate_lock:
            delay=max(0,0.34-(time.monotonic()-last_request)); time.sleep(delay); last_request=time.monotonic()
        try:
            req=urllib.request.Request(url,headers={'User-Agent':'SteamStrictTracker/'+VERSION,'Accept':'application/json'})
            with urllib.request.urlopen(req, timeout=25) as r: return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code not in (429,500,502,503,504): raise SteamError('Steam HTTP '+str(e.code),e.code) from None
            if attempt==2: raise SteamError('Steam 限流或服务异常 HTTP '+str(e.code),e.code) from None
            stop.wait(min(30,3*(2**attempt)))
        except (OSError, ValueError) as e:
            if attempt==2: raise SteamError('Steam 网络请求失败（检查网络或代理）') from None
            stop.wait(2**attempt)
    raise SteamError('请求失败')

def resolve(profile,key):
    profile=profile.strip().rstrip('/')
    if profile.isdigit() and len(profile)==17: return profile
    if '://' in profile:
        u=urllib.parse.urlparse(profile)
        if u.hostname!='steamcommunity.com': raise SteamError('请输入 steamcommunity.com 个人资料地址')
        p=u.path.strip('/').split('/')
        if len(p)<2 or p[0] not in ('id','profiles'): raise SteamError('个人资料链接格式不正确')
        profile=p[1]
        if p[0]=='profiles' and profile.isdigit() and len(profile)==17: return profile
    if not re.fullmatch(r'[A-Za-z0-9_\-]{1,64}',profile): raise SteamError('自定义 Steam ID 格式不正确')
    r=api('ISteamUser/ResolveVanityURL/v1',key=key,vanityurl=profile).get('response',{})
    if r.get('success')!=1: raise SteamError('无法解析个人资料，请检查 Steam ID')
    return str(r['steamid'])

def file_for(sid): return DATA/(sid+'.json')
def read_cache(sid):
    try:
        with file_for(sid).open(encoding='utf-8') as f: rows=json.load(f)
        for row in rows.values():
            if row.get('version')!=2 and row.get('status')=='ok':
                row['baseline_ids']=row.get('ids',[])
                row['ever_complete']=bool(row.get('ever_complete') or row.get('remaining')==0)
                row.update(status='review',stale=True,note='V1.0 历史记录，需重新扫描确认')
        return rows
    except (OSError,ValueError): return {}
def persist():
    with lock:
        sid=state['steamid']
        if not sid or state['demo']: return
        dest=file_for(sid); tmp=dest.with_suffix('.tmp')
        tmp.write_text(json.dumps(state['rows'],ensure_ascii=False),encoding='utf-8'); os.replace(tmp,dest)
        (DATA/'last_profile.txt').write_text(sid,encoding='utf-8')

def settings(): return load_json(DATA/'preferences.json',{})
def collection_state(sid): return DATA/(sid+'.collections.json')
def load_collections(sid):
    c=load_json(collection_state(sid),{})
    for k in ('collections','collection_log','collections_at','collections_status','metadata_status','steam_root','library_api_count','library_extra_count','local_extra_count','collection_signature'):
        state.pop(k,None)
    state.update(collections=c.get('groups',{}),collection_log=c.get('log',[]),collections_at=c.get('at'),steam_root=c.get('root',''))
    state['collections_names']=sorted({g['name'] for g in state['collections'].values()})
    state['collections_partial']=[g['name'] for g in state['collections'].values() if g['partial']]

def sync_collections(sid,root='',force=False):
    if state.get('demo'): return
    p,steam=collection_file(sid,root)
    if not p:
        with lock:
            if sid==state['steamid']: state['collections_status']='未找到该账户的本地收藏文件；请指定 Steam 安装目录。'
        return
    try: signature=(str(p),p.stat().st_mtime_ns,p.stat().st_size)
    except OSError: return
    with lock:
        if sid!=state['steamid']: return
        if not force and signature==state.get('collection_signature'): return
    local=read_local_library(sid,root)
    with lock:
        if sid!=state['steamid'] or state['demo']: return
        if local.get('groups') is None:
            state['collections_status']=local.get('error','收藏同步失败；保留上次有效结果');return
        g=local['groups']; old=state.get('collections',{}); log=state.get('collection_log',[])
        diff=changes(old,g)
        if diff: log=([dict(d,at=now()) for d in diff]+log)[:300]
        apply_groups(state['rows'],g,local.get('stats',set()))
        state.update(collections=g,collection_log=log,collections_at=now(),collections_status='本地收藏已同步',collections_names=sorted({x['name'] for x in g.values()}),collections_partial=[x['name'] for x in g.values() if x['partial']],steam_root=str(steam),collection_signature=signature)
        state['metadata_status']=metadata(state['rows'],steam)
        save_json(collection_state(sid),{'groups':g,'log':log,'at':state['collections_at'],'root':str(steam)})
        persist()

def activate_local(sid,root=''):
    with lock:
        if state['steamid']!=sid or state['demo']:
            state.update(steamid=sid,rows=read_cache(sid),demo=False,collection_signature=None,done=0,total=0,message='已切换账户；显示该账户独立数据。')
            load_collections(sid)
        if root: state['steam_root']=root
    sync_collections(sid,root or state.get('steam_root',''),True)
    persist()

def watch_collections():
    while True:
        time.sleep(4)
        try:
            with lock: sid=state.get('steamid');root=state.get('steam_root','');demo_mode=state.get('demo')
            if sid and not demo_mode: sync_collections(sid,root)
        except Exception:
            with lock: state['collections_status']='自动同步暂时失败；保留已有结果，下次重试。'

def classify_unknown():
    try:
        with lock: ids=[k for k,r in state['rows'].items() if r.get('app_type','unknown')=='unknown']
        for k in ids:
            if stop.is_set(): break
            try: d=store_type(k)
            except Exception: d={}
            with lock:
                r=state['rows'].get(k)
                if d and r:
                    set_detected(r,d['app_type'],d['type_source'])
                    if r.get('name')==k and d.get('name'): r['name']=d['name']
                state['done']+=1;state['message']='核验应用类型：'+k
            if state['done']%20==0: persist()
            if stop.wait(1.5): break
    finally:
        try: persist()
        finally:
            with lock: state.update(running=False,message='类型核验结束；无法识别的项目仍保留在未知类型中。')

def count_result(game, schema, global_list, player, old=None, global_error='', player_error=''):
    """Deduplicate by API name, never trust a personal completion percentage."""
    row={'id':int(game['appid']),'name':game.get('name') or str(game['appid']),'minutes':game.get('playtime_forever',0),'at':now(), 'status':'ok','note':'','missing':[], 'total':None,'unlocked':None,'pct':None,'remaining':None,'personal_total':None,'personal_unlocked':None,'gap':False,'added':0,'lost':False,'schema_n':None,'global_n':None,'ids':[],'ever_complete':False,'explicit_locked':None,'unlisted':None,'pending_new_ids':[],'new_missing':0,'verified_unlocked_ids':[],'stale':False,'version':2,'audit':None}
    if not isinstance(schema,list):
        row.update(status='error',note='未能获取完整成就定义'); return row
    sm={a['name']:a for a in schema if isinstance(a,dict) and a.get('name')}
    gm={a['name']:a for a in global_list or [] if isinstance(a,dict) and a.get('name')}
    row.update(schema_n=len(sm),global_n=len(gm) if isinstance(global_list,list) else None)
    ids=set(sm)|set(gm)
    if not ids:
        if isinstance(global_list,list) and not global_list: row.update(status='none',total=0,note='两个官方接口均未列出成就')
        else: row.update(status='review',note='成就定义为空，全球接口无法核验')
        return row
    row.update(total=len(ids),ids=sorted(ids))
    notes=[]
    if global_error: notes.append('全球接口未核验：'+global_error)
    elif set(sm)!=set(gm): notes.append('定义与全球统计不一致；按并集暂计，可能含归档或未发布项')
    if not isinstance(player,list):
        row.update(status='error',note=player_error or '个人成就记录不可用'); return row
    pm={a['apiname']:a for a in player if isinstance(a,dict) and a.get('apiname')}
    if any(not isinstance(a,dict) or not a.get('apiname') or a.get('achieved') not in (0,1,False,True,'0','1') for a in player):
        row.update(status='error',note='个人接口返回格式异常，不计算完成率'); return row
    unlocked={k for k,v in pm.items() if v.get('achieved') in (1,True,'1')}
    actual=ids&unlocked; missing=ids-actual
    row.update(unlocked=len(actual),remaining=len(missing),pct=100*len(actual)/len(ids),personal_total=len(pm),personal_unlocked=len(unlocked),explicit_locked=len(missing&set(pm)),unlisted=len(missing-set(pm)),gap=bool(pm) and set(pm)==unlocked and bool(missing))
    if not pm: notes.append('个人接口返回空列表，无法确认未解锁状态')
    # A missing personal entry can be an unowned DLC; not blindly treat unknown API responses as zero.
    if unlocked-ids: notes.append('个人记录含总表之外成就（可能归档）')
    row['missing']=[{'id':k,'name':sm.get(k,{}).get('displayName') or pm.get(k,{}).get('name') or k,'desc':sm.get(k,{}).get('description') or pm.get(k,{}).get('description') or '', 'rarity':gm.get(k,{}).get('percent'),'not_in_personal':k not in pm} for k in sorted(missing)]
    row['missing'].sort(key=lambda a: -(float(a['rarity']) if a['rarity'] is not None else -1))
    old=old or {}; prev_ids=set(old.get('ids',[]))
    # Only a verified prior snapshot is a baseline; preserve unresolved new IDs across refreshes.
    baseline=set(old.get('baseline_ids', old.get('ids',[]) if old.get('status')=='ok' else []))
    row['baseline_ids']=sorted(baseline)
    added_ids=(ids-baseline) if baseline else set()
    row['added']=len(added_ids)
    row['pending_new_ids']=sorted((set(old.get('pending_new_ids',[]))|added_ids)&missing)
    row['new_missing']=len(row['pending_new_ids'])
    row['ever_complete']=bool(old.get('ever_complete') or (old.get('status')=='ok' and old.get('remaining')==0))
    if notes: row['status']='review'; row['note']='；'.join(notes)
    row['audit']=old.get('audit')
    apply_audit(row)
    previous_unlocked=set(old.get('verified_unlocked_ids',[]))
    row['verified_unlocked_ids']=sorted(previous_unlocked)
    if (previous_unlocked & ids) - actual:
        row['status']='review'; row['note']=(row.get('note','')+'；' if row.get('note') else '')+'此前确认解锁的成就本次未返回为已解锁，需核验官方记录'
    if row['status']=='ok':
        row['baseline_ids']=sorted(ids)
        row['verified_unlocked_ids']=sorted(actual)
        if row['remaining']==0: row['ever_complete']=True
    row['lost']=row['ever_complete'] and row['remaining']>0
    return row

def apply_audit(row):
    # A locally noted official personal count is not a replacement for API IDs.
    audit=row.get('audit')
    row['audit_conflict']=bool(audit and row.get('personal_unlocked') is not None and audit['unlocked']>row['personal_unlocked'])
    if row['audit_conflict']:
        row['status']='review'
        row['note']=(row.get('note','')+'；' if row.get('note') else '')+'官方页面手工记录的已解锁数高于 API；暂不列入攻坚清单'
    return row

def preserve_on_failure(new,old):
    if new.get('status') in ('error','review') and new.get('pct') is None and old and old.get('pct') is not None:
        saved=dict(old); saved.update(status='review',stale=True,last_attempt=new.get('at',now()),note='本次读取失败：'+new.get('note','')+'；保留上次结果，不列入确认清单')
        return saved
    return new

def scan_one(game,key,sid,old):
    aid=int(game['appid']); schema=None; glob=None; player=None; ge=''; pe=''
    try:
        s=api('ISteamUserStats/GetSchemaForGame/v2',key=key,appid=aid,l='schinese').get('game')
        if isinstance(s,dict):
            schema=(s.get('availableGameStats') or {}).get('achievements',[])
            if s.get('gameName') and (not game.get('name') or game.get('name')==str(aid)):
                game=dict(game,name=s['gameName'])
        else: raise SteamError('成就定义未返回')
    except SteamError as e:
        r=count_result(game,None,None,None,old); r['note']=str(e); return r
    try:
        g=api('ISteamUserStats/GetGlobalAchievementPercentagesForApp/v2',gameid=aid).get('achievementpercentages',{})
        if isinstance(g.get('achievements'),list): glob=g['achievements']
        else: ge='未返回成就列表'
    except SteamError as e: ge='HTTP 400' if e.code==400 else str(e)
    if schema or glob:
        try:
            p=api('ISteamUserStats/GetPlayerAchievements/v1',key=key,steamid=sid,appid=aid,l='schinese').get('playerstats',{})
            if p.get('success') is False: pe='个人记录不可用：'+str(p.get('error','请检查游戏隐私或是否玩过'))[:160]
            elif isinstance(p.get('achievements'),list): player=p['achievements']
            else: pe='个人接口未返回成就记录'
        except SteamError as e: pe=str(e)
    return count_result(game,schema,glob,player,old,ge,pe)

def fetch_library(key,sid,cache):
    # Include free licenses and apps still being vetted. Never discard previously
    # discovered titles simply because this enumeration omits them.
    r=api('IPlayerService/GetOwnedGames/v1',key=key,steamid=sid,include_appinfo=1,
          include_played_free_games=1,include_free_sub=1,skip_unvetted_apps=0).get('response',{})
    if not isinstance(r.get('games'),list):
        raise SteamError('游戏库未返回。请检查游戏隐私和 API Key。')
    by_id={str(g['appid']):dict(g) for g in r['games'] if isinstance(g,dict) and g.get('appid')}
    count=len(by_id)
    for k,prev in cache.items():
        if k not in by_id and k.isdigit():
            by_id[k]={'appid':int(k),'name':prev.get('name') or k,'playtime_forever':prev.get('minutes',0),'library_source':prev.get('library_source') or '历史或手动补录'}
    games=sorted(by_id.values(),key=lambda g:g.get('playtime_forever') or 0,reverse=True)
    return games,count

def run_scan(key,profile,mode,app_id=None,steam_root="",group_name="",scope='game'):
    outcome='failed'; new_apps=0; new_items=0
    try:
        sid=resolve(profile,key)
        with lock:
            if state['steamid']!=sid or state['demo']:
                state['rows']=read_cache(sid)
                load_collections(sid);state['collection_signature']=None
            state.update(steamid=sid,demo=False,message='读取游戏库…')
            cache=dict(state['rows'])
        if steam_root: state['steam_root']=steam_root
        if mode in ('ck3','hamster','single'):
            aid=1158310 if mode=='ck3' else 1442670 if mode=='hamster' else app_id
            prev=cache.get(str(aid),{})
            name=prev.get('name') or {1158310:'Crusader Kings III',1442670:'Hamster Playground'}.get(aid,str(aid))
            games=[{'appid':aid,'name':name,'playtime_forever':prev.get('minutes',0),'groups':prev.get('groups',[])}]
        else:
            games,api_count=fetch_library(key,sid,cache)
            prior_count=len(games)
            try: local=read_local_library(sid,steam_root or state.get('steam_root',''))
            except (OSError,ValueError): local={'groups':None,'stats':set(),'error':'本地收藏读取失败；保留历史分组','found':False}
            games=merge_local(games,cache,local)
            with lock:
                state['local_extra_count']=len(games)-prior_count
                state['collections_status']=local.get('error') or ('本地收藏已读取'+(f'，{local.get("skipped")} 条收藏记录无法解析' if local.get('skipped') else ''))
                if local.get('groups') is not None:
                    state['collections_partial']=[g['name'] for g in local['groups'].values() if g['partial']]
                    state['collections_names']=sorted({g['name'] for g in local['groups'].values()})

                state['library_api_count']=api_count
                state['library_extra_count']=len(games)-api_count
                for g in games:
                    k=str(g['appid'])
                    if k not in state['rows']: state['rows'][k]={'id':g['appid'],'name':g.get('name',k),'minutes':g.get('playtime_forever'),'status':'pending','note':'尚未扫描','library_source':g.get('library_source','Steam 游戏库接口')}
                    state['rows'][k]['groups']=g.get('groups',[])
                    state['rows'][k]['library_source']=g.get('library_source','Steam 游戏库接口')
                cache=dict(state['rows'])
            try: sync_collections(sid,steam_root or state.get('steam_root',''),True)
            except (OSError,ValueError): pass
            with lock:
                cache=dict(state['rows'])
                for g in games:
                    r=cache.get(str(g['appid']),{});g['groups']=r.get('groups',g.get('groups',[]));g['app_type']=r.get('app_type','unknown')
            if mode=='import': games=[]
            elif mode=='group': games=[g for g in games if group_name in g.get('groups',[])]
            elif mode=='resume': games=[g for g in games if cache.get(str(g['appid']),{}).get('status') in (None,'pending','error','review')]
            elif mode=='played': games=[g for g in games if (g.get('playtime_forever') or 0)>0]
            elif mode=='watch': games=[g for g in games if (lambda r: r.get('ever_complete') or r.get('gap') or (r.get('pct') or 0)>=90)(cache.get(str(g['appid']),{}))]
            elif mode=='review': games=[g for g in games if cache.get(str(g['appid']),{}).get('status') in ('error','review')]
        if mode not in ('single','ck3','hamster','import'):
            allowed={'game':{'game'},'game_demo':{'game','demo'},'game_unknown':{'game','demo','unknown'},'all':None}.get(scope,{'game'})
            if allowed is not None: games=[g for g in games if g.get('app_type','unknown') in allowed]
        with lock: state.update(total=len(games),done=0,message='正在读取成就定义和个人记录…')
        # Small batches avoid submitting thousands of jobs at once; cancellation is cooperative.
        with ThreadPoolExecutor(max_workers=4) as pool:
            for start in range(0,len(games),16):
                if stop.is_set(): break
                batch=games[start:start+16]
                jobs={pool.submit(scan_one,g,key,sid,cache.get(str(g['appid']),{})):g for g in batch}
                for f in as_completed(jobs):
                    g=jobs[f]
                    if stop.is_set(): continue
                    try: row=f.result()
                    except Exception: row={'id':g['appid'],'name':g.get('name',str(g['appid'])),'status':'error','note':'读取异常，请重试','at':now()}
                    with lock:
                        row=preserve_on_failure(row,cache.get(str(g['appid']),{}))
                        delta=new_missing_count(cache.get(str(g['appid']),{}),row)
                        if delta: new_apps+=1;new_items+=delta
                        current=state['rows'].get(str(g['appid']),{})
                        row['groups']=current.get('groups',g.get('groups',[]))
                        for field in ('app_type','type_source','detected_type','detected_type_source','type_override'):
                            if field in current: row[field]=current[field]
                        row['library_source']=g.get('library_source','单款补录' if mode in ('single','ck3','hamster') else 'Steam 游戏库接口')
                        state['rows'][str(g['appid'])]=row; state['done']+=1; state['message']='最近扫描：'+row['name']
                persist()
        with lock: state['message']='已停止，可选择继续扫描。' if stop.is_set() else (('已导入游戏库与收藏，未执行成就扫描。' if mode=='import' else ('本轮没有符合扫描范围的应用。请核验未知类型或调整扫描类型。' if not games else '本轮扫描结束。请检查待核验和读取失败项目。'))+(f' 游戏库接口返回 {api_count} 款，历史及本地补录 {state.get("library_extra_count",0)} 款，其中本轮本地新发现 {state.get("local_extra_count",0)} 款。' if mode not in ('single','ck3','hamster') else ''))
        outcome='stopped' if stop.is_set() else 'complete'
    except Exception as e:
        outcome='stopped' if stop.is_set() else 'failed'
        with lock: state['message']=str(e) if isinstance(e,SteamError) else '扫描异常，请检查网络后重试。'
    finally:
        try: persist()
        except OSError:
            with lock: state['message']+=' 本地保存失败，请检查目录权限。'
        with lock:
            state['running']=False
            publish_event(outcome,mode,state.get('done',0),state.get('total',0),new_apps,new_items)

def demo():
    out={}
    for aid,name,a,b,p in [(1158310,'Crusader Kings III (demo)',90,100,90),(394360,'Hearts of Iron IV (demo)',45,50,50),(529340,'Victoria 3 (demo)',19,20,20),(1942280,'Brotato (demo)',40,40,40),(1442670,'Hamster Playground (demo)',12,15,15)]:
        schema=[{'name':f'demo_{i}','displayName':f'演示成就 {i+1}'} for i in range(b)]
        row=count_result({'appid':aid,'name':name},schema,schema,[{'apiname':f'demo_{i}','achieved':int(i<a)} for i in range(p)])
        row.update(note='示例数据，非实时账户扫描；成就名称为占位。',status='ok',demo=True)
        row['app_type']='game'; row['groups']=['Strategy (demo)'] if aid in (1158310,394360,529340) else ['Other (demo)']
        out[str(aid)]=row
    return out

def safe_csv(v):
    if isinstance(v,str) and v.startswith(('=','+','-','@','\t','\r')): return "'"+v
    return v

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def send(self,obj,kind='application/json; charset=utf-8',code=200,extra=None):
        body=obj if isinstance(obj,bytes) else json.dumps(obj,ensure_ascii=False).encode('utf-8')
        self.send_response(code); self.send_header('Content-Type',kind); self.send_header('Content-Length',str(len(body))); self.send_header('Cache-Control','no-store'); self.send_header('X-Content-Type-Options','nosniff'); self.send_header('Referrer-Policy','no-referrer'); self.send_header('X-Frame-Options','DENY')
        for k,v in (extra or {}).items(): self.send_header(k,v)
        self.end_headers(); self.wfile.write(body)
    def trusted(self): return self.headers.get('Host')==f'127.0.0.1:{self.server.server_port}' and self.headers.get('X-Tracker-Token')==TOKEN
    def do_GET(self):
        if self.headers.get('Host')!=f'127.0.0.1:{self.server.server_port}': return self.send({'error':'Invalid host'},code=403)
        path=urllib.parse.urlsplit(self.path).path
        if path=='/favicon.ico': return self.send((ROOT/'sst.ico').read_bytes(),'image/x-icon')
        if path=='/logo.png': return self.send((ROOT/'logo.png').read_bytes(),'image/png')
        if path=='/manifest.webmanifest': return self.send((ROOT/'manifest.webmanifest').read_bytes(),'application/manifest+json; charset=utf-8')
        if path=='/logo.svg': return self.send((ROOT/'logo.svg').read_bytes(),'image/svg+xml; charset=utf-8')
        if path=='/':
            lang=urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get('lang',['zh'])[0]
            changes=(ROOT/('CHANGELOG.en.md' if lang=='en' else 'CHANGELOG.md')).read_text(encoding='utf-8')
            history=''.join('<p>'+html.escape(line[2:])+'</p>' for line in changes.splitlines() if line.startswith('- '))
            page=(ROOT/('dashboard_en.html' if lang=='en' else 'dashboard.html')).read_text(encoding='utf-8')
            return self.send(page.replace('__TOKEN__',TOKEN).replace('__SST_VERSION__',html.escape(VERSION)).replace('__SST_CHANGELOG__',history).encode(),'text/html; charset=utf-8')
        if not self.trusted(): return self.send({'error':'Unauthorized'},code=403)
        if path=='/state':
            with lock:
                data={k:v for k,v in state.items() if k not in ('rows','collection_signature','collections')};data['collection_counts']={g['name']:len(g['ids']) for g in state.get('collections',{}).values()};data['collection_members']={n:sorted({int(a) for g in state.get('collections',{}).values() if g['name']==n for a in g['ids']}) for n in data['collection_counts']};data['collection_counts']={n:len(v) for n,v in data['collection_members'].items()};data['data_dir']=str(DATA);data['local_accounts']=local_accounts(state.get('steam_root','')); data['accounts']=accounts(DATA,state.get('steam_root','')); data['version']=VERSION; data['preferences']=settings(); data['rows']=[{k:v for k,v in r.items() if k not in ('ids','missing','baseline_ids','pending_new_ids','verified_unlocked_ids')} for r in state['rows'].values()]
            return self.send(data)
        if path=='/guide':
            return self.send((ROOT/'README.md').read_bytes(),'text/plain; charset=utf-8')
        if path.startswith('/detail/'):
            with lock: r=state['rows'].get(path.split('/')[-1],{})
            return self.send(r)
        if path=='/export':
            with lock: rows=list(state['rows'].values()); is_demo=state['demo']; export_sid=state['steamid']
            s=io.StringIO(); w=csv.writer(s); w.writerow(['游戏','AppID','已解锁','全部成就','严格完成率%','剩余','个人返回成就数','个人返回已解锁','隐藏缺口候选','历史全成就后缺口','本轮新增定义','尚未完成新增成就','个人明确未解锁','个人未列出','旧数据','官方页面人工记录已解锁','官方页面人工记录总数','状态','说明','扫描时间','Steam全球成就','个人成就','是否演示','Steam收藏分组','游戏发现来源','应用类型','类型来源','手动类型','自动识别类型'])
            for r in sorted(rows,key=lambda r:r.get('pct') if r.get('pct') is not None else -1,reverse=True):
                aid=r['id']; w.writerow([safe_csv(r.get('name','')),aid,r.get('unlocked'),r.get('total'),round(r['pct'],4) if r.get('pct') is not None else '',r.get('remaining'),r.get('personal_total'),r.get('personal_unlocked'),r.get('gap',False),r.get('lost',False),r.get('added',0),r.get('new_missing',0),r.get('explicit_locked'),r.get('unlisted'),r.get('stale',False),(r.get('audit') or {}).get('unlocked'),(r.get('audit') or {}).get('total'),r['status'],safe_csv(r.get('note','')),r.get('at',''),f'https://steamcommunity.com/achievements/{aid}',f'https://steamcommunity.com/profiles/{export_sid}/achievements/{aid}' if export_sid else '',is_demo,safe_csv('；'.join(r.get('groups',[]))),safe_csv(r.get('library_source','')),r.get('app_type','unknown'),safe_csv(r.get('type_source','')),r.get('type_override',''),r.get('detected_type','')])
            return self.send(s.getvalue().encode('utf-8-sig'),'text/csv; charset=utf-8')
        return self.send({'error':'Not found'},code=404)
    def do_POST(self):
        if not self.trusted(): return self.send({'error':'Unauthorized'},code=403)
        try:
            n=int(self.headers.get('Content-Length','0')); assert 0<=n<=8192; body=json.loads(self.rfile.read(n) or b'{}')
        except Exception: return self.send({'error':'请求无效'},code=400)
        if self.path=='/preferences':
            with lock:
                pref=settings()
                if body.get('language') in ('zh','en'): pref['language']=body['language']
                if 'manifest' in body:
                    url=str(body['manifest']).strip()
                    try:
                        if url: https_url(url)
                    except ValueError: return self.send({'error':'Invalid HTTPS manifest URL'},code=400)
                    pref['manifest']=url
                if type(body.get('auto_update')) is bool: pref['auto_update']=body['auto_update']
                if valid_sid(body.get('sid','')) and type(body.get('client_count')) is int and 0<=body['client_count']<=100000:
                    pref.setdefault('client_counts',{})[body['sid']]=body['client_count']
                save_json(DATA/'preferences.json',pref)
            return self.send({'ok':True})
        if self.path=='/accounts':
            return self.send({'accounts':accounts(DATA,str(body.get('steam_root',''))[:500])})
        if self.path=='/updates':
            try: return self.send(check_update(str(body.get('url',''))))
            except Exception: return self.send({'error':'Update check failed. Verify HTTPS URL, manifest and connection.'},code=400)
        with lock:
            if self.path=='/stop': stop.set(); return self.send({'ok':True})
            if state['running']: return self.send({'error':'当前正在扫描'},code=409)
            if self.path=='/switch':
                sid=str(body.get('sid','')).strip();root=str(body.get('steam_root',''))[:500]
                if not valid_sid(sid): return self.send({'error':'Invalid SteamID64'},code=400)
                known={a['sid']:a for a in accounts(DATA,root)}
                if sid not in known: return self.send({'error':'Unknown local or cached account. Use API scan to add an online account.'},code=400)
                activate_local(sid,known[sid]['root'] or root);return self.send({'ok':True})
            if self.path=='/local':
                root=str(body.get('steam_root',''))[:500];sid=str(body.get('sid','')).strip() or state.get('steamid','')
                local=local_accounts(root)
                if not sid and len(local)==1: sid=next(iter(local))
                if not sid or not valid_sid(sid) or sid not in local: return self.send({'error':'未识别对应本地账户；请先用 API 同步，或输入 SteamID64 与正确 Steam 目录。'},code=400)
                activate_local(sid,root);return self.send({'ok':True})
            if self.path=='/migrate':
                if state['demo']: return self.send({'error':'请退出演示后再迁移'},code=400)
                src=Path(str(body.get('path','')).strip().strip('"'))
                if not src.is_dir(): return self.send({'error':'旧 data 文件夹不存在'},code=400)
                n=migrate(src,DATA)
                try:
                    sid=(DATA/'last_profile.txt').read_text().strip()
                    if sid.isdigit() and len(sid)==17 and not state['steamid']: state.update(steamid=sid,rows=read_cache(sid));load_collections(sid)
                    elif state['steamid'] and n: state['rows']=read_cache(state['steamid']);sync_collections(state['steamid'],state.get('steam_root',''),True)
                except OSError: pass
                state['message']=f'迁移完成：导入/补齐 {n} 个账户数据库；已有有效记录不覆盖。';return self.send({'ok':True})
            if self.path=='/classify':
                if state['demo'] or not state['steamid']: return self.send({'error':'请先同步真实游戏库'},code=400)
                stop.clear();state.update(running=True,done=0,total=sum(r.get('app_type','unknown')=='unknown' for r in state['rows'].values()),message='使用 Steam 商店核验未知类型…')
                threading.Thread(target=classify_unknown,daemon=True).start();return self.send({'ok':True})
            if self.path=='/demo':
                for k in ('collections_names','collections_partial','collections_status','local_extra_count','library_api_count','library_extra_count'): state.pop(k,None)
                state.update(rows=demo(),demo=True,collections={},collection_log=[],collections_at=None,message='演示模式：仅展示示例数据，不是账户同步结果。',done=0,total=0); return self.send({'ok':True})
            if self.path=='/type-override':
                if state['demo'] or not state['steamid']: return self.send({'error':'Select a real account first'},code=400)
                if str(body.get('sid',''))!=state['steamid']: return self.send({'error':'Account changed; refresh and try again'},code=409)
                row=state['rows'].get(str(body.get('id','')))
                if row is None: return self.send({'error':'App not found'},code=404)
                typ=body.get('type')
                if typ is not None and (not isinstance(typ,str) or typ not in TYPES): return self.send({'error':'Invalid app type'},code=400)
                correct(row,typ);persist();return self.send({'ok':True})
            if self.path=='/audit':
                if state['demo']: return self.send({'error':'演示记录不允许保存核验'},code=400)
                aid=str(body.get('id','')); row=state['rows'].get(aid)
                if row is None: return self.send({'error':'游戏不存在'},code=404)
                if body.get('clear') is True: row['audit']=None; row['audit_conflict']=False
                else:
                    a,b=body.get('unlocked'),body.get('total')
                    if type(a) is not int or type(b) is not int or not 0<=a<=b<=100000: return self.send({'error':'请输入有效的已解锁数及总数'},code=400)
                    row['audit']={'unlocked':a,'total':b,'at':now()}
                    apply_audit(row)
                persist(); return self.send({'ok':True})
            if self.path=='/scan':
                key=str(body.get('key','')).strip(); profile=str(body.get('profile','')).strip(); mode=body.get('mode')
                if not re.fullmatch(r'[A-Fa-f0-9]{32}',key): return self.send({'error':'请输入有效的 32 位 Steam Web API Key'},code=400)
                app_id=body.get('app_id')
                if mode=='single' and (type(app_id) is not int or not 0<app_id<2**32): return self.send({'error':'请输入有效 AppID'},code=400)
                if mode not in ('all','resume','played','ck3','hamster','single','watch','review','import','group') or not profile: return self.send({'error':'请选择扫描范围并填写 Steam ID'},code=400)
                steam_root=str(body.get('steam_root',''))[:500]; group_name=str(body.get('group_name',''))[:500]
                if mode=='group' and not group_name: return self.send({'error':'请先选择一个收藏分组'},code=400)
                stop.clear(); state.update(running=True,done=0,total=0,message='正在连接 Steam…')
                threading.Thread(target=run_scan,args=(key,profile,mode,app_id,steam_root,group_name,str(body.get('scope','game'))),daemon=True).start(); return self.send({'ok':True})
        return self.send({'error':'Not found'},code=404)

def main():
    guard=(DATA/'running.lock').open('a+b')
    if os.name=='nt':
        import msvcrt
        guard.seek(0,2)
        if guard.tell()==0: guard.write(b'0');guard.flush()
        guard.seek(0)
        try: msvcrt.locking(guard.fileno(),msvcrt.LK_NBLCK,1)
        except OSError: print('Another Tracker instance is running. Close it first.',flush=True);raise SystemExit(23)
    else:
        import fcntl
        try: fcntl.flock(guard.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError: print('Another Tracker instance is running.',flush=True);raise SystemExit(23)
    migrate(ROOT/'data',DATA)
    try:
        sid=(DATA/'last_profile.txt').read_text().strip()
        if sid.isdigit() and len(sid)==17: state.update(steamid=sid,rows=read_cache(sid),message='已载入本地历史结果；重新扫描可更新。');load_collections(sid)
    except OSError: pass
    try:
        known=accounts(DATA,state.get('steam_root',''))
        sid=state.get('steamid') or (known[0]['sid'] if len(known)==1 else '')
        if sid: activate_local(sid,state.get('steam_root',''))
    except Exception: state['collections_status']='启动同步失败，仍可手动刷新。'
    threading.Thread(target=watch_collections,daemon=True).start()
    server=ThreadingHTTPServer(('127.0.0.1',0),Handler); url=f'http://127.0.0.1:{server.server_port}/?lang='+('en' if settings().get('language')=='en' else 'zh')
    if os.environ.get('SST_DESKTOP_SESSION'):
        publish_ready(url)
        threading.Thread(target=watch_shutdown,args=(server,stop,lambda:state['running']),daemon=True).start()
    else:
        print('Steam Strict Tracker | '+url+'\nKeep this window open. Ctrl+C to close.')
        webbrowser.open(url)
    try: server.serve_forever()
    except KeyboardInterrupt: stop.set()
    finally: server.server_close();guard.close()
if __name__=='__main__': main()
