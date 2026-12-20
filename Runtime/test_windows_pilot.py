"""Focused pilot: actual cooperating subprocesses, synthetic data only, no network."""
import copy
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch
from . import checkpoint as cp, command_guard as cg, windows_pilot as wp

NOW='2026-12-08T00:00:00Z'
PREPARED={'contract':wp.fixture_contract(),'parameters':[]}
PIN=cp.digest(PREPARED)


def record():
    return dict(objective='synthetic Windows adapter verification',scope=copy.deepcopy(wp.SCOPE),authority_ref=wp.AUTHORITY,
                source={'mode':'local','identity':wp.SOURCE,'standards_digest':'b'*64},host_requirements=['fixture'],status='IN_PROGRESS',
                completed=[],pending=['marker'],evidence_refs=[],attempt={'id':wp.ATTEMPT,'state':'PENDING','operation_digest':PIN,
                'expected_effect':'one synthetic marker','observed_effect_ref':None},next_action='verify fixture',command_refs=['synthetic-verify'],
                updated_at=NOW,accepted=None,protected=False,retained=False)


def store(root):
    return wp.WindowsPilotStore(root) if os.name=='nt' else cp.LocalStore(root,wp.DOMAIN,'local')


def new_root(parent):
    root=parent/('run-'+uuid.uuid4().hex)
    root.mkdir(mode=0o700)
    st=store(root)
    with (root/'fixture.py').open('xb') as f:
        f.write(wp.FIXTURE)
    if os.name=='nt':
        st._verify_state_file(root/'fixture.py',(root/'fixture.py').lstat())
    state=st.apply(0,'plan','save',project_id=wp.PROJECT,task_id=wp.TASK,record=record())
    cp.require(state['generation']==1 and st.load()==state,'initial state readback')
    return root,st


def observation(root):
    env=cg.actual_environment(root)
    return dict(review_digest=PIN,source_identity=wp.SOURCE,root_digest=env['root_digest'],host=env['host'],token=env['token'],
                checks={k:'PASS' for k in wp.CHECKS},inputs={'fixture.py':cg.file_hash(root,'fixture.py')})


def worker(root, dispatch, generation):
    cp.require(dispatch in {'a','b','retry'},'unknown fixture dispatch')
    st=store(root); obs=observation(root)
    if dispatch!='retry':
        with (root/('ready-'+dispatch)).open('xb') as f:
            f.write(b'ready\n')
        deadline=time.monotonic()+15
        while not (root/'start.flag').is_file():
            cp.require(time.monotonic()<deadline,'barrier timeout')
            time.sleep(.02)
    with (root/('dispatch-'+dispatch+'.log')).open('xb') as log:
        result=cg.run_python(root,PREPARED,PIN,obs,cp.digest(obs),store=st,project_id=wp.PROJECT,task_id=wp.TASK,
                             attempt_id=wp.ATTEMPT,expected_generation=generation,dispatch_id=dispatch,now=NOW,log=log)
    print(json.dumps(dict(result=result,review_pin=PIN,token=obs['token']),sort_keys=True))


def start_worker(root,dispatch,generation=1):
    source_root=Path(__file__).resolve().parents[1]
    launcher="import sys,runpy;sys.path.insert(0,sys.argv.pop(1));runpy.run_module('Runtime.test_windows_pilot',run_name='__main__',alter_sys=True)"
    return subprocess.Popen([sys.executable,'-I','-S','-B','-c',launcher,str(source_root),'--worker',str(root),dispatch,str(generation)],
                            cwd=root,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE)


def collect(p):
    stdout,stderr=p.communicate(timeout=30)
    cp.require(p.returncode==0,'worker failed; retain workspace')
    data=json.loads(stdout)
    cp.require(data['review_pin']==PIN,'review pin changed')
    return data


