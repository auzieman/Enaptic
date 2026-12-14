"""APT source discovery/validation (one-line sources.list); editing is a separate helper operation.
deb822 *.sources and sources.list.d/*.list files are shown for inspection only. Debian/APT-only build."""
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

REPOSITORIES=Path('/etc/apt/sources.list')
KNOWN=Path('/etc/enaptic/known-sources.json')   # distribution-supplied list: [{id,name,line,note}]
TOKEN=re.compile(r'[A-Za-z0-9][A-Za-z0-9._/+-]*\Z')
SUITE=re.compile(r'(?:\./|[A-Za-z0-9][A-Za-z0-9._/+-]*)\Z')   # './' = flat repository

def release():
    try:
        fields=dict(l.split('=',1) for l in Path('/etc/os-release').read_text().splitlines() if '=' in l)
        return fields.get('VERSION_CODENAME','').strip('"') or 'unknown'
    except OSError:return 'unknown'

def known():
    try:items=json.loads(KNOWN.read_text())
    except (OSError,ValueError):return []
    out=[]
    for item in items if isinstance(items,list) else []:
        try:
            line=valid_line(item['line']);out.append(dict(id=str(item['id']),name=str(item['name']),url=line,note=str(item.get('note',''))))
        except (KeyError,TypeError,ValueError):continue
    return out

SIGNED_BY=re.compile(r'\[signed-by=(/(?:usr/share|etc/apt)/keyrings/[A-Za-z0-9._+-]+\.(?:gpg|asc|pgp))\]\Z')

def valid_line(text):
    """'https://host/path suite component...' (or 'deb [signed-by=/usr/share/keyrings/...] https://...') -> normalized 'deb' line"""
    if not isinstance(text,str) or len(text)>2048 or '\n' in text:raise ValueError('Enter: HTTPS-URL suite component…')
    parts=text.split()
    if parts and parts[0]=='deb':parts=parts[1:]
    opt=None
    if parts and parts[0].startswith('['):
        if not SIGNED_BY.fullmatch(parts[0]):raise ValueError('Only [signed-by=/usr/share/keyrings/...] or [signed-by=/etc/apt/keyrings/...] is permitted.')
        opt=parts.pop(0)
    if any('[' in p or ']' in p for p in parts):raise ValueError('Enter: HTTPS-URL suite component… (only leading [signed-by=...] is permitted).')
    if len(parts)<2:raise ValueError('Enter: HTTPS-URL suite component…')
    url,suite,*components=parts
    p=urlsplit(url)
    if p.scheme!='https' or not p.hostname or p.username or p.password or p.query or p.fragment:raise ValueError('Use an HTTPS repository URL without credentials, query or fragment.')
    if not SUITE.fullmatch(suite) or not all(TOKEN.fullmatch(c) for c in components):raise ValueError('Invalid suite or component name.')
    if not suite.endswith('/') and not components:raise ValueError('A suite needs at least one component (a flat repository suite ends in /).')
    return ' '.join(['deb',*([opt] if opt else []),url.rstrip('/'),suite,*components])

def source_digest(text):return hashlib.sha256(text.encode()).hexdigest()

def entries(text):
    rows=[]
    for index,line in enumerate(text.splitlines()):
        stripped=line.strip();enabled=not stripped.startswith('#');body=stripped if enabled else stripped.lstrip('#').strip()
        parts=body.split()
        if not parts or parts[0] not in ('deb','deb-src'):continue
        rows.append(dict(index=index,enabled=enabled,url=body,line=line))
    return rows

def edit(text,operation):
    action=operation.get('action');lines=text.splitlines(keepends=True)
    if action=='add':
        line=valid_line(operation['url'])
        if any(r['url'].split()==line.split() for r in entries(text)):raise ValueError('Source already configured; enable the existing entry.')
        return text+('' if not text or text.endswith('\n') else '\n')+line+'\n'
    if action not in ('enable','disable','remove'):raise ValueError('Unsupported source operation')
    index=operation.get('index')
    if not isinstance(index,int) or isinstance(index,bool) or index<0 or index>=len(lines):raise ValueError('Invalid source selection')
    row=next((r for r in entries(text) if r['index']==index),None)
    if not row:raise ValueError('Selected line is not a repository')
    if action=='remove':del lines[index]
    elif action=='enable' and not row['enabled']:
        prefix=len(lines[index])-len(lines[index].lstrip());lines[index]=lines[index][:prefix]+lines[index][prefix:].lstrip('#').lstrip()
    elif action=='disable' and row['enabled']:lines[index]='# '+lines[index]
    return ''.join(lines)

def listing():
    text=REPOSITORIES.read_text() if REPOSITORIES.exists() else ''
    keys=[]
    for d in ('/etc/apt/trusted.gpg.d','/etc/apt/keyrings','/usr/share/keyrings'):
        for p in sorted(Path(d).glob('*')):
            if p.is_file():keys.append(dict(name=str(p),sha256=hashlib.sha256(p.read_bytes()).hexdigest()))
    additional={str(p):p.read_text(errors='replace') for p in sorted(Path('/etc/apt/sources.list.d').glob('*')) if p.is_file() and p.suffix in ('.list','.sources')}
    return dict(digest=source_digest(text),rows=entries(text),known=known(),keys=keys,additional=additional,branch=release())
