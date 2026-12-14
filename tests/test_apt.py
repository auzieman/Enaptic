"""APT backend (Debian build) units: mocked; never touch the host package state."""
import importlib.util
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
B=Path(__file__).resolve().parents[1]/'backend'
sys.path.insert(0,str(B))
def load(name):
    spec=importlib.util.spec_from_file_location(name,B/f'{name}.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
planner=load('apt_planner');sources=load('apt_sources');backend=load('apt_backend')

class FakeVersion:
 def __init__(self,v):self.version=v
class FakePkg:
 def __init__(self,name,installed=None,candidate=None,auto=False):
  self.name=name;self.installed=FakeVersion(installed) if installed else None;self.candidate=FakeVersion(candidate) if candidate else None
  self.is_installed=bool(installed);self.is_upgradable=bool(installed and candidate and installed!=candidate);self.is_auto_installed=auto;self.marked_install=self.marked_upgrade=self.marked_downgrade=self.marked_delete=self.marked_reinstall=False
 def mark_install(self):
  if self.installed:self.marked_upgrade=True
  else:self.marked_install=True
 def mark_upgrade(self):self.marked_upgrade=True
 def mark_delete(self):self.marked_delete=True
class FakeCache(dict):
 broken_count=0;required_download=1234;required_space=-4096;upgraded=False
 def actiongroup(self):
  import contextlib;return contextlib.nullcontext()
 def upgrade(self,dist_upgrade=False):
  self.upgraded=True
  for p in self.values():
   if p.installed and p.candidate and p.candidate.version!=p.installed.version:p.marked_upgrade=True
 def get_changes(self):return [p for p in self.values() if p.marked_install or p.marked_upgrade or p.marked_delete or p.marked_downgrade]
def cache():
 c=FakeCache();c.update(new=FakePkg('new',candidate='1.0-1'),app=FakePkg('app','2.0-1','2.1-1'),gone=FakePkg('gone','0.9-1','0.9-1'),lib=FakePkg('lib','1-1','1-2',auto=True));return c

class Review(unittest.TestCase):
 def test_marks_become_reviewed_changes(self):
  c=cache();planner.mark(c,{'marks':[{'name':'new','action':'install'},{'name':'gone','action':'remove'},{'name':'app','action':'upgrade'}]})
  got={x['name']:(x['old'],x['new'],x['action']) for x in planner.changes(c)}
  self.assertEqual(got,{'new':('—','1.0-1','Installing'),'gone':('0.9-1','—','Removing'),'app':('2.0-1','2.1-1','Upgrading')})
 def test_full_upgrade(self):
  c=cache();planner.mark(c,{'upgrade_all':True,'marks':[]});self.assertTrue(c.upgraded)
  self.assertEqual(sorted(x['name'] for x in planner.changes(c)),['app','lib'])
 def test_unknown_or_uninstalled_upgrade_rejected(self):
  for r in [{'marks':[{'name':'missing','action':'install'}]},{'marks':[{'name':'new','action':'upgrade'}]}]:
   with self.assertRaises(ValueError):planner.mark(cache(),r)
 def test_broken_resolution_blocks_review(self):
  c=cache();c.broken_count=2
  with self.assertRaises(RuntimeError):planner.mark(c,{'marks':[{'name':'new','action':'install'}]})
 def test_rejects_bad_marks(self):
  for r in [{'marks':[{'name':'x;id','action':'install'}]},{'marks':[{'name':'Upper','action':'install'}]},
            {'marks':[{'name':'x','action':'install'},{'name':'x','action':'remove'}]},{'marks':[],'other':1}]:
   with self.assertRaises(ValueError):planner.validate_request(r)
 def test_identity_binds_exact_changes(self):
  a=[dict(name='app',old='2.0-1',new='2.1-1',action='Upgrading')];b=[dict(name='app',old='2.0-1',new='2.2-1',action='Upgrading')]
  self.assertNotEqual(planner.identity(a),planner.identity(b));self.assertEqual(planner.identity(a),planner.identity([dict(a[0],reason='x')]))
 def test_preview_reports_sizes_reasons_and_stale_state(self):
  with patch.object(planner,'fingerprint',return_value='f'*64):
   r=planner.preview({'marks':[{'name':'new','action':'install'}]},cache_factory=cache)
  self.assertEqual(r['totals'],{'download':1234,'disk':-4096});self.assertEqual(r['changes'][0]['reason'],'Requested')
  with patch.object(planner,'fingerprint',side_effect=['a'*64,'b'*64]):
   with self.assertRaises(RuntimeError):planner.preview({'marks':[{'name':'new','action':'install'}]},cache_factory=cache)

class Sources(unittest.TestCase):
 TEXT='deb https://deb.example/debian trixie main\n# deb https://old.example/debian trixie main\n#comment\ndeb-src https://deb.example/debian trixie main\n'
 def test_entries_and_toggle(self):
  rows=sources.entries(self.TEXT);self.assertEqual([r['index'] for r in rows],[0,1,3]);self.assertFalse(rows[1]['enabled'])
  self.assertTrue(sources.edit(self.TEXT,{'action':'enable','index':1}).splitlines()[1].startswith('deb https://old'))
  self.assertTrue(sources.edit(self.TEXT,{'action':'disable','index':0}).startswith('# deb https://deb'))
  self.assertNotIn('deb-src',sources.edit(self.TEXT,{'action':'remove','index':3}))
 def test_add_validates_line(self):
  self.assertTrue(sources.edit('',{'action':'add','url':'https://repo.example/debian tabor-trixie main'}).startswith('deb https://repo.example/debian tabor-trixie main'))
  self.assertIn('deb [signed-by=/usr/share/keyrings/tabor-archive.gpg] https://repo.example/debian tabor-trixie main',
                sources.edit('',{'action':'add','url':'deb [signed-by=/usr/share/keyrings/tabor-archive.gpg] https://repo.example/debian tabor-trixie main'}))
  self.assertIn('deb https://flat.example/repo ./',sources.edit('',{'action':'add','url':'https://flat.example/repo ./'}))
  for bad in ['http://x/debian trixie main','https://x/debian','https://u:p@x/debian trixie main','https://x/debian trixie main [trusted=yes]','[trusted=yes] https://x/debian trixie main','[signed-by=/tmp/evil.gpg] https://x/debian trixie main','https://x/d trixie ma;in']:
   with self.assertRaises(ValueError):sources.edit('',{'action':'add','url':bad})
  with self.assertRaises(ValueError):sources.edit(self.TEXT,{'action':'add','url':'https://deb.example/debian trixie main'})

class Catalog(unittest.TestCase):
 def test_merge_installed_candidates_suites_and_upgrades(self):
  outputs={'dpkg':'powerpcspe\n',
   'dpkg-query':'kept\tpowerpcspe\t9-1\tii \tkept-src\tkept tool\norphan\tpowerpcspe\t1-1\tii \torphan\tlocal build\ngone\tpowerpcspe\t1-1\trc \tgone\tconfig only\n',
   'apt-cache':'Package: kept\nVersion: 10-1\nArchitecture: powerpcspe\nSource: kept-src (10)\nDescription: kept tool\n long text\n\nPackage: fresh\nVersion: 1-1\nArchitecture: all\nDescription: new thing\n',
   'apt':'Listing...\nkept/tabor-trixie 10-1 powerpcspe [upgradable from: 9-1]\nfresh/tabor-trixie 1-1 all\norphan/now 1-1 powerpcspe [installed,local]\n'}
  with patch.object(backend,'run',side_effect=lambda *a,**k:outputs[a[0]]):rows={r['name']:r for r in backend.catalog()}
  self.assertEqual((rows['kept']['installed'],rows['kept']['candidate'],rows['kept']['origin']),('9-1','10-1','kept-src'));self.assertTrue(rows['kept']['upgradable'])
  self.assertEqual(rows['kept']['repository'],'tabor-trixie');self.assertEqual(rows['fresh']['installed'],'—')
  self.assertEqual((rows['orphan']['candidate'],rows['orphan']['repository']),('—','Installed only'));self.assertNotIn('gone',rows)
 def test_rejects_constraint_as_detail_name(self):
  with self.assertRaises(ValueError):backend.details('apt;id')
 def test_elevate_cmd_selects_sudo_askpass_without_polkit_session(self):
  with patch.object(backend.os,'geteuid',return_value=1000),patch.object(backend.os,'access',return_value=True),patch.object(backend.shutil,'which',return_value='/usr/bin/sudo'),patch.object(backend,'has_polkit_agent',return_value=False):
   cmd,env=backend.elevate_cmd({'DISPLAY':':0'})
   self.assertEqual(cmd[:2],['sudo','-A']);self.assertEqual(env['SUDO_ASKPASS'],backend.ASKPASS)
 def test_elevate_cmd_selects_pkexec_when_polkit_agent_active(self):
  with patch.object(backend.os,'geteuid',return_value=1000),patch.object(backend,'has_polkit_agent',return_value=True):
   cmd,_=backend.elevate_cmd({'DISPLAY':':0','XDG_SESSION_ID':'2'})
   self.assertEqual(cmd,['pkexec',backend.HELPER])

if __name__=='__main__':unittest.main()