def race(root,st,dispatches):
    workers=[start_worker(root,i) for i in dispatches]
    deadline=time.monotonic()+15
    while not all((root/('ready-'+i)).is_file() for i in dispatches):
        cp.require(all(p.poll() is None for p in workers) and time.monotonic()<deadline,'worker barrier failed')
        time.sleep(.02)
    with (root/'start.flag').open('xb') as f:
        f.write(b'go\n')
    results=[collect(p) for p in workers]
    wins=[x for x in results if x['result'].get('exit_code')==0 and x['result'].get('child_exit')=='PASS']
    losers=[x for x in results if x['result'].get('exit_code') is None and x['result']['status']=='BLOCKED']
    if not wins and all(x['result'].get('exit_code') is None for x in results):
        raise ValueError('synthetic dispatch withheld; inspect retained state and logs')
    cp.require(len(wins)==1 and len(losers)==len(dispatches)-1,'duplicate or missing dispatch')
    cp.require(all(x['token']==wins[0]['token'] for x in results),'competing worker token changed')
    cp.require(wins[0]['result']['status']=='UNVERIFIED','exit alone must not settle effect')
    marker=root/'effect.txt'
    if os.name=='nt':
        st._verify_state_file(marker,marker.lstat())
    cp.require(marker.read_bytes()==b'fixture\n','effect readback mismatch')
    state=st.load(); task=cp.get_task(state,wp.PROJECT,wp.TASK)
    cp.require(state['generation']==2 and task['attempt']['state']=='UNKNOWN','durable claim missing')
    retry=collect(start_worker(root,'retry',2))
    cp.require(retry['result']['status']=='BLOCKED' and retry['result']['exit_code'] is None and st.load()==state,'unknown attempt replayed')
    new=copy.deepcopy(task); new['attempt'].update(state='SETTLED',observed_effect_ref='synthetic-marker:'+hashlib.sha256(marker.read_bytes()).hexdigest())
    new.update(status='COMPLETE',pending=[],completed=['marker'])
    settled=st.apply(2,'settle','save',expected_record=cp.digest(task),project_id=wp.PROJECT,task_id=wp.TASK,record=new)
    cp.require(settled['generation']==3 and st.load()==settled and marker.read_bytes()==b'fixture\n','settlement readback failed')
    return wins[0]['token']


def uncertain_case(parent):
    root,st=new_root(parent); before=st.load(); task=cp.get_task(before,wp.PROJECT,wp.TASK)
    new=copy.deepcopy(task);new['attempt']['state']='UNKNOWN'
    real=os.replace
    def after_effect(a,b):
        real(a,b);raise OSError('synthetic uncertain replacement')
    with patch.object(cp.os,'replace',after_effect):
        try:
            st.apply(1,'uncertain','save',fresh=True,expected_record=cp.digest(task),project_id=wp.PROJECT,task_id=wp.TASK,record=new)
        except OSError:
            pass
        else:
            raise ValueError('injected acknowledgement loss not detected')
    post=st.load()
    cp.require(st.lock.is_file() and post['generation']==2 and cp.get_task(post,wp.PROJECT,wp.TASK)['attempt']['state']=='UNKNOWN','uncertain replacement not preserved')
    return cp.digest(post)


def lock_case(parent):
    root,st=new_root(parent); before=st.load()
    with st.lock.open('xb') as f:
        f.write(b'uncertain\n')
    try:
        st.apply(1,'other','save',expected_record=cp.digest(cp.get_task(before,wp.PROJECT,wp.TASK)),project_id=wp.PROJECT,task_id=wp.TASK,record=record())
    except FileExistsError:
        pass
    else:
        raise ValueError('pre-existing lock was ignored')
    cp.require(st.lock.read_bytes()==b'uncertain\n' and st.load()==before,'pre-existing lock or state changed')


