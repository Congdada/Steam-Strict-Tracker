"""Private per-launch desktop IPC; no credentials, no public network listener."""
import json, os, time
from pathlib import Path

def session():
    p=os.environ.get('SST_DESKTOP_SESSION')
    return Path(p) if p else None

def publish_ready(url):
    p=session()
    if p:
        tmp=p/'ready.tmp'; tmp.write_text(url,encoding='utf-8'); os.replace(tmp,p/'ready.txt')

def publish_event(outcome,mode,done,total,new_apps,new_items):
    p=session()
    if not p: return
    try:
        # One writer (scan thread), one reader (desktop host). Never include account details/key.
        with (p/'events.jsonl').open('a',encoding='utf-8') as f:
            f.write(json.dumps(dict(outcome=outcome,mode=mode,done=done,total=total,new_apps=new_apps,new_items=new_items),ensure_ascii=True)+'\n')
    except OSError: pass

def new_missing_count(old,row):
    if row.get('status')!='ok' or row.get('stale') or not old.get('baseline_ids') and not old.get('ids'): return 0
    return len(set(row.get('pending_new_ids',[]))-set(old.get('pending_new_ids',[])))

def watch_shutdown(server,stop,is_running):
    p=session()
    if not p: return
    handle=None
    if os.name=='nt' and os.environ.get('SST_LAUNCHER_PID'):
        try:
            import ctypes
            from ctypes import wintypes
            k=ctypes.WinDLL('kernel32',use_last_error=True)
            k.OpenProcess.argtypes=[wintypes.DWORD,wintypes.BOOL,wintypes.DWORD]; k.OpenProcess.restype=wintypes.HANDLE
            k.WaitForSingleObject.argtypes=[wintypes.HANDLE,wintypes.DWORD]; k.WaitForSingleObject.restype=wintypes.DWORD
            k.CloseHandle.argtypes=[wintypes.HANDLE]; k.CloseHandle.restype=wintypes.BOOL
            handle=k.OpenProcess(0x00100000,False,int(os.environ['SST_LAUNCHER_PID']))
        except (OSError,ValueError): handle=None
    try:
        while not (p/'stop').exists():
            if handle and k.WaitForSingleObject(handle,0)==0: break
            time.sleep(.5)
    finally:
        if handle: k.CloseHandle(handle)
    stop.set()
    while is_running(): time.sleep(.25)
    server.shutdown()
