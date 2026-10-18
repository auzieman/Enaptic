"""Resolved libflatpak transactions, reviewed before any deployment. GPL-3.0-or-later."""
import hashlib
import json
import os
from flatpak_backend import decode


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def validate(request):
    if not isinstance(request,dict) or set(request)!={'marks','upgrade_all'} or request['upgrade_all'] is not False:
        raise ValueError('Flatpak requires explicit marks, separate from APK upgrades.')
    marks=request['marks']
    if not isinstance(marks,list) or not 1<=len(marks)<=1000:raise ValueError('Select Flatpak changes first.')
    result=[];seen=set()
    for mark in marks:
        if not isinstance(mark,dict) or set(mark)!={'name','action'} or mark['action'] not in ('install','upgrade','remove'):raise ValueError('Invalid Flatpak mark.')
        item=decode(mark['name'])
        if item['ref'] in seen:raise ValueError('Select only one remote for each Flatpak reference.')
        seen.add(item['ref']);result.append((item,mark['action']))
    if len({item['scope'] for item,action in result})!=1:raise ValueError('Review user and system Flatpak changes separately.')
    return result


def libraries():
    try:
        import gi
        gi.require_version('Flatpak','1.0')
        from gi.repository import Flatpak,GLib
        return Flatpak,GLib
    except (ImportError,ValueError):raise RuntimeError('Install Python GObject bindings and Flatpak introspection support.') from None


def state(installation):
    return dict(installed=sorted((r.format_ref(),r.get_origin(),r.get_commit()) for r in installation.list_installed_refs(None)),
                remotes=sorted((r.get_name(),r.get_url(),r.get_disabled(),r.get_gpg_verify()) for r in installation.list_remotes(None)))


def metadata(keyfile):
    return keyfile.to_data()[0] if keyfile is not None else ''


def operations(transaction):
    return [dict(ref=o.get_ref(),remote=o.get_remote() or '',action=o.get_operation_type().value_nick,
                 commit=o.get_commit() or '',download=o.get_download_size(),size=o.get_installed_size(),
                 metadata=metadata(o.get_metadata()),old_metadata=metadata(o.get_old_metadata()),
                 subpaths=list(o.get_subpaths() or [])) for o in transaction.get_operations()]


def execute(request,review=None):
    marks=validate(request);Flatpak,GLib=libraries();scope=marks[0][0]['scope']
    os.umask(0o022)
    installation=Flatpak.Installation.new_user(None) if scope=='user' else Flatpak.Installation.new_system(None)
    before=state(installation)
    if review is not None and review.get('state')!=digest(before):raise ValueError('Installed Flatpaks or remotes changed. Preview again.')
    tx=Flatpak.Transaction.new_for_installation(installation,None)
    # Never silently add a new software source or choose between ambiguous remotes.
    tx.connect('add-new-remote',lambda *args:False)
    tx.connect('choose-remote-for-ref',lambda t,for_ref,r,remotes:0 if len(remotes)==1 else -1)
    installed={r:(origin,commit) for r,origin,commit in before['installed']}
    remotes={r[0]:r for r in before['remotes']}
    for item,action in marks:
        ref=item['ref'];origin=item['origin']
        if action!='install' and (ref not in installed or installed[ref][0]!=origin):raise ValueError('Installed Flatpak identity changed. Read Cache and retry.')
        if action=='install':
            if ref in installed:raise ValueError('This Flatpak is already installed; mark Upgrade instead.')
            if origin not in remotes or remotes[origin][2]:raise ValueError('The selected remote is missing or disabled.')
            tx.add_install(origin,ref,None)
        elif action=='upgrade':tx.add_update(ref,None,None)
        else:tx.add_uninstall(ref)
    resolved=None;failure=[]
    def ready(transaction):
        nonlocal resolved
        try:
            resolved=operations(transaction)
            if digest(state(installation))!=digest(before):raise ValueError('Flatpak state changed during resolution. Preview again.')
            if review is None:return False
            if digest(resolved)!=review.get('identity'):raise ValueError('The resolved Flatpak changes differ from your review. Preview again.')
            return True
        except Exception as exc:failure.append(str(exc));return False
    tx.connect('ready',ready)
    def operation_error(t,op,error,details):
        failure.append(str(error));return False
    tx.connect('operation-error',operation_error)
    if review is not None:
        def progress(t,op,p):
            print(op.get_operation_type().value_nick+' '+op.get_ref(),flush=True)
            p.set_update_frequency(1000)
            p.connect('changed',lambda q:print(str(q.get_progress())+'% '+(q.get_status() or ''),flush=True))
        tx.connect('new-operation',progress)
    try:tx.run(None)
    except GLib.Error as exc:
        if failure:raise RuntimeError('; '.join(failure)) from None
        if review is not None or resolved is None:raise RuntimeError(str(exc)) from None
        # ready=False deliberately stops the resolved preview before deployment.
    if failure:raise RuntimeError('; '.join(failure))
    if resolved is None:raise RuntimeError('Flatpak did not return a resolved transaction.')
    if review is not None:print('Flatpak transaction completed. Refreshing installed state.',flush=True)
    return dict(provider='Flatpak',request=request,state=digest(before),identity=digest(resolved),operations=resolved,scope=scope)


def preview(request):return execute(request)


def apply(review):
    if not isinstance(review,dict) or review.get('provider')!='Flatpak':raise ValueError('Invalid Flatpak review.')
    return execute(review.get('request'),review)


def text(review):
    lines=['Flatpak changes — '+review['scope']+' installation','',
           'Dependencies and related runtimes are included. Apply resolves again and rejects changed reviews.',
           'New remotes are not added automatically. Failed transactions may leave partial changes.','']
    for op in review['operations']:
        lines += [op['action']+' '+op['ref'],'Remote: '+op['remote'],'Commit: '+op['commit']]
        if op['metadata']!=op['old_metadata']:
            import difflib
            lines += ['Sandbox metadata changes:',*difflib.unified_diff(op['old_metadata'].splitlines(),op['metadata'].splitlines(),fromfile='installed',tofile='proposed',lineterm='')]
        lines.append('')
    lines.append('Download estimate: %.1f MiB'%(sum(o['download'] for o in review['operations'])/1048576))
    if not review['operations']:lines.append('No changes are needed.')
    return '\n'.join(lines)
