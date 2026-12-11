#!/usr/bin/python3
"""Root-owned, narrow privileged entrypoint for the Debian/APT build. No caller commands or paths.
Apply holds the APT system lock (dpkg frontend + inner lock) from revalidation through commit, re-resolves the reviewed
request with libapt and commits only if it reproduces the reviewed change set exactly."""
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile

HERE=Path(__file__).resolve().parent
if os.geteuid()!=0:raise SystemExit('Administrator authentication required')
for p in [HERE,*HERE.glob('*.py')]:
    info=p.stat()
    if info.st_uid or info.st_mode&0o022:raise SystemExit('Unsafe helper installation')
sys.path.insert(0,str(HERE))
import apt_planner
import apt_sources

ENV={'PATH':'/usr/sbin:/usr/bin:/sbin:/bin','LC_ALL':'C','LANG':'C','HOME':'/root'}
os.environ.clear();os.environ.update(ENV)

def atomic(path,data):
    info=path.lstat() if path.exists() else None
    if info and (not stat.S_ISREG(info.st_mode) or info.st_uid or info.st_mode&0o022):raise RuntimeError('Unsafe system configuration file')
    fd,name=tempfile.mkstemp(prefix='.enaptic-',dir=path.parent)
    try:
        with os.fdopen(fd,'wb') as f:f.write(data);f.flush();os.fsync(f.fileno());os.fchmod(f.fileno(),stat.S_IMODE(info.st_mode) if info else 0o644)
        os.replace(name,path)
        parent=os.open(path.parent,os.O_DIRECTORY);os.fsync(parent);os.close(parent)
    finally:
        if os.path.exists(name):os.unlink(name)

def stream(args,env):
    process=subprocess.Popen(args,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,env=env,bufsize=0)
    for line in iter(process.stdout.readline,b''):
        try:sys.stdout.buffer.write(line);sys.stdout.flush()
        except BrokenPipeError:pass
    return process.wait()

def apply(review):
    if not isinstance(review,dict) or set(review)!={'request','fingerprint','identity'}:raise ValueError('Invalid reviewed transaction')
    request=review['request'];apt_planner.validate_request(request)
    if not isinstance(review['identity'],str) or len(review['identity'])!=64:raise ValueError('Invalid transaction binding')
    import apt,apt_pkg,apt.progress.base,apt.progress.text
    os.environ['DEBIAN_FRONTEND']='noninteractive'
    apt_pkg.config.set('Dpkg::Options::','--force-confdef');apt_pkg.config.set('Dpkg::Options::','--force-confold')
    lock=apt_pkg.SystemLock()
    try:lock.__enter__()
    except (apt_pkg.Error,SystemError):raise RuntimeError('Another package manager holds the APT/dpkg lock; try again when it finishes.') from None
    # The lock is held from revalidation through commit; python3-apt releases only dpkg's inner lock while dpkg runs.
    try:
        if apt_planner.fingerprint()!=review['fingerprint']:raise RuntimeError('STALE: package state or sources changed. Preview again.')
        cache=apt.Cache();apt_planner.mark(cache,request)
        if apt_planner.identity(apt_planner.changes(cache))!=review['identity']:raise RuntimeError('STALE: APT now resolves a different transaction. Preview again.')
        try:ok=cache.commit(apt.progress.text.AcquireProgress(sys.stdout),apt.progress.base.InstallProgress())
        except (apt.cache.FetchFailedException,apt.cache.LockFailedException,SystemError) as e:raise RuntimeError('APT transaction failed: '+str(e)) from None
        if not ok:raise RuntimeError('APT transaction failed. Review the log and current package state; partial changes may have occurred.')
    finally:lock.__exit__(None,None,None)
    print('Completed. Changed configuration files kept the installed version (dpkg *.dpkg-dist companions); review the messages above.')

def modify_source(operation):
    if not isinstance(operation,dict) or set(operation)-{'action','index','url','digest','allow_cross_release'}:raise ValueError('Invalid repository request')
    path=apt_sources.REPOSITORIES;text=path.read_text() if path.exists() else ''
    if apt_sources.source_digest(text)!=operation.get('digest'):raise RuntimeError('STALE: repository file changed. Reopen Repositories.')
    updated=apt_sources.edit(text,operation)
    backup=Path('/var/lib/enaptic');backup.mkdir(mode=0o700,parents=True,exist_ok=True)
    atomic(backup/('sources.list-'+apt_sources.source_digest(text)+'.bak'),text.encode())
    atomic(path,updated.encode());print('Repository configuration saved. Reload to fetch indexes. Signing keys were not changed.')

def main():
    raw=sys.stdin.buffer.read(2*1024*1024+1)
    if len(raw)>2*1024*1024:raise ValueError('Request too large')
    request=json.loads(raw)
    if not isinstance(request,dict) or set(request)!={'operation','payload'}:raise ValueError('Invalid helper request')
    op=request['operation']
    if op=='apply':apply(request['payload'])
    elif op=='reload':
        if request['payload'] is not None:raise ValueError('Reload does not accept options')
        if stream(['apt-get','-q','update'],ENV):raise RuntimeError('Index refresh was incomplete; review the source errors above.')
    elif op=='source':modify_source(request['payload'])
    else:raise ValueError('Unsupported helper operation')

if __name__=='__main__':
    try:main()
    except (ValueError,TypeError,KeyError,RuntimeError,OSError,subprocess.SubprocessError) as e:print(str(e),file=sys.stderr);sys.exit(1)
