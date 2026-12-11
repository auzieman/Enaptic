"""APT transaction review through libapt (python3-apt); preview never commits. Debian/APT-only build.
Preview (unprivileged) and Apply (helper, under apt_pkg.SystemLock) mark the same request with the same code, so the
reviewed change set and the committed one come from one solver."""
import hashlib
import json
from pathlib import Path
import re

NAME=re.compile(r'[a-z0-9][a-z0-9+.-]*(?::[a-z0-9-]+)?\Z')

def validate_request(request):
    if not isinstance(request,dict) or set(request)-{'marks','upgrade_all'}:raise ValueError('Invalid preview request')
    marks=request.get('marks',[])
    if not isinstance(marks,list) or len(marks)>1000:raise ValueError('Invalid mark list')
    if not isinstance(request.get('upgrade_all',False),bool):raise ValueError('Invalid upgrade flag')
    seen=set()
    for mark in marks:
        if not isinstance(mark,dict) or set(mark)!={'name','action'}:raise ValueError('Invalid package mark')
        if not isinstance(mark['name'],str) or len(mark['name'])>255 or not NAME.fullmatch(mark['name']):raise ValueError('Invalid package name')
        if mark['action'] not in ('install','remove','upgrade'):raise ValueError('Unsupported action')
        if mark['name'] in seen:raise ValueError('Duplicate package mark')
        seen.add(mark['name'])
    return marks

def open_cache():
    import apt
    return apt.Cache()

def mark(cache,request):
    """apply the request's marks to an apt.Cache (full upgrade first, then explicit marks)"""
    marks=validate_request(request)
    with cache.actiongroup():
        if request.get('upgrade_all'):cache.upgrade(dist_upgrade=True)
        for m in marks:
            if m['name'] not in cache:raise ValueError('Package no longer available: '+m['name'])
            p=cache[m['name']]
            if m['action']=='install':p.mark_install()
            elif m['action']=='remove':
                if p.is_installed:p.mark_delete()
            else:
                if not p.is_installed:raise ValueError(m['name']+' is not installed; mark it for installation instead.')
                if p.is_upgradable:p.mark_upgrade()   # keeps the package's auto/manual flag; already current = nothing to do
    if cache.broken_count:raise RuntimeError(f'APT cannot resolve this selection ({cache.broken_count} broken packages).')

def changes(cache):
    out=[]
    for p in cache.get_changes():
        old=p.installed.version if p.installed else '—'
        if p.marked_delete:new,action='—','Removing'
        else:
            new=p.candidate.version
            action=('Installing' if p.marked_install else 'Upgrading' if p.marked_upgrade else
                    'Downgrading' if p.marked_downgrade else 'Reinstalling')
        out.append(dict(name=p.name,old=old,new=new,action=action))
    return sorted(out,key=lambda c:c['name'])

def identity(changes):
    return hashlib.sha256(json.dumps([{k:c[k] for k in ('name','old','new','action')} for c in changes],sort_keys=True).encode()).hexdigest()

def input_files():
    """what APT's answer depends on: dpkg state, auto marks, sources, pins, config, cached indexes"""
    files=[Path('/var/lib/dpkg/status'),Path('/var/lib/apt/extended_states'),Path('/etc/apt/sources.list'),Path('/etc/apt/preferences')]
    for directory in ['/etc/apt/sources.list.d','/etc/apt/preferences.d','/etc/apt/apt.conf.d','/etc/apt/trusted.gpg.d','/etc/apt/keyrings','/var/lib/apt/lists']:
        files.extend(p for p in Path(directory).glob('*') if p.is_file() and p.name!='lock')
    return sorted({p for p in files if p.is_file()})

def fingerprint():
    # cached indexes are large: stat identity; everything else: content
    def mark_of(p):
        if str(p).startswith('/var/lib/apt/lists/'):
            s=p.stat();return f'{s.st_size}:{s.st_mtime_ns}:{s.st_ino}'
        return hashlib.sha256(p.read_bytes()).hexdigest()
    return hashlib.sha256(json.dumps({str(p):mark_of(p) for p in input_files()},sort_keys=True).encode()).hexdigest()

def preview(request,cache_factory=open_cache):
    marks=validate_request(request)
    if not marks and not request.get('upgrade_all'):return dict(changes=[],retained=[],fingerprint=fingerprint(),output='No packages marked.',totals=None,identity='')
    before=fingerprint()
    cache=cache_factory();mark(cache,request);result=changes(cache)
    if fingerprint()!=before:raise RuntimeError('Live package state changed during preview. Read Cache and retry.')
    gone={c['name'] for c in result if c['action']=='Removing'}
    retained=[m['name'] for m in marks if m['action']=='remove' and m['name'] in cache and cache[m['name']].is_installed and cache[m['name']].name not in gone]
    explicit={m['name'] for m in marks}
    for c in result:c['reason']='Requested' if c['name'] in explicit else 'Native upgrade' if request.get('upgrade_all') and c['action'] in ('Upgrading','Downgrading') else 'Dependency'
    return dict(changes=result,retained=retained,fingerprint=before,output='',totals=dict(download=cache.required_download,disk=cache.required_space),
                identity=identity(result),request=request)

def text(result):
    lines=['Transaction preview — no changes applied','',f"{len(result['changes'])} proposed package changes",'']
    for mark_ in result.get('request',{}).get('marks',[]):lines.append(f"Requested: {mark_['action']} {mark_['name']}")
    if result.get('request',{}).get('upgrade_all'):lines.append('Requested: full upgrade')
    for change in result['changes']:lines.append(f"{change['action']}: {change['name']}  {change['old']} → {change['new']}  [{change['reason']}]")
    for name in result['retained']:lines.append(f'NOT REMOVED: {name} is still required by the selected packages.')
    t=result.get('totals') or {}
    lines+=['',f"Download estimate: {t.get('download','Unavailable')} bytes; disk change: {t.get('disk','Unavailable')} bytes",
            'Apply takes the APT system lock, re-resolves, and commits only if the result matches this review exactly.']
    return '\n'.join(lines)
