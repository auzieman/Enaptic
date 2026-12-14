#!/usr/bin/env python3
"""Unprivileged APT package browser (Debian build: APT only, no Flatpak); writes go through the authenticated helper.
Same action/TSV protocol as apk_backend.py; the launcher sets ENAPTIC_BACKEND to this file and ENAPTIC_NATIVE=APT."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
ENV={'PATH':'/usr/sbin:/usr/bin:/sbin:/bin','LC_ALL':'C','LANG':'C'}
LIMIT=256*1024*1024
NAME=re.compile(r'[a-z0-9][a-z0-9+.-]*(?::[a-z0-9-]+)?\Z')
HELPER='/usr/libexec/enaptic/enaptic-helper'
ASKPASS='/usr/libexec/enaptic/enaptic-askpass'

def has_polkit_agent():
    uid=os.getuid()
    try:
        for entry in Path('/proc').iterdir():
            if not entry.name.isdigit():continue
            try:
                if entry.stat().st_uid!=uid:continue
                cmd=entry.joinpath('cmdline').read_bytes().decode('utf-8','ignore')
                if any(k in cmd for k in ('polkit-mate-authentication-agent','polkit-gnome-authentication-agent','lxpolkit','xfce-polkit','polkit-kde-authentication-agent')):
                    return True
            except OSError:continue
    except OSError:pass
    return False

def elevate_cmd(env=None):
    env=dict(os.environ if env is None else env)
    if os.geteuid()==0:return [HELPER],env
    mode=env.get('ENAPTIC_AUTH','').strip().lower()
    use_sudo=mode=='sudo' or (mode!='pkexec' and (not env.get('XDG_SESSION_ID') or not has_polkit_agent()))
    if use_sudo and os.access(ASKPASS,os.X_OK) and shutil.which('sudo'):
        env['SUDO_ASKPASS']=ASKPASS
        return ['sudo','-A','-p','Administrator authentication is required for Enaptic:',HELPER],env
    return ['pkexec',HELPER],env

def run(*args,timeout=120):
    p=subprocess.run(args,capture_output=True,text=True,timeout=timeout,env=ENV)
    if p.returncode:raise RuntimeError(p.stderr.strip() or args[0]+' failed')
    if len(p.stdout)>LIMIT:raise RuntimeError('APT response exceeds catalog limit')
    return p.stdout

def stanzas(text):
    for block in text.split('\n\n'):
        d={};key=None
        for line in block.splitlines():
            if line[:1] in (' ','\t'):
                if key:d[key]+='\n'+line
            elif ':' in line:key,_,v=line.partition(':');d[key]=v.strip()
        if 'Package' in d:yield d

def catalog():
    native=run('dpkg','--print-architecture').strip()
    def key(name,arch):return name if arch in (native,'all','') else name+':'+arch
    installed={}
    for line in run('dpkg-query','-W','-f=${Package}\t${Architecture}\t${Version}\t${db:Status-Abbrev}\t${source:Package}\t${binary:Summary}\n').splitlines():
        f=line.split('\t')
        if len(f)>=6 and f[3][1:2] in 'iUFWt':installed[key(f[0],f[1])]=dict(version=f[2],source=f[4],summary=f[5])
    candidates={key(s['Package'],s.get('Architecture','')):s for s in stanzas(run('apt-cache','dumpavail'))}
    suites,upgrades={},set()
    for line in run('apt','list',timeout=180).splitlines():
        m=re.match(r'^([^/\s]+)/(\S+) \S+ (\S+)(?: \[(.*)\])?$',line)
        if not m:continue
        name,suite,arch,flags=m.groups();k=key(name,arch);suites[k]=suite.replace(',now','').replace('now','') or ''
        if flags and 'upgradable' in flags:upgrades.add(k)
    rows=[]
    for name in sorted(installed.keys()|candidates.keys()):
        c=candidates.get(name);old=installed.get(name)
        desc=((c.get('Description') or c.get('Description-en','')).split('\n')[0] if c else old['summary'])
        origin=((c.get('Source') or c['Package']).split()[0] if c else old['source'])
        rows.append(dict(name=name,installed=old['version'] if old else '—',candidate=c['Version'] if c else '—',description=desc,
                         repository=suites.get(name) or ('Installed only' if not c else 'Unknown suite'),origin=origin,
                         license='See /usr/share/doc/'+name.split(':')[0]+'/copyright',upgradable=name in upgrades))
    return rows

def details(name):
    if not isinstance(name,str) or not NAME.fullmatch(name):raise ValueError('Invalid package name')
    shown=list(stanzas(subprocess.run(['apt-cache','show','--no-all-versions',name],capture_output=True,text=True,timeout=60,env=ENV).stdout))
    st=subprocess.run(['dpkg-query','-s',name],capture_output=True,text=True,timeout=30,env=ENV)
    p=shown[0] if shown else (next(stanzas(st.stdout),None) if st.returncode==0 else None)
    if not p:raise ValueError('Package no longer available')
    policy=subprocess.run(['apt-cache','policy',name],capture_output=True,text=True,timeout=60,env=ENV).stdout.strip()
    rdeps=[l.strip() for l in subprocess.run(['apt-cache','rdepends','--installed',name],capture_output=True,text=True,timeout=60,env=ENV).stdout.splitlines()[2:]]
    lines=[f"{p['Package']} — {p.get('Version','')}",'',(p.get('Description') or p.get('Description-en','')),'',f"Source package: {p.get('Source',p['Package'])}",
           f"Section: {p.get('Section','Unavailable')}",f"Project: {p.get('Homepage','Unavailable')}",f"Architecture: {p.get('Architecture','Unavailable')}",
           f"Installed size: {int(p.get('Installed-Size','0') or 0)*1024} bytes",f"Download size: {p.get('Size','Unavailable')} bytes",'',
           'Versions and repositories:',policy,'','Dependencies:',*([d.strip() for d in p.get('Depends','').split(',') if d.strip()] or ['None recorded']),
           '','Installed reverse dependencies:',*(rdeps or ['None recorded'])]
    lines+=['','Installed files:']
    if st.returncode==0:
        files=subprocess.run(['dpkg-query','-L',name],capture_output=True,text=True,timeout=30,env=ENV).stdout.split('\n')
        files=[f for f in files if f and f!='/.']
        lines+=files[:256] or ['No file list recorded by dpkg']
        if len(files)>256:lines.append(f'… showing first 256 of {len(files)} paths')
    else:lines.append('Not installed; an installed file list is unavailable.')
    return '\n'.join(lines)

def clean(value):return str(value).replace('\t',' ').replace('\r',' ').replace('\n',' ')

def main():
    parser=argparse.ArgumentParser();parser.add_argument('action',choices=['catalog','details','repositories','plan','apply','reload','source','trust']);parser.add_argument('name',nargs='?');args=parser.parse_args()
    try:
        if args.action=='catalog':
            for row in catalog():
                row.update(provider='APT',identity=row['name'],scope='system')
                print('\t'.join(clean(row[k]) for k in ['name','installed','candidate','description','repository','origin','license','upgradable','provider','identity','scope']))
        elif args.action=='details':print(details(args.name or ''))
        elif args.action=='plan':
            import apt_planner
            request=json.loads(Path(args.name).read_text());result=apt_planner.preview(request)
            Path(args.name).write_text(json.dumps(dict(request=request,fingerprint=result['fingerprint'],identity=result.get('identity',''))))
            for change in result['changes']:print('CHANGE\t'+'\t'.join(clean(change[k]) for k in ['name','old','new','action','reason']))
            print('TEXT');print(apt_planner.text(result))
        elif args.action=='repositories':
            import apt_sources
            result=apt_sources.listing()
            print('DIGEST\t'+result['digest'])
            for row in result['rows']:print('SOURCE\t'+str(row['index'])+'\t'+str(int(row['enabled']))+'\t'+clean(row['url']))
            for row in result['known']:print('KNOWN\t'+row['id']+'\t'+clean(row['name'])+'\t'+clean(row['url'])+'\t'+clean(row['note']))
            print('TEXT');print('Debian '+result['branch']+' software sources (/etc/apt/sources.list). Select a source to enable, disable or remove it. '
                              'Add a source as: HTTPS-URL suite component… Signing keys come from keyring packages.\n\nInstalled keyrings:')
            for k in result['keys']:print(k['name']+'  SHA256 '+k['sha256'])
            for path,text in result['additional'].items():print('\nAdditional configuration (inspect only): '+path+'\n'+text)
        elif args.action=='trust':raise ValueError('APT signing keys are installed by keyring packages; Enaptic does not add keys.')
        else:
            payload=None if args.action=='reload' else json.loads(Path(args.name).read_text())
            cmd,env=elevate_cmd()
            process=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,env=env)
            process.stdin.write(json.dumps(dict(operation=args.action,payload=payload)).encode());process.stdin.close()
            for line in iter(process.stdout.readline,b''):sys.stdout.buffer.write(line);sys.stdout.flush()
            if process.wait():raise RuntimeError('Authenticated operation failed; see the log above.')
    except (ValueError,RuntimeError,OSError,subprocess.SubprocessError) as e:print(str(e),file=sys.stderr);return 1
    return 0
if __name__=='__main__':sys.exit(main())
