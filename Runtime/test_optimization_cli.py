"""Actual CLI/controller integration in an owned, disposable local Git fixture."""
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
from . import checkpoint as cp, command_guard as cg, test_optimization as fixtures


class PlanCLITests(unittest.TestCase):
    setUp=fixtures.OptimizationTests.setUp
    receipt=fixtures.OptimizationTests.receipt
    envelope=fixtures.OptimizationTests.envelope
    actions=fixtures.OptimizationTests.actions

    def cli(self, data, *args):
        p=subprocess.run([sys.executable,'-B','-m','Runtime',*args],input=cp.raw(data),
                         capture_output=True,check=False,timeout=30)
        return p.returncode,json.loads(p.stdout or p.stderr)

    def plan_cli(self, verification=True, pin=None):
        rp,ip=cp.digest(self.review),cp.digest(self.current)
        data=dict(reviewed=self.review,current=self.current)
        args=['source-plan','--review-pin',rp,'--current-pin',ip]
        if verification:
            v=self.envelope();data['verification']=v
            if pin is not False:args+=['--observation-pin',pin or cp.digest(v)]
        return self.cli(data,*args)

    def test_full_cli_prospective_and_current_continuation(self):
        code,out=self.plan_cli()
        self.assertEqual((code,out['status'],out['verification']['next_action']),(0,'PLAN_READY','APPLY_REVIEWED_SOURCE'))
        self.assertEqual(out['verification']['pending_checks'],['app','release'])
        self.current=dict(repository_id=1,head='2'*40,files=self.review['proposed'])
        code,out=self.plan_cli()
        self.assertEqual((code,out['status'],out['verification']['next_action']),(0,'NO_CHANGE','RUN_REQUIRED_CHECKS'))
        self.assertEqual(out['verification']['pending_checks'],['app','release'])
        self.assertFalse(out['dispatch']);self.assertEqual(out['verification']['acceptance'],'UNVERIFIED')
        for c in self.checks.values():c['prior']=self.receipt(c,self.current['files'])
        code,out=self.plan_cli()
        self.assertEqual((code,out['verification']['pending_checks'],out['verification']['next_action']),(0,[],'REVIEW_ACCEPTANCE'))
        self.assertEqual(out['verification']['acceptance'],'UNVERIFIED')

    def test_legacy_call_and_independent_pin_failure(self):
        code,out=self.plan_cli(verification=False)
        self.assertEqual(code,0)
        self.assertEqual(out,cg.source_plan(self.review,self.current,cp.digest(self.review),cp.digest(self.current)))
        for pin in (False,'0'*64):
            code,out=self.plan_cli(pin=pin)
            self.assertEqual((code,out['status']),(2,'UNVERIFIED'))
            self.assertNotIn('verification',out)

    def test_actual_conflict_and_host_change(self):
        self.current['head']='2'*40;self.current['files']['app.py']=self.f('9')
        code,out=self.plan_cli();self.assertEqual((code,out['status']),(2,'CONFLICT'));self.assertNotIn('verification',out)
        self.current['files']['app.py']=self.f('a');self.context=None
        code,out=self.plan_cli();self.assertEqual(code,0)
        self.assertEqual(out['verification']['pending_checks'],sorted(self.checks))
        self.assertEqual(set(self.actions(out).values()),{'RUN'})

    @unittest.skipUnless(os.name=='posix','existing guard-run CLI is POSIX only')
    def test_terminal_failure_and_progress_interruption(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/'project';root.mkdir()
            state=Path(d)/'state';state.mkdir(mode=0o700)
            env=cg.actual_environment(root)
            store=cp.LocalStore(state,'fixture','local')
            now='2026-12-09T00:00:00Z'
            for mode in ('failure','terminal-interrupt','running-interrupt'):
                script=root/'fixture.py'
                script.write_text('import time\nprint("activity",flush=True)\ntime.sleep(0.25)\nraise SystemExit(7)\n',encoding='ascii')
                scope={'allowed':['fixture.py'],'excluded':[]}
                contract=dict(schema=1,command_id='verify',version='1',operation='VERIFY',project_id='fixture',source_identity='a'*40,scope_digest=cp.digest(scope),authority_ref='owned-disposable-fixture',entrypoint='fixture.py',inputs={'fixture.py':cg.file_hash(root,'fixture.py')},runtime='python',hosts=[env['host']],privilege='NORMAL',parameter_schema=[],required_checks=['authority','source','host','scope','recovery'],regression_refs=[])
                prepared=cg.prepare(contract,[]);pin=cp.digest(prepared)
                obs=dict(review_digest=pin,source_identity='a'*40,root_digest=env['root_digest'],host=env['host'],token=env['token'],checks={k:'PASS' for k in contract['required_checks']},inputs=contract['inputs'])
                rec=dict(objective='owned fixture',scope=scope,authority_ref=contract['authority_ref'],source=dict(mode='local',identity='a'*40,standards_digest='1'*64),host_requirements=[env['host']],status='IN_PROGRESS',completed=[],pending=['fixture'],evidence_refs=[],attempt=dict(id='attempt-'+mode,state='PENDING',operation_digest=pin,expected_effect='one fixture',observed_effect_ref=None),next_action='run reviewed fixture',command_refs=[],updated_at=now,accepted=None,protected=False,retained=False)
                before=store.load();s=store.apply(before['generation'],'prepare-'+mode,'save',project_id='fixture',task_id=mode,record=rec)
                events=[]
                def progress(event):
                    events.append(event)
                    if (mode=='terminal-interrupt' and event['state']=='CHILD_EXITED') or (mode=='running-interrupt' and event['state']=='RUNNING'):
                        raise KeyboardInterrupt()
                with (state/(mode+'.log')).open('xb') as log:
                    args=dict(store=store,project_id='fixture',task_id=mode,attempt_id='attempt-'+mode,expected_generation=s['generation'],dispatch_id='dispatch-'+mode,now=now,log=log,progress=progress)
                    # Retain the real fixture handle across the simulated interruption.
                    children=[]
                    popen=cg.subprocess.Popen
                    def launch(*argv,**kwargs):
                        child=popen(*argv,**kwargs)
                        self.addCleanup(child.wait,timeout=5)
                        children.append(child)
                        return child
                    with patch.object(cg.subprocess,'Popen',launch):
                        out=cg.run_python(root,prepared,pin,obs,cp.digest(obs),**args)
                    child,=children
                    self.assertEqual(child.pid,out['pid'])
                    if mode=='failure':
                        self.assertEqual((out['status'],out['exit_code'],out['stage']),('FAIL',7,'CHILD_EXITED'))
                    elif mode=='terminal-interrupt':
                        self.assertEqual((out['status'],out['exit_code'],out['child_state']),('UNVERIFIED',7,'EXITED'))
                    else:
                        self.assertEqual((out['status'],out['exit_code'],out['child_state']),('UNVERIFIED',None,'UNKNOWN'))
                        self.assertEqual(child.wait(timeout=5),7)
                    current=store.load();self.assertEqual(cp.get_task(current,'fixture',mode)['attempt']['state'],'UNKNOWN')
                    args['expected_generation']=current['generation'];args['dispatch_id']='replay-'+mode
                    self.assertEqual(cg.run_python(root,prepared,pin,obs,cp.digest(obs),**args)['status'],'BLOCKED')
                self.assertIn(b'activity',(state/(mode+'.log')).read_bytes())

    @unittest.skipUnless(os.name=='posix','existing guard-run CLI is POSIX only')
    def test_actual_cli_controller_continues_and_reuses_without_replay(self):
        # Use actual Git blobs and two project-native unittest cases. The
        # controller invokes the unchanged guard-run with durable claims;
        # it never interprets a planner exit code as verification success.
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/'project';root.mkdir()
            state=Path(d)/'state';state.mkdir(mode=0o700)
            def git(*args):
                return subprocess.check_output(['git','-C',str(root),*args],text=True).strip()
            git('init','-q');git('config','user.name','Fixture');git('config','user.email','fixture@example.invalid')
            for name,val in [('a',1),('b',2)]:
                (root/(name+'.py')).write_text('VALUE = '+str(val)+'\n',encoding='ascii')
                (root/('test_'+name+'.py')).write_text('import unittest,time\nfrom '+name+' import VALUE\nclass Case(unittest.TestCase):\n    def test_value(self):\n        print("fixture activity",flush=True)\n        time.sleep(1.15)\n        self.assertGreater(VALUE,0)\n',encoding='ascii')
            git('add','.');git('commit','-qm','base')
            def inventory(head):
                out={}
                for row in git('ls-tree','-r',head).splitlines():
                    meta,name=row.split('\t');mode,_,blob=meta.split();out[name]=dict(blob=blob,mode=mode)
                return out
            head=git('rev-parse','HEAD');base=inventory(head)
            environment=cg.actual_environment(root)
            context=cp.digest(dict(environment=environment,python=sys.version,executable=sys.executable,fixture='owned-local'))
            checks={};runs=[]
            store=cp.LocalStore(state,'fixture','local')
            now='2026-12-09T00:00:00Z'
            def execute(name,source,files):
                test='test_'+name+'.py';case='test_'+name+'.Case.test_value';paths=[name+'.py',test]
                scope={'allowed':paths,'excluded':[]}
                contract=dict(schema=1,command_id='verify-'+name,version='1',operation='VERIFY',project_id='fixture',source_identity=source,scope_digest=cp.digest(scope),authority_ref='owned-disposable-fixture',entrypoint=test,inputs={p:cg.file_hash(root,p) for p in paths},runtime='python-unittest',hosts=[environment['host']],privilege='NORMAL',parameter_schema=['unittest_case'],required_checks=['authority','source','host','scope','recovery','imports'],regression_refs=[])
                prep=cg.prepare(contract,[case]);rp=cp.digest(prep)
                obs=dict(review_digest=rp,source_identity=source,root_digest=environment['root_digest'],host=environment['host'],token=environment['token'],checks={k:'PASS' for k in contract['required_checks']},inputs=contract['inputs'])
                # Scope of this test is known: stdlib unittest, only named
                # fixture module, actual current Git tree, no user data.
                task='check-'+name+'-'+str(len(runs));attempt='attempt-'+task;dispatch='dispatch-'+task
                rec=dict(objective='isolated check '+name,scope=scope,authority_ref=contract['authority_ref'],source=dict(mode='local',identity=source,standards_digest='1'*64),host_requirements=[environment['host']],status='IN_PROGRESS',completed=[],pending=[case],evidence_refs=[],attempt=dict(id=attempt,state='PENDING',operation_digest=rp,expected_effect='one named test result',observed_effect_ref=None),next_action='run reviewed fixture',command_refs=[],updated_at=now,accepted=None,protected=False,retained=False)
                before=store.load();s=store.apply(before['generation'],'prepare-'+task,'save',project_id='fixture',task_id=task,record=rec)
                args=['guard-run','--root',str(root),'--mode','local','--domain','fixture','--project','fixture','--task',task,'--state-root',str(state),'--attempt',attempt,'--dispatch-id',dispatch,'--now',now,'--expected-generation',str(s['generation']),'--review-pin',rp,'--observation-pin',cp.digest(obs)]
                child=subprocess.run([sys.executable,'-B','-m','Runtime',*args,'--progress'],
                    input=cp.raw(dict(prepared=prep,observation=obs)),capture_output=True,check=False,timeout=30)
                code,out=child.returncode,json.loads(child.stdout)
                events=[json.loads(row) for row in child.stderr.splitlines()]
                self.assertGreaterEqual(len(events),3)
                self.assertEqual(events[0]['state'],'RUNNING')
                self.assertEqual(events[-1]['state'],'CHILD_EXITED')
                self.assertEqual(events[-1]['exit_code'],0)
                self.assertEqual(events[-1]['completed'],1)
                self.assertTrue(all(e['pid']==out['pid'] and e['unit']=='process' and e['eta']=='UNKNOWN' for e in events))
                self.assertTrue(all(e['completed']==0 and e['exit_code'] is None for e in events[:-1]))
                self.assertTrue(any(e['elapsed_seconds']>=1 and e['state']=='RUNNING' for e in events))
                self.assertEqual(events[-1]['log_bytes'],out['log_bytes'])
                runs.append(name)
                self.assertEqual((code,out['status'],out['child_exit'],out['exit_code']),(2,'UNVERIFIED','PASS',0))
                rawlog=(state/('dispatch-'+dispatch+'.log')).read_bytes()
                self.assertIn(b'Ran 1 test',rawlog);self.assertIn(b'OK',rawlog);self.assertIn(case.encode(),rawlog)
                self.assertEqual(git('rev-parse','HEAD'),source);self.assertEqual(git('status','--porcelain=v1'),'')
                self.assertEqual(inventory(source),files)
                self.assertEqual({p:cg.file_hash(root,p) for p in paths},contract['inputs'])
                claim=store.load();prior=cp.get_task(claim,'fixture',task);self.assertEqual(prior['attempt']['state'],'UNKNOWN')
                # Independently observe terminal test output, pinned inputs
                # and no source effects before settling the exact attempt.
                evidence='sha256:'+hashlib.sha256(rawlog).hexdigest()
                settled=copy.deepcopy(prior);settled['attempt'].update(state='SETTLED',observed_effect_ref=evidence)
                settled.update(status='COMPLETE',completed=[case],pending=[],evidence_refs=[evidence],next_action='complete')
                store.apply(claim['generation'],'settle-'+task,'save',expected_record=cp.digest(prior),project_id='fixture',task_id=task,record=settled)
                self.assertEqual(cp.get_task(store.load(),'fixture',task)['status'],'COMPLETE')
                identity=cp.digest(dict(case=case,inputs=paths,authority='owned-disposable-fixture'))
                return dict(status='PASS',evidence_ref=evidence,check_digest=identity,context_digest=context,input_digest=cp.digest({p:files[p] for p in paths}),candidate_digest=cp.digest(files),candidate_head=source)
            for name in ('a','b'):
                prior=execute(name,head,base)
                checks[name]=dict(**{'class':'mandatory' if name=='a' else 'remaining'},check_digest=prior['check_digest'],inputs=[name+'.py','test_'+name+'.py'],reuse='inputs',prior=prior)
            (root/'a.py').write_text('VALUE = 3\n',encoding='ascii');git('add','a.py');git('commit','-qm','change a');target=git('rev-parse','HEAD');post=inventory(target)
            review=dict(repository_id=1,base_head=head,kind='BUG_FIX',objective='change a',allowed_paths=['a.py'],cause_paths=['a.py'],evidence_refs=['fixture'],base=base,proposed=post)
            current=dict(repository_id=1,head=target,files=post);rp,ip=cp.digest(review),cp.digest(current)
            def plan():
                v=dict(review_pin=rp,current_pin=ip,candidate_digest=cp.digest(post),context_digest=context,risk='routine',checks=checks)
                code,out=self.cli(dict(reviewed=review,current=current,verification=v),'source-plan','--review-pin',rp,'--current-pin',ip,'--observation-pin',cp.digest(v))
                self.assertEqual(code,0);return out['verification']
            first=plan();self.assertEqual(first['next_action'],'RUN_REQUIRED_CHECKS');self.assertEqual(first['pending_checks'],['a']);self.assertEqual(first['checks']['b']['action'],'REUSE')
            for name in first['pending_checks']:checks[name]['prior']=execute(name,target,post)
            final=plan();self.assertEqual(final['next_action'],'REVIEW_ACCEPTANCE');self.assertEqual(final['pending_checks'],[])
            self.assertEqual(final['counts'],{'RUN':0,'REUSE':2,'NOT_SELECTED':0});self.assertEqual(final['acceptance'],'UNVERIFIED')
            self.assertEqual(runs,['a','b','a'])
            self.assertEqual(len(list(state.glob('dispatch-*.log'))),3)
            print('Controller fixture: baseline=2; changed candidate=1; replan=0; user interventions=0; exact attempts settled=3',flush=True)
