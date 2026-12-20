"""Focused Rev283 acceptance: isolated fixtures, no real project or network mutation."""
import copy
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from . import checkpoint as cp, command_guard as cg
from .test_pilot import record, save, select, NOW, LATER, SRC
from .test_cli import cli, snap, HEAD


def operation(s, p, t, rec, name):
    old=cp.get_task(s,p,t)
    return dict(expected_generation=s['generation'],operation_id=name,action='save',expected_record=cp.digest(old) if old else None,args=dict(project_id=p,task_id=t,record=rec))


def observation(rec):
    return dict(record_digest=cp.digest(rec),authority_verified=True,host_verified=True,effects_verified=True,evidence_applicable=True,source=rec['source'])


class EventTests(unittest.TestCase):
    def test_native_event_persistence_noop_resume(self):
        with tempfile.TemporaryDirectory() as d:
            flags=['--root',d,'--mode','local','--domain','fixture']
            st=cp.LocalStore(Path(d),'fixture','local');s=st.load()
            r=record();op=operation(s,'a','t',r,'start')
            out=cli('checkpoint-save',dict(event='START',operation=op),*flags)
            if os.name != 'posix':
                self.assertEqual(out.returncode, 2)
                self.assertEqual(json.loads(out.stderr)['status'], 'UNVERIFIED')
                self.assertEqual(st.load(), s)
                self.assertEqual(list(Path(d).iterdir()), [])
                return
            self.assertEqual(out.returncode,0,out.stderr);self.assertEqual(st.load()['generation'],1)
            s=st.load();op=operation(s,'a','t',r,'noop')
            out=cli('checkpoint-save',dict(event='NO_CHANGE',operation=op),*flags)
            self.assertEqual(out.returncode,0,out.stderr);self.assertFalse(json.loads(out.stdout)['changed']);self.assertEqual(st.load(),s)
            op['args']['record']['next_action']='changed';out=cli('checkpoint-save',dict(event='NO_CHANGE',operation=op),*flags)
            self.assertEqual(out.returncode,2);self.assertEqual(st.load(),s)
            obs=observation(cp.get_task(s,'a','t'))
            out=cli('resume',obs,*flags,'--project','a','--task','t','--now',NOW,'--observation-pin',cp.digest(obs))
            self.assertEqual(out.returncode,0,out.stderr);self.assertEqual(json.loads(out.stdout)['status'],'READY');self.assertFalse(json.loads(out.stdout)['dispatch'])
            out=cli('resume',obs,*flags,'--project','a','--task','t','--now',LATER,'--observation-pin',cp.digest(obs));self.assertEqual(json.loads(out.stdout)['status'],'STALE')
    def test_git_event_and_resume_bound_observation(self):
        s=cp.empty('fixture','git');op=operation(s,'123','t',record('git'),'start')
        r=cli('git-event-plan',dict(snapshot=snap(s),event='START',operation=op),'--domain','fixture','--head',HEAD)
        self.assertEqual(r.returncode,0,r.stderr);post=cp.event_plan(s,'START',op);self.assertEqual(json.loads(r.stdout)['state_digest'],cp.digest(post))
        s=select(post,'123','t','select');obs=observation(cp.get_task(s,'123','t'))
        r=cli('git-resume',dict(snapshot=snap(s),observation=obs),'--domain','fixture','--head',HEAD,'--now',NOW,'--observation-pin',cp.digest(obs));self.assertEqual(json.loads(r.stdout)['status'],'READY')
        obs['record_digest']='b'*64
        r=cli('git-resume',dict(snapshot=snap(s),observation=obs),'--domain','fixture','--head',HEAD,'--now',NOW,'--observation-pin',cp.digest(obs));self.assertEqual(json.loads(r.stdout)['reason'],'OBSERVATION_NOT_BOUND')
    def test_blocker_resolution_preserves_protection_and_unrelated_pending(self):
        s=save(cp.empty('fixture','local'),'a','t',record(status='BLOCKED',pending=['token','verify']),'block');s=select(s,'a','t','sel')
        old=cp.get_task(s,'a','t');obs=observation(old);obs.update(blocker_resolved=True,blocker_ref='token',resolution_ref='fresh-host-proof')
        new=copy.deepcopy(old);new.update(status='IN_PROGRESS',pending=['verify'],evidence_refs=['fresh-host-proof']);op=operation(s,'a','t',new,'recover')
        self.assertEqual(cp.resume_decision(s,obs,cp.digest(obs),NOW)['status'],'REVIEW_BLOCKER')
        with self.assertRaises(ValueError):cp.event_plan(s,'IMPLEMENTED',op)
        waiting=copy.deepcopy(new);waiting['status']='WAITING_OWNER'
        with self.assertRaises(ValueError):cp.event_plan(s,'WAITING_OWNER',operation(s,'a','t',waiting,'wait'))
        with self.assertRaises(ValueError):cp.event_plan(s,'BLOCKER_RESOLVED',op,observation=obs,observation_pin='b'*64,now=NOW)
        post=cp.event_plan(s,'BLOCKER_RESOLVED',op,observation=obs,observation_pin=cp.digest(obs),now=NOW);self.assertEqual(cp.get_task(post,'a','t')['pending'],['verify'])
        op['args']['record']['pending']=[]
        with self.assertRaises(ValueError):cp.event_plan(s,'BLOCKER_RESOLVED',op,observation=obs,observation_pin=cp.digest(obs),now=NOW)
        protected=save(cp.empty('fixture','local'),'a','t',record(status='BLOCKED',protected=True,pending=['token','verify']),'block');rec=cp.get_task(protected,'a','t');obs=observation(rec);obs.update(blocker_resolved=True,blocker_ref='token',resolution_ref='fresh-host-proof')
        new=copy.deepcopy(rec);new.update(status='IN_PROGRESS',pending=['verify'],evidence_refs=['fresh-host-proof'])
        with self.assertRaises(ValueError):cp.event_plan(protected,'BLOCKER_RESOLVED',operation(protected,'a','t',new,'recover'),observation=obs,observation_pin=cp.digest(obs),now=NOW)
    def test_effect_lifecycle_no_replay(self):
        s=save(cp.empty('fixture','local'),'a','t',record(),'start');r=copy.deepcopy(cp.get_task(s,'a','t'));r['attempt']=dict(id='x',state='PENDING',operation_digest='a'*64,expected_effect='one',observed_effect_ref=None)
        post=cp.event_plan(s,'BEFORE_EFFECT',operation(s,'a','t',r,'before'));r=copy.deepcopy(cp.get_task(post,'a','t'));r['attempt']['state']='UNKNOWN'
        end=cp.event_plan(post,'AFTER_EFFECT',operation(post,'a','t',r,'after'));end=select(end,'a','t','select');obs=observation(cp.get_task(end,'a','t'))
        self.assertEqual(cp.resume_decision(end,obs,cp.digest(obs),NOW)['status'],'RECONCILE_REQUIRED')
        r['attempt']['state']='PENDING'
        with self.assertRaises(ValueError):cp.event_plan(end,'BEFORE_EFFECT',operation(end,'a','t',r,'again'))


