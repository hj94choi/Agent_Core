"""Actual Git and CLI regression for a disposable single-branch checkout."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from . import checkpoint as cp, command_guard as cg


class SwitchTests(unittest.TestCase):
    def setUp(self):
        # The parent may inject credential configuration for remote repositories.
        # These processes only touch this test's temporary, local repositories.
        self.env = {key: value for key, value in os.environ.items()
                    if not key.upper().startswith('GIT_')}
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        d=Path(self.temp.name); remote=d/'remote';remote.mkdir()
        self.git(remote,'init','-q','-b','main');self.git(remote,'config','user.name','Fixture');self.git(remote,'config','user.email','fixture@example.invalid')
        (remote/'app.txt').write_text('base\n');(remote/'.gitignore').write_text('output.txt\n')
        self.git(remote,'add','.');self.git(remote,'commit','-qm','base')
        source=self.git(remote,'rev-parse','HEAD').stdout.strip()
        self.git(remote,'switch','-qc','release/v2');(remote/'app.txt').write_text('new\n');(remote/'output.txt').write_text('target\n')
        self.git(remote,'add','-f','output.txt');self.git(remote,'add','app.txt');self.git(remote,'commit','-qm','target')
        target=self.git(remote,'rev-parse','HEAD').stdout.strip();self.git(remote,'switch','-q','main')
        self.root=d/'clone';self.git(d,'clone','-q','--single-branch','--branch','main',str(remote),str(self.root))
        self.git(self.root,'fetch','-q','origin','refs/heads/release/v2:refs/remotes/origin/release/v2')
        self.refspec=self.git(self.root,'config','--get-all','remote.origin.fetch').stdout
        self.binding=dict(root_digest=cg.root_identity(self.root),source_branch='main',source_head=source,target_branch='release/v2',target_head=target,partial_ref=None)
    def git(self,root,*args,check=True):
        return subprocess.run(['git','-C',str(root),*args],env=self.env,text=True,capture_output=True,check=check,timeout=15)
    def plan(self,pin=None,*,env=None):
        p=subprocess.run([sys.executable,'-B','-m','Runtime','git-switch-plan','--root',str(self.root),'--review-pin',pin or cp.digest(self.binding)],env=self.env if env is None else env,input=cp.raw(self.binding),capture_output=True,check=False,timeout=30)
        return p.returncode,json.loads(p.stdout or p.stderr)
    def test_environment_override_still_blocks_switch(self):
        for key, value in [('GIT_CONFIG_COUNT', '0'), ('GIT_INDEX_FILE', 'other-index')]:
            with self.subTest(key=key):
                _, result = self.plan(env={**self.env, key: value})
                self.assertEqual(result, dict(status='BLOCKED', reason='GIT_ENVIRONMENT_OVERRIDE', dispatch=False))
    def execute(self,out):
        self.assertFalse(out['dispatch']);self.assertTrue(out['requires_recheck']);self.assertEqual(self.plan()[1],out)
        p=subprocess.run(out['argv'],cwd=self.root,env=self.env,text=True,capture_output=True,check=False,timeout=15)
        self.assertEqual(p.returncode,0,p.stderr)
        self.assertEqual(self.git(self.root,'rev-parse','HEAD').stdout.strip(),self.binding['target_head'])
        self.assertEqual(self.git(self.root,'symbolic-ref','--short','HEAD').stdout.strip(),self.binding['target_branch'])
        self.assertEqual(self.git(self.root,'status','--porcelain').stdout,'')
        self.assertEqual(self.git(self.root,'config','--get-all','remote.origin.fetch').stdout,self.refspec)
    def test_single_branch_uses_explicit_commit_without_tracking(self):
        self.assertIn('refs/heads/main:',self.refspec);self.assertNotIn('release/v2',self.refspec)
        code,out=self.plan();self.assertEqual((code,out['reason']),(0,'CLEAN_BASE'))
        self.assertIn('--no-track',out['argv']);self.assertNotIn('--track',out['argv']);self.execute(out)
    def test_partial_switch_needs_exact_review_then_finishes(self):
        legacy=self.git(self.root,'switch','--track','origin/release/v2',check=False)
        self.assertNotEqual(legacy.returncode,0)
        # Git versions can fail before changing the index. Reproduce the exact
        # independently observed partial state in that case, only in this fixture.
        observed_partial=self.git(self.root,'diff','--cached','--quiet',self.binding['target_head'],'--',check=False).returncode==0
        if not observed_partial:
            self.git(self.root,'restore','--source='+self.binding['target_head'],'--staged','--worktree','--','.')
        print(f'Legacy exit={legacy.returncode}; actual partial index={observed_partial}',flush=True)
        self.assertEqual(self.git(self.root,'rev-parse','HEAD').stdout.strip(),self.binding['source_head'])
        self.assertEqual(self.plan()[1]['reason'],'PARTIAL_ATTEMPT_REVIEW_REQUIRED')
        self.binding['partial_ref']='observed-fixture-partial-attempt';code,out=self.plan()
        self.assertEqual((code,out['reason']),(0,'REVIEWED_PARTIAL_TARGET'));self.execute(out)
    def test_dirty_and_stale_states_are_not_mutated(self):
        p=self.root/'app.txt';p.write_text('user change\n');self.assertEqual(self.plan()[1]['reason'],'UNSTAGED_TRACKED_CHANGES')
        self.git(self.root,'add','app.txt');self.assertEqual(self.plan()[1]['reason'],'STAGED_CHANGES_DIFFER_FROM_TARGET')
        self.assertEqual(p.read_text(),'user change\n')
        self.binding['source_head']=self.binding['target_head'];self.assertEqual(self.plan()[1]['reason'],'SOURCE_HEAD_OR_BRANCH_CHANGED')
    def test_existing_branch_is_checked(self):
        self.git(self.root,'branch',self.binding['target_branch'],self.binding['source_head'])
        self.assertEqual(self.plan()[1]['reason'],'EXISTING_TARGET_BRANCH_DIFFERS')
        self.git(self.root,'branch','-f',self.binding['target_branch'],self.binding['target_head'])
        code,out=self.plan();self.assertEqual(code,0);self.assertNotIn('-c',out['argv']);self.execute(out)
    def test_ignored_collision_preserved_by_git(self):
        p=self.root/'output.txt';p.write_text('user output\n');code,out=self.plan();self.assertEqual(code,0)
        result=subprocess.run(out['argv'],cwd=self.root,env=self.env,capture_output=True,check=False,timeout=15)
        self.assertNotEqual(result.returncode,0);self.assertEqual(p.read_text(),'user output\n')
        self.assertEqual(self.git(self.root,'rev-parse','HEAD').stdout.strip(),self.binding['source_head'])
    def test_missing_target_has_stage_and_exit(self):
        self.binding['target_head']='9'*40
        code,out=self.plan()
        self.assertEqual((code,out['status'],out['reason'],out['stage']),(2,'UNVERIFIED','GIT_OBSERVATION_FAILED','rev-parse'))
        self.assertNotEqual(out['exit_code'],0);self.assertFalse(out['dispatch'])

    def test_pin_and_hidden_index_visibility(self):
        self.assertEqual(self.plan('0'*64)[0],2)
        self.git(self.root,'update-index','--assume-unchanged','app.txt')
        self.assertEqual(self.plan()[1]['reason'],'TRACKED_INPUT_VISIBILITY_UNCERTAIN')

if __name__=='__main__':unittest.main()
