"""Read-only Steam appinfo v39–41 metadata. Unknown formats remain unknown."""
import mmap, struct, urllib.request, json
from pathlib import Path

def kind(value):
    s=str(value or '').strip().lower()
    return {'game':'game','demo':'demo','application':'software','software':'software','tool':'tool','music':'music','soundtrack':'music','video':'video','dlc':'dlc','mod':'mod','beta':'beta','advertising':'other','hardware':'other','series':'other','episode':'video'}.get(s,'unknown')

def read_appinfo(path, wanted):
    wanted=set(map(int,wanted)); result={}
    if not wanted: return result
    with Path(path).open('rb') as f, mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as b:
        u32=lambda p: struct.unpack_from('<I',b,p)[0]
        magic=u32(0)
        if magic not in (0x07564427,0x07564428,0x07564429): raise ValueError('不支持的 appinfo 格式')
        table=None; pos=8; end=len(b)
        if magic==0x07564429:
            off=struct.unpack_from('<q',b,8)[0]; pos=16
            if not pos<=off<len(b)-4: raise ValueError('字符串表无效')
            end=off; n=u32(off); off+=4; table=[]
            if n>10000000: raise ValueError('字符串表过大')
            for _ in range(n):
                q=b.find(b'\0',off)
                if q<0: raise ValueError('字符串表损坏')
                table.append(b[off:q].decode('utf-8','replace')); off=q+1
        def cstr(p,lim):
            q=b.find(b'\0',p,lim)
            if q<0: raise ValueError('字符串不完整')
            return b[p:q].decode('utf-8','replace'),q+1
        def walk(p,lim,depth=0):
            if depth>32: raise ValueError('嵌套过深')
            out={}
            while p<lim:
                t=b[p]; p+=1
                if t in (8,11): return out,p
                if table is None: k,p=cstr(p,lim)
                else:
                    if p+4>lim: raise ValueError('键索引不完整')
                    k=table[u32(p)];p+=4
                if t==0: v,p=walk(p,lim,depth+1)
                elif t==1: v,p=cstr(p,lim)
                elif t in (2,3,4,6): v=None;p+=4
                elif t in (7,10): v=None;p+=8
                else: raise ValueError('未知 KeyValues 类型')
                if p>lim: raise ValueError('记录越界')
                if k in ('appinfo','common','name','type'): out[k]=v
            raise ValueError('记录不完整')
        while pos+4<=end:
            aid=u32(pos)
            if not aid: break
            if pos+8>end: break
            size=u32(pos+4); start=pos+8; limit=start+size
            if size<40 or limit>end: break
            if aid in wanted:
                try:
                    kv,_=walk(start+(40 if magic==0x07564427 else 60),limit)
                    common=kv.get('appinfo',kv).get('common',{})
                    typ=kind(common.get('type'))
                    if typ!='unknown' or common.get('name'): result[aid]={'app_type':typ,'name':common.get('name'),'type_source':'Steam 本地 appinfo'}
                except (ValueError,IndexError,struct.error,AttributeError): pass
            pos=limit
    return result

def store_type(aid):
    url=f'https://store.steampowered.com/api/appdetails?appids={int(aid)}&l=schinese&filters=basic'
    req=urllib.request.Request(url,headers={'User-Agent':'SteamStrictTracker/1.4','Accept':'application/json'})
    with urllib.request.urlopen(req,timeout=12) as r: d=json.load(r).get(str(aid),{})
    if not d.get('success'): return {}
    data=d.get('data',{}); typ=kind(data.get('type'))
    return {'app_type':typ,'name':data.get('name'),'type_source':'Steam 商店资料'} if typ!='unknown' else {}
