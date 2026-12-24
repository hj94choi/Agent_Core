"""Synthetic non-sensitive regression and actual process/CAS checks."""
import copy
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from . import checkpoint as cp, command_guard as cg

NOW='2026-12-08T00:00:00Z'
LATER='2027-03-12T00:00:00Z'
SRC='a'*40
H='b'*64

def record(mode='local', **kw):
    r=dict(objective='synthetic task',scope={'allowed':['fixture'],'excluded':['external']},authority_ref='fixture-owner',source={'mode':mode,'identity':SRC,'standards_digest':H},host_requirements=['fixture'],status='IN_PROGRESS',completed=[],pending=['verify'],evidence_refs=[],attempt=None,next_action='verify fixture',command_refs=[],updated_at=NOW,accepted=None,protected=False,retained=False)
    r.update(kw);return r

def save(s,p,t,r,op):
    old=cp.get_task(s,p,t)
    return cp.transition(s,s['generation'],op,'save',expected_record=cp.digest(old) if old else None,project_id=p,task_id=t,record=r)

def select(s,p,t,op):
    return cp.transition(s,s['generation'],op,'select',expected_record=cp.digest(cp.get_task(s,p,t)),project_id=p,task_id=t,explicit=True)

class CheckpointTests(unittest.TestCase):
    def test_select_switch_and_background(self):
        s=save(cp.empty('fixture','local'),'a','t',record(),'op1');s=select(s,'a','t','op2')
        s=save(s,'b','t',record(),'op3');self.assertEqual(cp.resolve(s)['pointer']['project_id'],'a')
        s=select(s,'b','t','op4');self.assertEqual(cp.resolve(s)['pointer']['project_id'],'b')
        s=select(s,'a','t','op5');self.assertEqual(cp.resolve(s)['pointer']['project_id'],'a')
        self.assertEqual(s['last_sequence'],2)
    def test_ambiguous_and_terminal(self):
        s=save(cp.empty('fixture','local'),'a','t',record(),'op1');s=save(s,'a','u',record(),'op2')
        self.assertEqual(cp.resolve(s,explicit=('a',None))['status'],'BLOCKED')
        s=select(s,'a','t','op3');s=save(s,'a','t',record(status='COMPLETE',pending=[]),'op4')
        self.assertEqual(cp.resolve(s)['record']['status'],'COMPLETE')
        with self.assertRaises(ValueError):save(s,'a','t',record(),'op5')
    def test_project_resume_uses_unfinished_task(self):
        s = cp.empty('fixture', 'local')
        s = save(s, 'studio', 'old', record(status='COMPLETE', pending=[]), 'op1')
        s = select(s, 'studio', 'old', 'op2')
        s = save(s, 'studio', 'current', record(status='WAITING_OWNER',
            pending=['result'], command_refs=['reviewed-command']), 'op3')
        s = save(s, 'core', 'different', record(), 'op4')
        found = cp.resolve(s, explicit=('studio', None))
        self.assertEqual(found['pointer']['task_id'], 'current')
        self.assertEqual(found['record']['command_refs'], ['reviewed-command'])
        self.assertEqual(cp.resolve(s, explicit=('core', None))['pointer']['project_id'], 'core')
        self.assertEqual(cp.resolve(s, explicit=('studio', 'old'))['record']['status'], 'COMPLETE')

    def test_project_resume_preserves_ambiguity(self):
        s = cp.empty('fixture', 'local')
        s = save(s, 'studio', 'old', record(status='COMPLETE', pending=[]), 'op1')
        s = select(s, 'studio', 'old', 'op2')
        s = save(s, 'studio', 'a', record(), 'op3')
        s = save(s, 'studio', 'b', record(), 'op4')
        self.assertEqual(cp.resolve(s, explicit=('studio', None))['reason'], 'AMBIGUOUS_OR_MISSING_TASK')
        s = save(s, 'core', 'done', record(status='COMPLETE', pending=[]), 'op5')
        self.assertEqual(cp.resolve(s, explicit=('core', None))['status'], 'BLOCKED')
        self.assertEqual(cp.resolve(s, explicit=('studio', 'a'))['status'], 'SELECTED')

    def test_noop_and_conflict(self):
        s=save(cp.empty('fixture','local'),'a','t',record(),'op1');self.assertIs(save(s,'a','t',record(),'op2'),s)
        with self.assertRaises(cp.Conflict):cp.transition(s,0,'op3','save',project_id='b',task_id='t',record=record())
    def test_replay_same_id_different_content(self):
        s=save(cp.empty('fixture','local'),'a','t',record(),'op1')
        with self.assertRaises(cp.Conflict):cp.transition(s,0,'op1','save',project_id='a',task_id='t',record=record(objective='different'))
    def test_corrupt_and_duplicate(self):
        with self.assertRaises(ValueError):cp.decode(b'{"a":1,"a":2}\n')
        s=save(cp.empty('fixture','local'),'a','t',record(),'op1');s=select(s,'a','t','op2');s['active']['digest']=H
        with self.assertRaises(ValueError):cp.validate(s)
    def test_git_domain_and_exact_snapshot(self):
        s=save(cp.empty('fixture','git'),'123','t',record('git'),'op1');files=cp.git_postimages(s)
        index=files.pop('checkpoints/active.json');self.assertEqual(cp.git_snapshot(index,files),s)
        with self.assertRaises(ValueError):cp.git_snapshot(index,{})
        with self.assertRaises(ValueError):cp.git_postimages(cp.empty('fixture','local'))
    def test_attempt_and_stale(self):
        a=dict(id='attempt',state='PENDING',operation_digest=H,expected_effect='fixture output',observed_effect_ref=None)
        s=save(cp.empty('fixture','local'),'a','t',record(attempt=a),'op1');r=cp.get_task(s,'a','t')
        self.assertEqual(cp.reconcile(r,{},NOW),'RECONCILE_REQUIRED')
        with self.assertRaises(ValueError):save(s,'a','t',record(),'op2')
        r=record();obs=dict(authority_verified=True,host_verified=True,effects_verified=True,evidence_applicable=True,source=r['source'])
        self.assertEqual(cp.reconcile(r,obs,LATER),'STALE');self.assertEqual(cp.reconcile(r,obs,NOW),'READY')
    def test_history_and_no_replay(self):
        a=dict(id='attempt',state='PENDING',operation_digest=H,expected_effect='fixture output',observed_effect_ref=None)
        s=save(cp.empty('fixture','local'),'a','t',record(attempt=a),'op1')
        b=copy.deepcopy(a);b['state']='UNKNOWN';s=save(s,'a','t',record(attempt=b),'op2')
        self.assertEqual(cp.resolve(s,sequence=1)['status'],'HISTORICAL_REFERENCE')
        with self.assertRaises(ValueError):save(s,'a','t',record(attempt=a),'op3')
        b.update(state='SETTLED',observed_effect_ref='fixture-observation');s=save(s,'a','t',record(attempt=b),'op4')
        with self.assertRaises(ValueError):save(s,'a','t',record(attempt=a),'op5')
        s=save(s,'a','t',record(),'op6')
        with self.assertRaises(ValueError):save(s,'a','t',record(attempt=a),'op7')
    def test_accept_and_prune(self):
        s=save(cp.empty('fixture','local'),'a','t',record(status='COMPLETE',pending=[]),'op1');r=cp.get_task(s,'a','t')
        self.assertEqual(len(cp.plan_prune(s,LATER)),1)
        s=cp.transition(s,s['generation'],'op2','accept',expected_record=cp.digest(r),project_id='a',task_id='t',sequence=r['sequence'],source=r['source'],scope=r['scope'],approval_ref='fixture-approval',updated_at=NOW)
        self.assertEqual(cp.plan_prune(s,LATER),[])
    @unittest.skipUnless(os.name == 'posix', 'POSIX local writer; Windows uses the separate pilot')
    def test_real_local_store_cli_and_lock(self):
        with tempfile.TemporaryDirectory() as d:
            st=cp.LocalStore(Path(d),'fixture','local');s=st.apply(0,'op1','save',project_id='a',task_id='t',record=record());s=st.apply(1,'op2','select',expected_record=cp.digest(cp.get_task(s,'a','t')),project_id='a',task_id='t',explicit=True)
            out=subprocess.check_output([sys.executable,'-B','-m','Runtime','resolve','--root',d,'--domain','fixture','--mode','local'],text=True);self.assertEqual(json.loads(out)['pointer']['project_id'],'a')
            with self.assertRaises(cp.Conflict):st.apply(0,'op3','save',project_id='b',task_id='t',record=record())
            st.lock.write_text('uncertain');
            with self.assertRaises(FileExistsError):st.apply(2,'op4','save',project_id='b',task_id='t',record=record())
            self.assertEqual(st.lock.read_text(),'uncertain')
    @unittest.skipUnless(os.name == 'posix', 'POSIX local writer; Windows uses the separate pilot')
    def test_real_two_process_local_conflict(self):
        with tempfile.TemporaryDirectory() as d:
            worker='from Runtime import checkpoint as c; from Runtime.test_pilot import record; from pathlib import Path; import sys; s=c.LocalStore(Path(sys.argv[1]),"fixture","local"); s.apply(0,sys.argv[2],"save",project_id=sys.argv[2],task_id="t",record=record())'
            procs=[subprocess.Popen([sys.executable,'-B','-c',worker,d,p],stdout=subprocess.PIPE,stderr=subprocess.PIPE) for p in ('a','b')]
            for proc in procs:proc.communicate()
            self.assertEqual(sum(proc.returncode==0 for proc in procs),1)
            s=cp.LocalStore(Path(d),'fixture','local').load();self.assertEqual(s['last_sequence'],1);self.assertEqual(len(s['projects']),1)
    def test_real_git_cas(self):
        with tempfile.TemporaryDirectory() as d:
            def git(*args,input=None,check=True):
                return subprocess.run(['git','-C',d,*args],input=input,text=True,capture_output=True,check=check)
            git('init','--bare','-q');git('config','user.name','Fixture');git('config','user.email','fixture@example.invalid')
            tree=git('mktree',input='').stdout.strip();base=git('commit-tree',tree,'-m','base').stdout.strip();git('update-ref','refs/heads/pilot',base)
            worker='from Runtime import checkpoint as c; from Runtime.test_pilot import record; from pathlib import Path; import sys; s=c.GitStore(Path(sys.argv[1]),"fixture","pilot"); s.apply(sys.argv[2],0,sys.argv[3],"save",project_id=sys.argv[3],task_id="t",record=record("git"))'
            procs=[subprocess.Popen([sys.executable,'-B','-c',worker,d,base,p],stdout=subprocess.PIPE,stderr=subprocess.PIPE) for p in ('123','456')]
            for proc in procs:proc.communicate()
            self.assertEqual(sum(proc.returncode==0 for proc in procs),1)
            st=cp.GitStore(Path(d),'fixture','pilot');head,s=st.load();self.assertEqual(s['last_sequence'],1);self.assertEqual(len(s['projects']),1)
            self.assertEqual(git('rev-parse',head+'^').stdout.strip(),base)
            project=next(iter(s['projects']));record_digest=cp.digest(cp.get_task(s,project,'t'))
            child,updated=st.apply(head,1,'select','select',expected_record=record_digest,project_id=project,task_id='t',explicit=True)
            self.assertEqual(st.load(),(child,updated));self.assertEqual(cp.resolve(updated)['pointer']['project_id'],project)
            with self.assertRaises(cp.Conflict):st.apply(base,0,'old','save',project_id='789',task_id='t',record=record('git'))

