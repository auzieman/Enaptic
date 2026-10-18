import sys
from pathlib import Path
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'backend'))
import flatpak_backend as fp
import flatpak_transactions as tx

class Transactions(unittest.TestCase):
 def mark(self,scope='user',origin='test',ref='runtime/org.example.Test/x86_64/stable',action='install'):
  return {'name':fp.identity(scope,origin,ref),'action':action}
 def test_single_scope_required(self):
  with self.assertRaises(ValueError):tx.validate(dict(upgrade_all=False,marks=[self.mark(),self.mark(scope='system',ref='app/org.example.Other/x86_64/stable')]))
 def test_conflicting_origins_rejected(self):
  with self.assertRaises(ValueError):tx.validate(dict(upgrade_all=False,marks=[self.mark(),self.mark(origin='other')]))
 def test_apk_and_unvalidated_actions_rejected(self):
  for marks in [[{'name':'bash','action':'install'}],[self.mark(action='shell')]]:
   with self.assertRaises(ValueError):tx.validate(dict(upgrade_all=False,marks=marks))
 def test_all_flag_rejected(self):
  with self.assertRaises(ValueError):tx.validate(dict(upgrade_all=True,marks=[self.mark()]))
 def test_fingerprint_preserves_commit_and_permissions(self):
  self.assertNotEqual(tx.digest({'commit':'a','metadata':'x'}),tx.digest({'commit':'b','metadata':'x'}))
  self.assertNotEqual(tx.digest({'commit':'a','metadata':'x'}),tx.digest({'commit':'a','metadata':'y'}))
 def test_refresh_never_deploys(self):
  with patch.object(fp.shutil,'which',return_value='/usr/bin/flatpak'),patch.object(fp,'run') as run,patch.object(fp.subprocess,'run') as command:
   command.return_value.returncode=0;fp.refresh()
  self.assertEqual(run.call_count,2)
  for call in command.call_args_list:self.assertIn('--appstream',call.args[0]);self.assertIn('--noninteractive',call.args[0])

if __name__=='__main__':unittest.main()