class FocusedTests(unittest.TestCase):
    def test_acl_policy(self):
        u='S-1-5-21-1'; trusted=[(0,0,0x1f01ff,u),(0,0,0x1f01ff,wp.SYSTEM)]
        for token in ('elevated','non_elevated'):
            wp.check_acl(u,trusted,u,token,private_file=True)
            for mask in (2,4,0x40,0x100,0x40000,0x10000000,0x40000000):
                with self.assertRaises(ValueError):wp.check_acl(u,trusted+[(0,0,mask,'S-1-1-0')],u,token)
            with self.assertRaises(ValueError):wp.check_acl(u,trusted+[(0,0,1,'S-1-1-0')],u,token,private_file=True)
            with self.assertRaises(ValueError):wp.check_acl(u,[],u,token)
            with self.assertRaises(ValueError):wp.check_acl(u,trusted+[(5,0,1,u)],u,token)
        with self.assertRaises(ValueError):wp.check_acl(wp.ADMINS,trusted,u,'non_elevated')
        wp.check_acl(wp.ADMINS,trusted,u,'elevated')
        for token in ('elevated','non_elevated'):
            wp.check_acl(wp.SYSTEM,trusted,u,token,profile_ancestor=True)
            with self.assertRaises(ValueError):wp.check_acl(wp.SYSTEM,trusted,u,token)
            with self.assertRaises(ValueError):wp.check_acl(wp.SYSTEM,trusted,u,token,private_file=True,profile_ancestor=True)
            with self.assertRaises(ValueError):wp.check_acl('S-1-5-21-2',trusted,u,token,profile_ancestor=True)
            with self.assertRaises(ValueError):wp.check_acl(wp.SYSTEM,trusted+[(0,0,2,'S-1-1-0')],u,token,profile_ancestor=True)
            with self.assertRaises(ValueError):wp.check_acl(wp.SYSTEM,trusted+[(5,0,1,u)],u,token,profile_ancestor=True)
        # CPython Windows mkdir(0o700): SYSTEM, Administrators, OWNER RIGHTS.
        owner_acl=[(0,3,0x1f01ff,sid) for sid in (wp.SYSTEM,wp.ADMINS,wp.OWNER_RIGHTS)]
        for token in ('elevated','non_elevated'):
            wp.check_acl(u,owner_acl,u,token)
            wp.check_acl(u,owner_acl,u,token,private_file=True)
            with self.assertRaises(ValueError):wp.check_acl('S-1-5-21-2',owner_acl,u,token)
            with self.assertRaises(ValueError):wp.check_acl(u,owner_acl+[(0,0,2,'S-1-1-0')],u,token)
            with self.assertRaises(ValueError):wp.check_acl(u,owner_acl+[(0,0,1,'S-1-1-0')],u,token,private_file=True)
            with self.assertRaises(ValueError):wp.check_acl(u,owner_acl+[(5,0,1,wp.OWNER_RIGHTS)],u,token)
        wp.check_acl(wp.ADMINS,owner_acl,u,'elevated',private_file=True)
        with self.assertRaises(ValueError):wp.check_acl(wp.ADMINS,owner_acl,u,'non_elevated',private_file=True)
        # Check the path binding before any native API access.
        security=object.__new__(wp.WindowsSecurity)
        with tempfile.TemporaryDirectory() as d:
            with patch.dict(os.environ,{'USERPROFILE':d}):
                with self.assertRaisesRegex(ValueError,'profile exception outside exact ancestor'):
                    security.verify(Path(d)/'other',profile_ancestor=True)
                with self.assertRaisesRegex(ValueError,'profile exception outside exact ancestor'):
                    security.verify(Path(d),private_file=True,profile_ancestor=True)
    def test_fixture_binding(self):
        wp.check_record(record())
        for field,value in [('protected',True),('authority_ref','other'),('scope',{'allowed':['all'],'excluded':[]})]:
            changed=record();changed[field]=value
            with self.assertRaises(ValueError):wp.check_record(changed)
    @unittest.skipUnless(os.name=='posix','POSIX regression only')
    def test_posix_race_and_reuse(self):
        with tempfile.TemporaryDirectory() as d:
            parent=Path(d); r,s=new_root(parent); race(r,s,['a','b']); r,s=new_root(parent);race(r,s,['a']);lock_case(parent)
    @unittest.skipUnless(os.name=='posix','POSIX regression only')
    def test_uncertain_replacement_retains_lock(self):
        class RetainStore(cp.LocalStore):
            def _retain_uncertain_lock(self):return True
        with tempfile.TemporaryDirectory() as d:
            st=RetainStore(Path(d),wp.DOMAIN,'local'); real=os.replace
            def after_effect(a,b):
                real(a,b);raise OSError('synthetic uncertain replacement')
            with patch.object(cp.os,'replace',after_effect):
                with self.assertRaises(OSError):st.apply(0,'plan','save',project_id=wp.PROJECT,task_id=wp.TASK,record=record())
            self.assertTrue(st.lock.is_file());self.assertEqual(st.load()['generation'],1)
            with self.assertRaises(FileExistsError):st.apply(1,'other','save',project_id=wp.PROJECT,task_id=wp.TASK,record=record())
    @unittest.skipUnless(os.name=='posix','POSIX regression only')
    def test_windows_adapter_not_available_on_posix(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):wp.WindowsPilotStore(Path(d))
    def test_privilege_and_input_guards(self):
        if os.name!='posix':self.skipTest('isolated POSIX regression')
        with tempfile.TemporaryDirectory() as d:
            root,st=new_root(Path(d)); obs=observation(root)
            wrong=copy.deepcopy(PREPARED);wrong['contract']['privilege']='NON_ELEVATED_REQUIRED' if obs['token']=='elevated' else 'ADMIN_REQUIRED'
            o=copy.deepcopy(obs);o['review_digest']=cp.digest(wrong)
            self.assertEqual(cg.review(root,wrong,cp.digest(wrong),o,cp.digest(o))[0],'FAIL')
            (root/'fixture.py').write_bytes(b'changed')
            self.assertEqual(cg.review(root,PREPARED,PIN,obs,cp.digest(obs))[0],'FAIL')


