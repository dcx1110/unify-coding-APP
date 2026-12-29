"""Local, private adapter for the installed desktop service. No upstream code is bundled."""
import datetime
import fcntl
import getpass
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import sys
import tempfile
import threading
from contextlib import closing

if __package__:
    from . import activity
else:
    import activity

APP = Path('/Applications/AgentDeck.app')
LIB = APP / 'Contents/Resources/session_watch'
STORE = Path.home() / 'Library/Application Support/Unify Coding'
PREF = STORE / 'preferences.json'
if not (LIB/'desktop.py').is_file():
    raise RuntimeError("AgentDeck 1.6 is required for this local adapter")
sys.path.insert(0, str(LIB))
import desktop
import workspaces as ws
import ssh_login
from terminal_io import Terminal

def data(path):
    if not path.is_file():
        return {}
    result=json.loads(path.read_text())
    if not isinstance(result, dict):
        raise ValueError('工作区索引格式不匹配。')
    return result

def store(path, value):
    path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w',dir=path.parent,delete=False) as f:
        json.dump(value,f,ensure_ascii=False)
    os.replace(f.name,path)

def source(h):
    return ws.DATA/ws.profile_id(h)

def private(h):
    return STORE/ws.profile_id(h)

# Only this isolated service redirects GUI worker writes. The existing SSH helper
# continues to resolve its own Keychain service and authenticated control sockets.
ws.profile_dir=private

def seed(h):
    src, dest=source(h),private(h)
    if dest.exists():
        return
    with tempfile.TemporaryDirectory(dir=STORE) as td:
        tmp=Path(td)/'data'
        tmp.mkdir(mode=0o700)
        if src.is_dir():
            for filename in ('profile.json','extra.json','sessions.json','state.json'):
                f=src/filename
                if f.is_file():
                    store(tmp/filename,data(f))
            db=src/'delivery.sqlite3'
            if db.exists():
                with closing(sqlite3.connect(db.as_uri()+'?mode=ro',uri=True)) as orig:
                    with closing(sqlite3.connect(tmp/db.name)) as clone:
                        orig.backup(clone)
        os.rename(tmp,dest)

def index(h):
    where=private(h) if private(h).is_dir() else source(h)
    profile=data(where/'profile.json')
    specs={**data(where/'sessions.json'),**data(where/'extra.json')}
    prefs=profile.get('settings',{})
    state=data(where/'state.json')
    rows=[]
    for key,spec in specs.items():
        sid=spec.get('id')
        if not sid or spec.get('agent') not in ws.ENGINES:continue
        item=state.get(key,{})
        meta=prefs.get(sid,{})
        if meta.get('archived'):continue
        at=0
        try:
            value=item['messages'][-1]['at']
            at=datetime.datetime.fromisoformat(value.replace('Z','+00:00')).timestamp()
        except (KeyError,ValueError,IndexError,TypeError,AttributeError):
            pass
        rows.append(dict(id=sid,agent=spec['agent'],cwd=spec.get('cwd') or '~/',
                         name=meta.get('name') or spec.get('name') or spec['agent'],
                         group=meta.get('group',''),pinned=bool(meta.get('pinned')),updated=at))
    return {'managed':rows,'groups':profile.get('groupDirs',{})}

def inventory(hub):
    prefs=data(PREF)
    inv=hub.api({'op':'inventory'})
    excluded=activity.excluded_devices(prefs,ws.LOCAL)
    inv['removed']=[h['alias'] for h in inv['hosts'] if h['alias'] in excluded]
    inv['hosts']=[h for h in inv['hosts'] if h['alias'] not in excluded]
    if 'running' in inv:
        inv['running']=[r for r in inv['running'] if r.get('alias') not in excluded]
    for entry in inv['hosts']:
        h=hub.hosts[entry['alias']]
        uid=ws.profile_id(h)
        local=h['alias']==ws.LOCAL
        mark=ssh_login.status(ws.DATA/'ssh'/uid) if not local else None
        entry.update(id='local' if local else uid,local=local,
                     user=getpass.getuser() if local else (mark['target'][0] if mark else ''),
                     monitor=not local and uid not in prefs.get('hidden',[]),
                     **index(h))
    default=prefs.get('default')
    if not any(h['id']==default for h in inv['hosts']):
        default='local'
    return dict(inv,compat=True,theme=prefs.get('theme','auto'),default=default,
                account=getpass.getuser(), **activity.appearance(prefs))

