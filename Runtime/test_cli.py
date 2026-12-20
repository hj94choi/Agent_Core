"""Focused new CLI boundary tests; no network or real project effects."""
import copy
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from . import checkpoint as cp, command_guard as cg
from .test_pilot import record, save, select, NOW, SRC

HEAD='a'*40

def cli(action, data, *args):
    return subprocess.run([sys.executable,'-B','-m','Runtime',action,*args],input=cp.raw(data),capture_output=True,check=False)


def snap(state):
    images={k:v.decode('ascii') for k,v in cp.git_postimages(state).items()}
    return dict(head=HEAD,index=images.pop('checkpoints/active.json'),projects=images)


class CliTests(unittest.TestCase):
    def setUp(self):
        self.s=select(save(cp.empty('fixture','git'),'123','t',record('git'),'save-a'),'123','t','select-a')
        self.s=save(self.s,'456','t',record('git'),'save-b')
        self.snapshot=snap(self.s)
        self.flags=['--domain','fixture','--head',HEAD]
        self.op=dict(expected_generation=self.s['generation'],operation_id='switch-b',action='select',expected_record=cp.digest(cp.get_task(self.s,'456','t')),args=dict(project_id='456',task_id='t',explicit=True))

    def test_pinned_snapshot_boundary(self):
        r=cli('git-resolve',self.snapshot,*self.flags)
        self.assertEqual(r.returncode,0,r.stderr)
        self.assertEqual(json.loads(r.stdout)['selection']['pointer']['project_id'],'123')
        for change in ('head','missing','corrupt','domain'):
            bad=copy.deepcopy(self.snapshot)
            if change=='head':bad['head']='b'*40
            elif change=='missing':bad['projects'].pop('checkpoints/projects/456.json')
            elif change=='corrupt':bad['projects']['checkpoints/projects/456.json']+=' '
            flags=self.flags if change!='domain' else ['--domain','wrong','--head',HEAD]
            with self.subTest(change=change):
                r=cli('git-resolve',bad,*flags);self.assertEqual(r.returncode,2);self.assertFalse(r.stdout)

    def test_sequence_respects_project_and_task_scope(self):
        state = save(self.s, '123', 'other', record('git'), 'create-other')
        state = save(state, '123', 'other', record('git', next_action='updated'), 'edit-other')
        # The selected task is t. Scope by project alone still allows other.
        for seq, project, task, allowed in [
            ('2', '123', None, False), ('3', '456', None, False),
            ('3', '123', 't', False), ('4', '123', 't', False),
            ('3', '123', None, True), ('4', '123', 'other', True),
        ]:
            with self.subTest(seq=seq, project=project, task=task):
                flags = ['--sequence', seq, '--project', project]
                if task:
                    flags.extend(['--task', task])
                out = cli('git-resolve', snap(state), *self.flags, *flags)
                self.assertEqual(out.returncode, 0, out.stderr)
                result = json.loads(out.stdout)['selection']
                if allowed:
                    self.assertEqual(result['status'], 'HISTORICAL_REFERENCE')
                    self.assertEqual(result['pointer']['task_id'], 'other')
                else:
                    self.assertEqual(result, {'status': 'BLOCKED', 'reason': 'UNKNOWN_SEQUENCE'})

    def test_legacy_git_plan_cannot_clear_blocker(self):
        for protected in (False, True):
            with self.subTest(protected=protected):
                state = save(self.s, '123', 't', record('git', status='BLOCKED',
                             protected=protected), 'block')
                current = cp.get_task(state, '123', 't')
                proposed = dict(current, next_action='review blocker')
                op = dict(expected_generation=state['generation'], operation_id='edit',
                          action='save', expected_record=cp.digest(current),
                          args=dict(project_id='123', task_id='t', record=proposed))
                payload = dict(snapshot=snap(state), operation=op)
                edit = cli('git-plan', payload, *self.flags)
                self.assertEqual(edit.returncode, 0, edit.stderr)
                proposed['status'] = 'IN_PROGRESS'
                result = cli('git-plan', payload, *self.flags)
                self.assertEqual(result.returncode, 2)
                self.assertFalse(result.stdout)

    def test_plan_exact_postimages_and_stale_refusal(self):
        r=cli('git-plan',dict(snapshot=self.snapshot,operation=self.op),*self.flags)
        self.assertEqual(r.returncode,0,r.stderr);plan=json.loads(r.stdout)
        post=cp.transition(self.s,self.s['generation'],'switch-b','select',expected_record=self.op['expected_record'],**self.op['args'])
        self.assertEqual(plan['postimages'],{k:v.decode('ascii') for k,v in cp.git_postimages(post).items()})
        self.assertEqual(plan['state_digest'],cp.digest(post));self.assertEqual(plan['last_sequence'],2)
        self.op['expected_generation']-=1
        r=cli('git-plan',dict(snapshot=self.snapshot,operation=self.op),*self.flags)
        self.assertEqual(r.returncode,2);self.assertFalse(r.stdout)

    @unittest.skipUnless(os.name=='posix','POSIX pilot only')
    def test_guard_run_cli_unknown_effect_and_no_replay(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);script=root/'verify.py';script.write_text('from pathlib import Path\np=Path("effect.txt")\np.write_text((p.read_text() if p.exists() else "")+"x")\n')
            st=cp.LocalStore(root,'fixture','local');rec=record()
            c=dict(schema=1,command_id='verify',version='1',operation='VERIFY',project_id='a',source_identity=SRC,scope_digest=cp.digest(rec['scope']),authority_ref='fixture-owner',entrypoint='verify.py',inputs={'verify.py':hashlib.sha256(script.read_bytes()).hexdigest()},runtime='python',hosts=[sys.platform],privilege='NORMAL',parameter_schema=[],required_checks=['authority','source','host','scope','recovery'],regression_refs=['synthetic'])
            prepared=cg.prepare(c,[]);pin=cp.digest(prepared)
            obs=dict(review_digest=pin,source_identity=SRC,root_digest=cg.root_identity(root),host=sys.platform,token='elevated' if os.geteuid()==0 else 'non_elevated',checks={k:'PASS' for k in c['required_checks']},inputs=c['inputs'].copy())
            rec['attempt']=dict(id='attempt',state='PENDING',operation_digest=pin,expected_effect='one write',observed_effect_ref=None)
            st.apply(0,'plan','save',project_id='a',task_id='t',record=rec)
            args=['--root',d,'--state-root',d,'--mode','local','--domain','fixture','--project','a','--task','t','--attempt','attempt','--expected-generation','1','--now',NOW,'--review-pin',pin,'--observation-pin',cp.digest(obs)]
            body=dict(prepared=prepared,observation=obs)
            r=cli('guard-run',body,*args,'--dispatch-id','dispatch');self.assertEqual(r.returncode,2,r.stderr);out=json.loads(r.stdout);self.assertEqual((out['status'],out['exit_code']),('UNVERIFIED',0))
            self.assertEqual(cp.get_task(st.load(),'a','t')['attempt']['state'],'UNKNOWN')
            r=cli('guard-run',body,*args,'--dispatch-id','retry');self.assertEqual(r.returncode,2);self.assertEqual(json.loads(r.stdout)['status'],'BLOCKED')
            self.assertEqual((root/'effect.txt').read_text(),'x')
            self.assertTrue((root/'dispatch-dispatch.log').is_file())
            before=(root/'dispatch-dispatch.log').read_bytes()
            r=cli('guard-run',body,*args,'--dispatch-id','dispatch');self.assertEqual(r.returncode,2);self.assertEqual((root/'dispatch-dispatch.log').read_bytes(),before)
            self.assertEqual((root/'effect.txt').read_text(),'x')

if __name__=='__main__':unittest.main()
