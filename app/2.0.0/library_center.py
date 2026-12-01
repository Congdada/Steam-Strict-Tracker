"""Persistent library settings and group history; never write to Steam directories."""
import json, os, shutil, time
from pathlib import Path
from collections_reader import read_local_library, collection_file, changes
from app_metadata import read_appinfo
from type_overrides import set_detected

def data_directory(root):
    override=os.environ.get('STEAM_TRACKER_DATA_DIR')
    p=Path(override) if override else Path(os.environ.get('LOCALAPPDATA') or (Path.home()/'.local/share'))/'SteamStrictTracker'/'data'
    p.mkdir(parents=True,exist_ok=True)
    return p

def migrate(src,dest):
    src=Path(src); dest=Path(dest); copied=0
    if not src.is_dir() or src.resolve()==dest.resolve(): return 0
    for f in src.glob('*.json'):
        if not (f.stem.isdigit() and len(f.stem)==17): continue
        try:
            rows=json.loads(f.read_text(encoding='utf-8-sig'))
            if not isinstance(rows,dict) or any(not str(k).isdigit() or not isinstance(v,dict) or str(v.get('id'))!=str(k) for k,v in rows.items()): continue
            to=dest/f.name
            if not to.exists(): shutil.copyfile(f,to);copied+=1
            else:
                current=load_json(to,{})
                if not isinstance(current,dict): continue
                changed=False
                for k,v in rows.items():
                    if k not in current or current[k].get('status')=='pending' and v.get('status')!='pending':
                        current[k]=dict(v,**{field:current[k][field] for field in ('groups','app_type','type_source','type_override','detected_type','detected_type_source') if k in current and field in current[k]});changed=True
                if changed:
                    backup=to.with_suffix('.pre_migration.bak')
                    if not backup.exists(): shutil.copyfile(to,backup)
                    save_json(to,current);copied+=1
        except (OSError,ValueError): continue
    last=src/'last_profile.txt'
    if not (dest/'last_profile.txt').exists() and last.exists():
        sid=last.read_text().strip()
        if sid.isdigit() and len(sid)==17 and (dest/(sid+'.json')).exists(): (dest/'last_profile.txt').write_text(sid)
    return copied

def load_json(p,default):
    try: return json.loads(p.read_text(encoding='utf-8'))
    except (OSError,ValueError): return default

def save_json(p,obj):
    tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps(obj,ensure_ascii=False),encoding='utf-8');os.replace(tmp,p)

def apply_groups(rows,groups,stats):
    members={}
    for k,g in groups.items():
        for a in g['ids']: members.setdefault(str(a),[]).append(g['name'])
    for k in set(members)|set(map(str,stats)):
        if k not in rows: rows[k]={'id':int(k),'name':k,'status':'pending','note':'尚未扫描','library_source':'本地收藏补录' if k in members else '本地成就缓存补录'}
    for k,r in rows.items(): r['groups']=sorted(set(members.get(k,[])))

def metadata(rows,root):
    if not root: return '未找到 Steam 本地元数据'
    try: info=read_appinfo(root/'appcache/appinfo.vdf',rows.keys())
    except (OSError,ValueError,OverflowError): return '本地 appinfo 不可读或格式不支持；未知类型可用商店核验'
    for aid,d in info.items():
        r=rows[str(aid)]
        if d.get('app_type')!='unknown': set_detected(r,d['app_type'],d['type_source'])
        if d.get('name') and (not r.get('name') or r['name']==str(aid)): r['name']=d['name']
    return f'本地 appinfo 已读取 {len(info)} 个应用元数据'