def terminal(hub,h,cwd,agent,gpu=None):
    if not isinstance(cwd,str) or not cwd.startswith(('~/','/')) or len(cwd)>4096 or re.search(r'[\0-\x1f]',cwd):
        raise ValueError('请选择有效目录。')
    if gpu is not None and (type(gpu) is not int or not 0<=gpu<1024 or h['alias']==ws.LOCAL):
        raise ValueError('无效的 GPU 编号。')
    if h['alias']==ws.LOCAL:
        path=Path(cwd).expanduser().resolve()
        if not path.is_dir():raise ValueError('本地目录不存在。')
        args=['/bin/zsh','-l']
    else:
        import shlex
        ssh_login.ensure(h['alias'],ws.ssh_config(h),ws.socket_path(h))
        path=Path.home()
        target='"$HOME"/'+shlex.quote(cwd[2:]) if cwd.startswith('~/') else shlex.quote(cwd)
        if agent=='Shell':
            cmd='exec "$SHELL" -l'
        else:
            meta=hub.info[ws.profile_id(h)]
            executable=meta['paths'].get(agent)
            if not executable:raise ValueError('此设备未安装所选引擎。')
            cmd='exec '+shlex.quote(executable)
        prefix='export CUDA_VISIBLE_DEVICES='+str(gpu)+'; ' if gpu is not None else ''
        args=[*ws.ssh(h, True),'sh -c '+shlex.quote(ws.ENV+prefix+'cd '+target+' && '+cmd)]
    with hub.lock:
        if len(hub.terms)>=16:raise ValueError('请关闭一些终端后重试。')
        key=secrets.token_hex(14)
        info=dict(agent=agent,alias=h['alias'],cwd=cwd,id='')
        hub.terms[key]=(Terminal(args,str(path),100,30),info)
    return dict(info,key=key)

class Connector:
    def __init__(self,origin):
        self.origin=origin
        self.key=secrets.token_urlsafe(36)
        self.hub=desktop.Hub(origin)
        self.prepare=threading.Lock()
        self.legacy_lock=None

    def close(self):
        self.hub.close()
        if self.legacy_lock:
            self.legacy_lock.close()

    def reserve(self):
        # Older installations can still be running when the upgrade starts.
        if self.legacy_lock is not None:
            return
        lock=(STORE/'trial.lock').open('a')
        try:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            lock.close()
            raise ValueError('旧版 Unify Coding 仍在运行。请先保存工作并退出旧版，再打开图形会话。')
        self.legacy_lock=lock

    def perform(self,d):
        op=d['op']
        hub=self.hub
        if op=='inventory':
            return inventory(hub)
        if op=='preferences':
            with self.prepare:
                pref=data(PREF)
                activity.set_appearance(pref,d)
                activity.set_excluded(pref,d,hub.hosts,ws.LOCAL)
                if d.get('theme') in ('auto','light','dark'):pref['theme']=d['theme']
                if 'default' in d:
                    ids={'local'}|{ws.profile_id(h) for h in hub.hosts.values()}
                    if d['default'] not in ids:
                        raise ValueError('所选默认设备不可用。')
                    pref['default']=d['default']
                if 'monitor' in d:
                    host=hub.hosts[d['alias']]
                    hidden=set(pref.get('hidden',[]))
                    (hidden.discard if d['monitor'] else hidden.add)(ws.profile_id(host))
                    pref['hidden']=sorted(hidden)
                store(PREF,pref)
            return {}
        if op in ('size','close','input','read'):return hub.api(d)
        h=hub.hosts[d['alias']]
        if op=='recent':return index(h)
        if op=='activity':
            if h['alias']==ws.LOCAL:
                return activity.scan(Path.home())
            return activity.cached(private(h) if private(h).is_dir() else source(h))
        if op=='gpu' and ws.profile_id(h) in data(PREF).get('hidden',[]):
            raise ValueError('未启用此设备的资源监测。')
        if op=='workspace':
            with self.prepare:
                self.reserve()
                seed(h)
                return hub.api(dict(op=op,alias=h['alias']))
        if op=='shell':return terminal(hub,h,d['cwd'],'Shell',d.get('gpu'))
        if op=='launch' and d.get('gpu') is not None:
            if d.get('id'):raise ValueError('续接会话请保持原设备环境。')
            return terminal(hub,h,d['cwd'],d['agent'],d['gpu'])
        if op not in ('inspect','launch','login','keychain','gpu'):
            raise ValueError('不支持此操作。')
        return hub.api(d)