class ChildObservationTests(unittest.TestCase):
    def test_interruption_reaps_live_child_without_waiting_or_killing(self):
        # Only this test can release the child. A synchronous wait would time out.
        args=[sys.executable,'-I','-S','-B','-c',
              'import sys; sys.exit(0 if sys.stdin.buffer.read(1)==b"x" else 7)']
        for error in (BrokenPipeError('private'), KeyboardInterrupt(), RuntimeError('callback')):
            with self.subTest(error=type(error).__name__), subprocess.Popen(args,stdin=subprocess.PIPE) as child:
                done=threading.Event()
                waiter=[]
                wait=child.wait
                def collect():
                    waiter.append(threading.current_thread())
                    wait(timeout=10)
                    done.set()
                def report(event):
                    self.assertEqual(event['state'],'RUNNING')
                    if not isinstance(error,KeyboardInterrupt):
                        raise error
                def observe():
                    return cg._observe_child(child,time.monotonic(),lambda: 5,5,report)
                with patch.object(child,'wait',collect), patch.object(cg,'time',wraps=time) as clock:
                    clock.sleep.side_effect=error
                    if isinstance(error,RuntimeError):
                        with self.assertRaises(RuntimeError) as raised:
                            observe()
                        self.assertIs(raised.exception,error)
                    else:
                        result=observe()
                        self.assertEqual(result['status'],'UNVERIFIED')
                        self.assertEqual((result['stage'],result['child_state']),('WAIT_CHILD','UNKNOWN'))
                        self.assertEqual((result['pid'],result['exit_code'],result['log_bytes']),(child.pid,None,5))
                        self.assertEqual(result['error_type'],type(error).__name__)
                        self.assertNotIn('private',str(result))
                        self.assertFalse(result['automatic_retry'])
                    self.assertIsNone(child.returncode)
                    child.stdin.write(b'x')
                    child.stdin.flush()
                    self.assertTrue(done.wait(10))
                    self.assertEqual(child.returncode,0)
                    self.assertEqual(len(waiter),1)
                    self.assertTrue(waiter[0].daemon)

    def test_completed_child_preserves_observed_exit_even_if_reporting_fails(self):
        with subprocess.Popen([sys.executable,'-I','-S','-B','-c','raise SystemExit(7)']) as child:
            self.assertEqual(child.wait(timeout=10),7)
            def broken(event):
                self.assertEqual(event['state'],'CHILD_EXITED')
                raise BrokenPipeError
            with patch.object(cg.threading,'Thread') as background:
                result=cg._observe_child(child,time.monotonic(),lambda: 0,0,broken)
                self.assertEqual((result['status'],result['exit_code']),('UNVERIFIED',7))
                self.assertEqual((result['stage'],result['child_state']),('CHILD_EXITED','EXITED'))
                normal=cg._observe_child(child,time.monotonic(),lambda: 0,0,None)
                self.assertEqual((normal['status'],normal['effect']),('FAIL','UNVERIFIED'))
                background.assert_not_called()


class GuardTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        self.script=self.root/'build.py';self.script.write_text('from pathlib import Path\nimport time\ntime.sleep(.12)\np=Path("effect.txt")\np.write_text((p.read_text() if p.exists() else "")+"x")\n')
        c=dict(schema=1,command_id='build',version='1',operation='BUILD',project_id='a',source_identity=SRC,scope_digest=cp.digest(record()['scope']),authority_ref='fixture-owner',entrypoint='build.py',inputs={'build.py':hashlib.sha256(self.script.read_bytes()).hexdigest()},runtime='python',hosts=[sys.platform],privilege='NORMAL',parameter_schema=[],required_checks=['authority','source','host','scope','recovery'],regression_refs=['synthetic'])
        self.prepared=cg.prepare(c,[]);self.pin=cp.digest(self.prepared)
        self.obs=dict(review_digest=self.pin,source_identity=SRC,root_digest=cg.root_identity(self.root),host=sys.platform,token=cg.actual_environment(self.root)['token'],checks={k:'PASS' for k in c['required_checks']},inputs=c['inputs'].copy());self.obs_pin=cp.digest(self.obs)
    def review(self):return cg.review(self.root,self.prepared,self.pin,self.obs,self.obs_pin)[0]
    def test_exact_and_changed_input(self):
        self.assertEqual(self.review(),'PASS');self.script.write_text('changed');self.assertEqual(self.review(),'FAIL')
    def test_deleted_input(self):
        self.script.unlink();self.assertEqual(self.review(),'FAIL')
    def test_independent_command_render_processes(self):
        command=[sys.executable,'-B','-m','Runtime','guard-render','--root',str(self.root),'--review-pin',self.pin,'--observation-pin',self.obs_pin]
        body=cp.raw(dict(prepared=self.prepared,observation=self.obs))
        a=subprocess.run(command,input=body,capture_output=True,check=True);b=subprocess.run(command,input=body,capture_output=True,check=True)
        self.assertEqual(a.stdout,b.stdout);self.assertEqual(json.loads(a.stdout)['review_digest'],self.pin)
        self.script.unlink();c=subprocess.run(command,input=body,capture_output=True);self.assertEqual(c.returncode,1);self.assertEqual(json.loads(c.stdout)['status'],'FAIL')
    def test_missing_exit(self):
        self.assertEqual(cg.reconcile_exit(None),'UNVERIFIED');self.assertEqual(cg.reconcile_exit(0),'UNVERIFIED');self.assertEqual(cg.reconcile_exit(1),'FAIL');self.assertEqual(cg.reconcile_exit(0,True),'PASS')
    def test_pin_and_required_checks(self):
        self.obs['checks'].pop('authority');self.obs_pin=cp.digest(self.obs);self.assertEqual(self.review(),'UNVERIFIED')
        self.obs['checks']['scope']='FAIL';self.obs_pin=cp.digest(self.obs);self.assertEqual(self.review(),'FAIL')
    def test_host_and_token(self):
        self.obs['host']='wrong';self.obs_pin=cp.digest(self.obs);self.assertEqual(self.review(),'FAIL')
    @unittest.skipUnless(os.name == 'posix', 'POSIX guarded execution; Windows uses the separate pilot')
    def test_native_actual_once(self):
        st=cp.LocalStore(self.root,'fixture','local');a=dict(id='attempt',state='PENDING',operation_digest=self.pin,expected_effect='one write',observed_effect_ref=None);s=st.apply(0,'plan','save',project_id='a',task_id='t',record=record(attempt=a));progress=[]
        with (self.root/'log.txt').open('wb') as log:
            kw=dict(store=st,project_id='a',task_id='t',attempt_id='attempt',expected_generation=s['generation'],dispatch_id='dispatch',now=NOW,log=log,progress=progress.append)
            result=cg.run_python(self.root,self.prepared,self.pin,self.obs,self.obs_pin,**kw)
            retry=cg.run_python(self.root,self.prepared,self.pin,self.obs,self.obs_pin,**kw)
        self.assertEqual(result['exit_code'],0);self.assertEqual(result['status'],'UNVERIFIED');self.assertEqual(retry['status'],'BLOCKED');self.assertEqual((self.root/'effect.txt').read_text(),'x');self.assertTrue(progress);self.assertEqual(cp.get_task(st.load(),'a','t')['attempt']['state'],'UNKNOWN');self.assertIn('[RESULT_BEGIN]',cg.result_text('attempt',result))
    def test_required_input_symlink(self):
        self.script.rename(self.root/'original.py')
        try:
            self.script.symlink_to(self.root/'original.py')
        except OSError as exc:
            if getattr(exc, 'winerror', None) == 1314:
                self.skipTest('The current Windows token cannot create symbolic links')
            raise
        self.assertNotEqual(self.review(),'PASS')

if __name__=='__main__':unittest.main()