def host_run():
    completed=[]; token='UNKNOWN'; stage='preflight'; status='BLOCKED'; detail='none'; evidence='None'; code=2
    try:
        cp.require(os.name=='nt','Windows host required')
        parent=wp.pilot_parent(); stage='acl-policy'
        FocusedTests('test_acl_policy').test_acl_policy(); FocusedTests('test_fixture_binding').test_fixture_binding();completed.append('policy');print('STAGE 1/5 ACL policy PASS',flush=True)
        stage='competing-dispatch';root,st=new_root(parent);token=race(root,st,['a','b']);completed.append('race');print('STAGE 2/5 competing dispatch PASS',flush=True)
        stage='same-command-reuse';second,ss=new_root(parent);cp.require(race(second,ss,['a'])==token,'token changed');completed.append('reuse');print('STAGE 3/5 command reuse PASS',flush=True)
        stage='existing-lock';lock_case(parent);completed.append('lock');print('STAGE 4/5 existing lock PASS',flush=True)
        stage='uncertain-replacement';uncertain=uncertain_case(parent);completed.append('uncertain');print('STAGE 5/5 uncertain replacement PASS',flush=True)
        evidence=cp.digest([st.load(),ss.load(),uncertain]);status='PASS';stage='complete';code=0
    except (OSError,ValueError,KeyError,TypeError,AssertionError,subprocess.TimeoutExpired) as e:
        # Do not print arbitrary paths, ACLs or raw logs. Preserve the owned workspace.
        detail=str(e) if isinstance(e,ValueError) and str(e).isascii() and all(c.isalnum() or c in ' -_;' for c in str(e)) and len(str(e))<100 else type(e).__name__
        failures={'duplicate or missing dispatch','competing worker token changed','exit alone must not settle effect','effect readback mismatch','durable claim missing','unknown attempt replayed','settlement readback failed','pre-existing lock was ignored','pre-existing lock or state changed','uncertain replacement not preserved','injected acknowledgement loss not detected','initial state readback','token changed'}
        status='FAIL' if isinstance(e,AssertionError) or detail in failures else 'BLOCKED' if stage=='preflight' else 'UNVERIFIED'
    print('[RESULT_BEGIN]')
    print('Task: Agent Core Rev290 Windows synthetic adapter')
    print('Result: '+status+' | Stage: '+stage+' | Checks: '+str(len(completed))+'/5')
    print('Token: '+token+' | Python: '+'.'.join(map(str,sys.version_info[:3])))
    print('Completed: '+(', '.join(completed) or 'none')+' | Review: '+PIN)
    print('Evidence: '+evidence+' | Exit: '+str(code))
    print('Detail: '+detail+' | Production dispatch: NOT_RUN')
    print('[RESULT_END]')
    return code


if __name__=='__main__':
    if len(sys.argv)==5 and sys.argv[1]=='--worker':worker(Path(sys.argv[2]),sys.argv[3],int(sys.argv[4]))
    elif sys.argv[1:]==['--host']:sys.exit(host_run())
    else:unittest.main()
