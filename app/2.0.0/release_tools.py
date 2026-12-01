"""Generic release and account utilities. No credentials are stored or sent to update servers."""
import json, re, urllib.request, urllib.parse, os
from pathlib import Path
from collections_reader import local_accounts, steam_roots
VERSION=Path(__file__).with_name('VERSION').read_text(encoding='utf-8').strip()

def valid_sid(s):
    return bool(re.fullmatch(r'\d{17}',str(s))) and 0 < int(s)-76561197960265728 < 2**32

def accounts(data,custom=''):
    out={s:{'sid':s,'root':r,'label':s,'local':True} for s,r in local_accounts(custom).items() if valid_sid(s)}
    # loginusers.vdf only: extract public persona display name and SteamID, never AccountName or tokens.
    for root in steam_roots(custom):
        try: text=(root/'config/loginusers.vdf').read_text(encoding='utf-8-sig')
        except (OSError,UnicodeError): continue
        for sid,block in re.findall(r'"(\d{17})"\s*\{([^{}]*)\}',text,re.S):
            if not valid_sid(sid): continue
            m=re.search(r'"PersonaName"\s*"((?:\\.|[^"\\])*)"',block,re.I)
            rec=out.setdefault(sid,{'sid':sid,'root':str(root),'label':sid,'local':True})
            if m: rec['label']=m.group(1).replace('\\"','"')[:120] or sid
    for p in Path(data).glob('*.json'):
        if valid_sid(p.stem): out.setdefault(p.stem,{'sid':p.stem,'root':'','label':p.stem,'local':False})
    return sorted(out.values(),key=lambda r:(not r['local'],r['label'].casefold(),r['sid']))

def version_tuple(s):
    if not isinstance(s,str) or not re.fullmatch(r'\d{1,4}\.\d{1,4}\.\d{1,4}',s): raise ValueError('Invalid release version')
    return tuple(map(int,s.split('.')))

def https_url(s):
    p=urllib.parse.urlsplit(s)
    if p.scheme!='https' or not p.hostname or p.username or p.password or p.fragment or len(s)>1500: raise ValueError('Use an HTTPS URL without credentials or fragments')
    return s

def parse_manifest(doc):
    if not isinstance(doc,dict): raise ValueError('Invalid manifest')
    v=doc.get('version'); available=version_tuple(v)>version_tuple(VERSION)
    url=https_url(doc.get('download_url',''))
    return {'current':VERSION,'latest':v,'available':available,'download_url':url,'notes':str(doc.get('notes',''))[:2000]}

class HTTPSOnly(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        https_url(newurl)
        return super().redirect_request(req,fp,code,msg,headers,newurl)

def check_update(url):
    https_url(url)
    req=urllib.request.Request(url,headers={'User-Agent':'SteamStrictTracker/'+VERSION,'Accept':'application/json'})
    with urllib.request.build_opener(HTTPSOnly()).open(req,timeout=12) as r:
        https_url(r.geturl()); raw=r.read(65537)
    if len(raw)>65536: raise ValueError('Manifest exceeds 64 KB')
    return parse_manifest(json.loads(raw))
