"""Real libflatpak install/update/remove in a temporary user installation only."""
import json,os,subprocess,sys,tempfile
from pathlib import Path
root=Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory(prefix='enaptic-flatpak-test-') as temp:
 p=Path(temp);env={**os.environ,'FLATPAK_USER_DIR':str(p/'user'),'XDG_DATA_HOME':str(p/'data'),'XDG_CACHE_HOME':str(p/'cache')}
 def run(*args):
  result=subprocess.run(args,env=env,capture_output=True,text=True)
  if result.returncode:raise RuntimeError(result.stderr+'\n'+result.stdout)
  return result
 build=p/'build';(build/'usr').mkdir(parents=True)
 (build/'files').mkdir(exist_ok=True)
 (build/'metadata').write_text('[Runtime]\nname=org.enaptic.Fixture\nruntime=org.enaptic.Fixture/x86_64/stable\nsdk=org.enaptic.Fixture/x86_64/stable\n')
 (build/'usr/payload').write_text('version 1')
 repo=p/'repo'
 run('flatpak','build-export','--runtime',str(repo),str(build),'stable')
 run('flatpak','remote-add','--user','--no-gpg-verify','fixture',str(repo))
 code=r'''
import sys,os,json
from pathlib import Path
sys.path.insert(0,sys.argv[1]+'/backend')
import flatpak_transactions as t
from flatpak_backend import identity
F,G=t.libraries();inst=F.Installation.new_user(None)
assert inst.get_path().get_path()==os.environ['FLATPAK_USER_DIR']
ref=sys.argv[3]
request={'upgrade_all':False,'marks':[{'name':identity('user','fixture',ref),'action':sys.argv[2]}]}
if sys.argv[2]=='install':assert not inst.list_installed_refs(None)
r=t.preview(request)
assert r['operations'],r
before=t.state(inst)
assert t.state(inst)==before
bad=dict(r,identity='incorrect')
try:t.apply(bad)
except RuntimeError:pass
else:raise AssertionError('Changed review accepted')
assert t.state(inst)==before
if sys.argv[2]=='install':assert not inst.list_installed_refs(None),'Preview deployed a ref'
t.apply(r)
inst.drop_caches(None)
found=inst.list_installed_refs(None)
selected=[x for x in found if x.format_ref()==ref]
assert bool(selected)==(sys.argv[2]!='remove')
if selected:assert selected[0].get_commit()==next(o['commit'] for o in r['operations'] if o['ref']==ref)
if ref.startswith('app/') and sys.argv[2]=='install':assert len(found)==2,'Runtime dependency missing'
print('PASS',sys.argv[2],flush=True)
'''
 def transaction(action,ref='runtime/org.enaptic.Fixture/x86_64/stable'):
  print(run(sys.executable,'-c',code,str(root),action,ref).stdout,flush=True)
 transaction('install')
 (build/'usr/payload').write_text('version 2')
 run('flatpak','build-export','--runtime',str(repo),str(build),'stable')
 transaction('upgrade')
 transaction('remove')
 app=p/'app';(app/'files').mkdir(parents=True)
 (app/'metadata').write_text('[Application]\nname=org.enaptic.App\nruntime=org.enaptic.Fixture/x86_64/stable\nsdk=org.enaptic.Fixture/x86_64/stable\n')
 run('flatpak','build-finish',str(app))
 run('flatpak','build-export',str(repo),str(app),'stable')
 transaction('install','app/org.enaptic.App/x86_64/stable')
 transaction('remove','app/org.enaptic.App/x86_64/stable')
 print('PASS disposable Flatpak transactions; host installation unchanged')