class HostTests(unittest.TestCase):
    def test_normal_reuse_two_token_fixtures_and_actual_probe(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);p=root/'verify.py';p.write_text('pass\n');env=cg.actual_environment(root)
            self.assertEqual(env['root_digest'],cg.root_identity(root));self.assertEqual(env['host'],sys.platform)
            if os.name=='posix':self.assertEqual(env['token'],'elevated' if os.geteuid()==0 else 'non_elevated')
            c=dict(schema=1,command_id='verify',version='1',operation='VERIFY',project_id='a',source_identity=SRC,scope_digest=cp.digest(record()['scope']),authority_ref='fixture-owner',entrypoint='verify.py',inputs={'verify.py':hashlib.sha256(p.read_bytes()).hexdigest()},runtime='python',hosts=[sys.platform],privilege='NORMAL',parameter_schema=[],required_checks=['authority','source','host','scope','recovery'],regression_refs=['synthetic'])
            keys=('command_id','operation','project_id','source_identity','scope_digest','authority_ref','privilege','required_checks','parameter_schema');binding={k:c[k] for k in keys};binding['parameters']=[]
            def variant(priv, token):
                contract=dict(c,privilege=priv);prepared=cg.prepare(contract,[]);pin=cp.digest(prepared)
                obs=dict(review_digest=pin,source_identity=SRC,root_digest=env['root_digest'],host=sys.platform,token=token,checks={k:'PASS' for k in c['required_checks']},inputs=c['inputs'])
                return dict(prepared=prepared,review_pin=pin,observation=obs,observation_pin=cp.digest(obs))
            for token in ('elevated','non_elevated'):
                with self.subTest(token=token),patch.object(cg,'actual_environment',return_value=dict(env,token=token,native_adapter='POSIX_PYTHON')):
                    normal=variant('NORMAL',token);bad=variant('NON_ELEVATED_REQUIRED' if token=='elevated' else 'ADMIN_REQUIRED',token)
                    out=cg.select_command(root,[bad,normal],binding);self.assertEqual((out['status'],out['index']),('PASS',1));self.assertFalse(out['dispatch']);self.assertEqual(out['rejected'][0]['reason_code'],'PRIVILEGE_CONTRACT_MISMATCH')
                    required=dict(binding,privilege='NON_ELEVATED_REQUIRED' if token=='elevated' else 'ADMIN_REQUIRED')
                    self.assertEqual(cg.select_command(root,[bad,normal],required)['status'],'BLOCKED')
                    stricter=dict(binding,required_checks=binding['required_checks']+['gui'])
                    self.assertEqual(cg.select_command(root,[normal],stricter)['rejected'][0]['reason_code'],'REQUIRED_CHECK_SET_MISMATCH')
                    stale=variant('NORMAL','non_elevated' if token=='elevated' else 'elevated');self.assertEqual(cg.select_command(root,[stale],binding)['status'],'UNVERIFIED')
            normal=variant('NORMAL',env['token']);out=cli('guard-select',dict(candidates=[normal],binding=binding),'--root',d,'--review-pin',cp.digest(binding))
            self.assertEqual(out.returncode,0 if env['native_adapter']=='POSIX_PYTHON' else 2,out.stderr)
            changed=copy.deepcopy(binding);changed['operation']='BUILD'
            with self.assertRaises(ValueError):cg.select_command(root,[normal],changed)
    def test_failure_status_not_collapsed(self):
        from .test_pilot import GuardTests
        t=GuardTests();t.setUp()
        try:
            kw=dict(store=None,project_id='a',task_id='t',attempt_id='x',expected_generation=0,dispatch_id='x',now=NOW,log=None)
            t.obs['checks'].pop('authority');out=cg.run_python(t.root,t.prepared,t.pin,t.obs,cp.digest(t.obs),**kw)
            self.assertEqual((out['status'],out['reason_code']),('UNVERIFIED','EVIDENCE_MISSING'));self.assertFalse(out['automatic_retry'])
            t.obs['checks']['scope']='FAIL';out=cg.run_python(t.root,t.prepared,t.pin,t.obs,cp.digest(t.obs),**kw)
            self.assertEqual((out['status'],out['reason_code']),('FAIL','REQUIRED_CHECK_FAILED'))
        finally:t.doCleanups()


