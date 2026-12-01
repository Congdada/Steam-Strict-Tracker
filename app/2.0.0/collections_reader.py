"""Read-only local Steam collection discovery. No Steam credentials or files are written."""
import json, os, re
from pathlib import Path

STEAM64_BASE=76561197960265728

def steam_roots(custom=''):
    if custom.strip(): return [Path(custom.strip().strip('"'))]
    roots=[]
    if os.name=='nt':
        try:
            import winreg
            for hive,key in [(winreg.HKEY_CURRENT_USER,r'Software\Valve\Steam'),(winreg.HKEY_LOCAL_MACHINE,r'SOFTWARE\WOW6432Node\Valve\Steam'),(winreg.HKEY_LOCAL_MACHINE,r'SOFTWARE\Valve\Steam')]:
                try:
                    with winreg.OpenKey(hive,key) as k:
                        for name in ('SteamPath','InstallPath'):
                            try: roots.append(Path(winreg.QueryValueEx(k,name)[0]))
                            except OSError: pass
                except OSError: pass
        except ImportError: pass
    for env in ('ProgramFiles(x86)','ProgramFiles','ProgramW6432'):
        if os.environ.get(env): roots.append(Path(os.environ[env])/'Steam')
    roots += [Path.home()/'.local/share/Steam',Path.home()/'.steam/steam']
    return list(dict.fromkeys(roots))

def app_ids(items):
    if not isinstance(items,list): return set()
    out=set()
    for a in items:
        if isinstance(a,bool): continue
        if isinstance(a,dict): a=a.get('appid',a.get('appId',a.get('id')))
        if re.fullmatch(r'\d{1,10}',str(a)) and 0<int(a)<2**31: out.add(int(a))
    return out

def parse_collections(doc):
    """Steam cloud namespace is an array of [key, entry] pairs. Ignore unrelated keys."""
    if isinstance(doc,dict): entries=list(doc.items())
    elif isinstance(doc,list): entries=doc
    else: raise ValueError('无法识别收藏文件格式')
    groups={}; skipped=0
    for pair in entries:
        if not isinstance(pair,(tuple,list)) or len(pair)!=2: continue
        key,entry=pair
        if not isinstance(key,str) or not key.startswith('user-collections.') or not isinstance(entry,dict) or entry.get('is_deleted'): continue
        v=entry.get('value')
        try: c=json.loads(v) if isinstance(v,str) else v
        except (ValueError,TypeError): skipped+=1; continue
        if not isinstance(c,dict) or not isinstance(c.get('name'),str) or not c['name'].strip(): skipped+=1; continue
        name=c['name'].strip()
        # Dynamic filters are evaluated by Steam; explicit additions alone are not the full group.
        dynamic=any(bool(c.get(k)) for k in ('filter','filters','filterSpec','filter_spec','filterCriteria','dynamic','isDynamic','is_dynamic')) or any('filter' in str(k).lower() and bool(v) for k,v in c.items())
        ids=app_ids(c.get('added',[]))-app_ids(c.get('removed',[]))
        groups[key]={'id':key,'name':name,'ids':sorted(ids),'partial':dynamic}
    return groups,skipped

def read_local_library(sid,custom=''):
    account=int(sid)-STEAM64_BASE
    if not 0<account<2**32: raise ValueError('SteamID64 非个人账户')
    for root in steam_roots(custom):
        folder=root/'userdata'/str(account)
        cloud=folder/'config/cloudstorage/cloud-storage-namespace-1.json'
        if not folder.is_dir(): continue
        groups=None; skipped=0; error=''
        try:
            if cloud.stat().st_size>32*1024*1024: raise ValueError('收藏文件过大')
            groups,skipped=parse_collections(json.loads(cloud.read_text(encoding='utf-8-sig')))
            if skipped: groups=None; error='收藏文件部分记录损坏，保留上次有效分组。'
        except (OSError,ValueError) as e: error='收藏文件未找到或无法解析；原分组保留。'
        # Account-specific local Steam achievement/stat cache: discovery candidates, not proof of ownership.
        stats=set()
        for path in (root/'appcache/stats').glob(f'UserGameStats_{account}_*.bin'):
            m=re.fullmatch(rf'UserGameStats_{account}_(\d+)\.bin',path.name,re.I)
            if m and 0<int(m[1])<2**31: stats.add(int(m[1]))
        return {'found':True,'groups':groups,'stats':stats,'error':error,'skipped':skipped}
    return {'found':False,'groups':None,'stats':set(),'error':'未找到与当前 SteamID 匹配的本地账户；可填写 Steam 安装目录。','skipped':0}

def merge_local(games,cache,local):
    by={str(g['appid']):dict(g) for g in games}
    groups=local.get('groups')
    membership={}
    if groups is not None:
        for group in groups.values():
            for aid in group['ids']: membership.setdefault(str(aid),[]).append(group['name'])
    for k in set(membership)|{str(a) for a in local.get('stats',set())}:
        if k not in by:
            prev=cache.get(k,{})
            by[k]={'appid':int(k),'name':prev.get('name') or k,'playtime_forever':prev.get('minutes'), 'library_source':'本地成就缓存补录' if int(k) in local.get('stats',set()) else '本地收藏补录'}
    for k,g in by.items():
        g['groups']=sorted(set(membership.get(k,[]))) if groups is not None else cache.get(k,{}).get('groups',[])
    return sorted(by.values(),key=lambda g:g.get('playtime_forever') or 0,reverse=True)

def local_accounts(custom=''):
    found={}
    for root in steam_roots(custom):
        for p in (root/'userdata').glob('*/config/cloudstorage/cloud-storage-namespace-1.json'):
            a=p.parents[2].name
            if a.isdigit() and 0<int(a)<2**32: found[str(STEAM64_BASE+int(a))]=str(root)
    return found

def collection_file(sid,custom=''):
    account=int(sid)-STEAM64_BASE
    for root in steam_roots(custom):
        p=root/'userdata'/str(account)/'config/cloudstorage/cloud-storage-namespace-1.json'
        if p.is_file(): return p,root
    return None,None

def changes(old,new):
    result=[]
    for k in sorted(set(old)|set(new)):
        a,b=old.get(k),new.get(k)
        if a is None: result.append({'name':b['name'],'action':'新增分组','added':len(b['ids']),'removed':0})
        elif b is None: result.append({'name':a['name'],'action':'删除分组','added':0,'removed':len(a['ids'])})
        else:
            x,y=set(a['ids']),set(b['ids'])
            if a['name']!=b['name'] or x!=y or a.get('partial')!=b.get('partial'):
                result.append({'name':b['name'],'action':('重命名：'+a['name'] if a['name']!=b['name'] else '成员调整'),'added':len(y-x),'removed':len(x-y)})
    return result