class SourceTests(unittest.TestCase):
    def test_kind_removal_collision_and_unrelated_change(self):
        def f(s,mode='100644'):return dict(blob=s*40,mode=mode)
        base={'Runtime/a.py':f('a'),'Runtime/b.py':f('b')};reviewed=dict(repository_id=1,base_head='1'*40,kind='BUG_FIX',objective='repair a',allowed_paths=['Runtime/a.py'],cause_paths=['Runtime/a.py'],evidence_refs=['repro'],base=base,proposed=dict(base,**{'Runtime/a.py':f('c')}))
        current=dict(repository_id=1,head='2'*40,files=dict(base,**{'Runtime/b.py':f('d')}))
        def plan():return cg.source_plan(reviewed,current,cp.digest(reviewed),cp.digest(current))
        self.assertEqual(plan()['status'],'PLAN_READY');self.assertEqual(plan()['preserved_concurrent_paths'],['Runtime/b.py'])
        current['files']['Runtime/a.py']=f('e');self.assertEqual(plan()['status'],'CONFLICT');self.assertEqual(plan()['writes'],{})
        current['files']['Runtime/a.py']=f('c');self.assertEqual(plan()['status'],'NO_CHANGE')
        current['files']['Runtime/a.py']=f('a','100755');self.assertEqual(plan()['status'],'CONFLICT')
        current['files']['Runtime/a.py']=f('a');reviewed['kind']='EXPERIMENT';self.assertEqual(plan()['status'],'ISOLATED_REVIEW')
        reviewed['proposed'].pop('Runtime/b.py');self.assertEqual(plan()['reason'],'OUTSIDE_REVIEWED_SCOPE');reviewed['allowed_paths'].append('Runtime/b.py');self.assertEqual(plan()['reason'],'REMOVAL_REQUIRES_SEPARATE_REVIEW')
        reviewed['proposed']['Runtime/b.py']=f('b');reviewed['kind']='RECURRENCE_FIX';reviewed['evidence_refs']=[];self.assertEqual(plan()['status'],'UNVERIFIED')
        reviewed['evidence_refs']=['repro'];out=cli('source-plan',dict(reviewed=reviewed,current=current),'--review-pin',cp.digest(reviewed),'--current-pin',cp.digest(current));self.assertEqual(json.loads(out.stdout)['status'],'PLAN_READY')
        with self.assertRaises(ValueError):cg.source_plan(reviewed,current,'b'*64,cp.digest(current))
    def test_actual_git_same_file_competing_update(self):
        with tempfile.TemporaryDirectory() as d:
            def git(*args,input=None,check=True):
                # mktree consumes LF-delimited bytes. Text-mode stdin on Windows
                # appends a CR to the name of each tracked file.
                data = input.encode('utf-8') if input is not None else None
                result = subprocess.run(['git','-C',d,*args],input=data,capture_output=True,check=check)
                result.stdout = result.stdout.decode('utf-8')
                return result
            git('init','--bare','-q');git('config','user.name','Fixture');git('config','user.email','fixture@example.invalid')
            def commit(a,b,parent=None):
                blobs=[git('hash-object','-w','--stdin',input=v).stdout.strip() for v in (a,b)]
                tree=git('mktree',input=''.join(f'100644 blob {h}\t{p}\n' for h,p in zip(blobs,['a.py','b.py']))).stdout.strip()
                return git('commit-tree',tree,*(['-p',parent] if parent else []),'-m','fixture').stdout.strip()
            def files(ref):
                out={}
                for line in git('ls-tree','-r',ref).stdout.splitlines():
                    meta,p=line.split('\t');mode,typ,blob=meta.split();out[p]=dict(blob=blob,mode=mode)
                return out
            base=commit('base a','base b');candidate=commit('fix a','base b',base);winner=commit('other a','base b',base);git('update-ref','refs/heads/pilot',winner)
            reviewed=dict(repository_id=1,base_head=base,kind='BUG_FIX',objective='fix a',allowed_paths=['a.py'],cause_paths=['a.py'],evidence_refs=['fixture'],base=files(base),proposed=files(candidate));current=dict(repository_id=1,head=winner,files=files(winner))
            self.assertEqual(cg.source_plan(reviewed,current,cp.digest(reviewed),cp.digest(current))['status'],'CONFLICT')
            stale=git('update-ref','refs/heads/pilot',candidate,base,check=False);self.assertNotEqual(stale.returncode,0);self.assertEqual(git('rev-parse','refs/heads/pilot').stdout.strip(),winner)
            unrelated=commit('base a','other b',base);current=dict(repository_id=1,head=unrelated,files=files(unrelated));out=cg.source_plan(reviewed,current,cp.digest(reviewed),cp.digest(current));self.assertEqual(out['status'],'PLAN_READY');self.assertEqual(out['preserved_concurrent_paths'],['b.py'])
            self.assertEqual(out['writes']['a.py']['expected'],files(unrelated)['a.py']);self.assertEqual(out['writes']['a.py']['postimage'],files(candidate)['a.py'])

if __name__=='__main__':unittest.main()
