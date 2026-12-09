"""Disposable native CLI regression; no external Git, application data, or production mutation."""
import copy, json, os, sys, tempfile, subprocess, hashlib, unittest
from pathlib import Path
from . import checkpoint as cp, command_guard as cg
ROOT=Path(__file__).resolve().parent.parent
NOW='2026-12-09T05:34:10Z'

def cli(action, payload, *args):
    p=subprocess.run([sys.executable,'-B','-m','Runtime',action,*map(str,args)],cwd=ROOT,input=cp.raw(payload),capture_output=True,check=False)
    data=json.loads(p.stdout or p.stderr)
    return p.returncode,data

def record(mode='local', **kw):
    r=dict(objective='isolated completion fixture',scope={'allowed':['verify.py'],'excluded':['external']},authority_ref='fixture-only',source={'mode':mode,'identity':'a'*40,'standards_digest':'b'*64},host_requirements=['fixture'],status='IN_PROGRESS',completed=[],pending=['verify','gui','main'],evidence_refs=['baseline'],attempt=None,next_action='run verification',command_refs=[],updated_at=NOW,accepted=None,protected=False,retained=False,revision=0,sequence=0,previous_digest=None)
    r.update(kw);return r

def op(s,r,name,project='a'):
    old=cp.get_task(s,project,'t');return dict(expected_generation=s['generation'],operation_id=name,action='save',expected_record=cp.digest(old) if old else None,args=dict(project_id=project,task_id='t',record=r))

def obs(old,new,settled,**kw):
    o=dict(record_digest=cp.digest(old),proposed_digest=cp.digest(new),source=new['source'],authority_verified=True,host_verified=True,effects_verified=True,evidence_applicable=True,settled_checks=settled)
    o.update(kw);return o

def snapshot(s,head):
    imgs=cp.git_postimages(s);return dict(head=head,index=imgs.pop('checkpoints/active.json').decode('ascii'),projects={k:v.decode('ascii') for k,v in imgs.items()})

class NativeTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name);self.store=cp.LocalStore(self.root,'fixture','local');self.flags=('--root',self.root,'--domain','fixture','--mode','local');self.r=record()
    def save(self,kind,r,name,observation=None):
        data=dict(event=kind,operation=op(self.store.load(),r,name));flags=self.flags
        if observation is not None:data['observation']=observation;flags+=('--now',NOW,'--observation-pin',cp.digest(observation))
        return cli('checkpoint-save',data,*flags)
    def start(self):
        self.assertEqual(self.save('START',self.r,'start')[0],0)
        return cp.get_task(self.store.load(),'a','t')
    @unittest.skipUnless(os.name=='posix','POSIX native checkpoint writer only')
    def test_premature_completion_and_fresh_process_resume(self):
        old=self.start();n=copy.deepcopy(old);n.update(status='COMPLETE',pending=[],evidence_refs=['baseline'],next_action='complete')
        code,out=self.save('COMPLETE',n,'fake-complete');self.assertEqual(code,2);self.assertEqual(self.store.load()['generation'],1)
        print('premature complete rejected; durable state unchanged',flush=True)
        o=obs(old,old,{});code,out=cli('resume',o,*self.flags,'--project','a','--task','t','--now',NOW,'--observation-pin',cp.digest(o));self.assertEqual((code,out['status'],out['dispatch']),(0,'READY',False));self.assertEqual(out['selection']['record']['pending'],['verify','gui','main'])
        print('fresh CLI process resumes exact record with all 3 pending gates',flush=True)
    @unittest.skipUnless(os.name=='posix','POSIX native checkpoint writer only')
    def test_actual_dispatch_and_independent_partial_settlement_no_replay(self):
        p=self.root/'verify.py';p.write_text("from pathlib import Path\np=Path(__file__).with_name('effect.txt')\nassert not p.exists()\np.write_text('executed once')\nprint('verification passed')\n")
        env=cg.actual_environment(self.root);inputs={'verify.py':hashlib.sha256(p.read_bytes()).hexdigest()}
        contract=dict(schema=1,command_id='verify',version='1',operation='VERIFY',project_id='a',source_identity=self.r['source']['identity'],scope_digest=cp.digest(self.r['scope']),authority_ref=self.r['authority_ref'],entrypoint='verify.py',inputs=inputs,runtime='python',hosts=[env['host']],privilege='NORMAL',parameter_schema=[],required_checks=['authority','source','host','scope','recovery'],regression_refs=['fixture-only'])
        prepared=cg.prepare(contract,[]);pin=cp.digest(prepared);o=dict(review_digest=pin,source_identity=contract['source_identity'],root_digest=env['root_digest'],host=env['host'],token=env['token'],checks={k:'PASS' for k in contract['required_checks']},inputs=inputs)
        self.r['attempt']=dict(id='verify-attempt',state='PENDING',operation_digest=pin,expected_effect='one fixture marker',observed_effect_ref=None)
        self.start()
        args=('--root',self.root,'--state-root',self.root,'--domain','fixture','--mode','local','--project','a','--task','t','--attempt','verify-attempt','--dispatch-id','dispatch-one','--expected-generation','1','--now',NOW,'--review-pin',pin,'--observation-pin',cp.digest(o),'--progress')
        code,out=cli('guard-run',dict(prepared=prepared,observation=o),*args);self.assertEqual((code,out['status'],out['exit_code'],out['effect']),(2,'UNVERIFIED',0,'UNVERIFIED'))
        marker=self.root/'effect.txt';self.assertEqual(marker.read_text(),'executed once');log=self.root/'dispatch-dispatch-one.log';self.assertIn('verification passed',log.read_text());evidence='sha256:'+hashlib.sha256(marker.read_bytes()+log.read_bytes()).hexdigest()
        s=self.store.load();old=cp.get_task(s,'a','t');self.assertEqual(old['attempt']['state'],'UNKNOWN');self.assertEqual(s['generation'],2)
        rr=obs(old,old,{});code,out=cli('resume',rr,*self.flags,'--project','a','--task','t','--now',NOW,'--observation-pin',cp.digest(rr));self.assertEqual((code,out['status']),(2,'RECONCILE_REQUIRED'))
        n=copy.deepcopy(old);n['attempt'].update(state='SETTLED',observed_effect_ref=evidence);n.update(pending=['gui','main'],completed=['verify'],evidence_refs=['baseline',evidence],next_action='Windows GUI pending')
        so=obs(old,n,{'verify':dict(status='PASS',evidence_ref=evidence)},effect_ref=evidence)
        code,out=self.save('AFTER_EFFECT',n,'settle',so);self.assertEqual(code,0);self.assertEqual(self.store.load()['generation'],3)
        final=cp.get_task(self.store.load(),'a','t');self.assertEqual(final['pending'],['gui','main']);self.assertEqual(final['attempt']['state'],'SETTLED')
        # Replay with a new dispatch ID cannot execute: original attempt settled.
        args=list(args);args[args.index('--dispatch-id')+1]='dispatch-replay';args[args.index('--expected-generation')+1]='3'
        code,out=cli('guard-run',dict(prepared=prepared,observation=o),*args);self.assertEqual((code,out['status']),(2,'BLOCKED'));self.assertEqual(marker.read_text(),'executed once');self.assertEqual(self.store.load()['generation'],3)
        print('real child exit 0; independent marker/log verified; only verify cleared; gui/main retained; replay blocked',flush=True)
    def test_git_event_plan_rejects_pending_removal(self):
        s=cp.empty('fixture','git');r=record('git');o=op(s,r,'start','123');s=cp.transition(s,o['expected_generation'],o['operation_id'],'save',expected_record=None,**o['args']);head='a'*40;old=cp.get_task(s,'123','t');n=copy.deepcopy(old);n.update(pending=[],status='COMPLETE',next_action='done');p=op(s,n,'fake','123');data=dict(snapshot=snapshot(s,head),event='COMPLETE',operation=p);code,out=cli('git-event-plan',data,'--domain','fixture','--head',head);self.assertEqual(code,2)
        print('remote event plan rejects unsupported completion',flush=True)
    def test_legacy_git_plan_must_not_bypass_completion(self):
        s=cp.empty('fixture','git');r=record('git');o=op(s,r,'start','123');s=cp.transition(s,o['expected_generation'],o['operation_id'],'save',expected_record=None,**o['args']);head='a'*40;n=copy.deepcopy(cp.get_task(s,'123','t'));n.update(pending=[],status='COMPLETE',next_action='done');code,out=cli('git-plan',dict(snapshot=snapshot(s,head),operation=op(s,n,'fake','123')),'--domain','fixture','--head',head);self.assertEqual(code,2,'legacy git-plan accepts unsupported completion')
    def test_legacy_non_settlement_git_plan_compatible(self):
        s=cp.empty('fixture','git');r=record('git');head='a'*40
        code,out=cli('git-plan',dict(snapshot=snapshot(s,head),operation=op(s,r,'start','123')),'--domain','fixture','--head',head)
        self.assertEqual(code,0);self.assertTrue(out['changed'])
        s=cp.git_snapshot(out['postimages']['checkpoints/active.json'].encode('ascii'),{k:v.encode('ascii') for k,v in out['postimages'].items() if k!='checkpoints/active.json'})
        old=cp.get_task(s,'123','t');n=copy.deepcopy(old);n['next_action']='review candidate'
        code,out=cli('git-plan',dict(snapshot=snapshot(s,head),operation=op(s,n,'edit','123')),'--domain','fixture','--head',head)
        self.assertEqual(code,0);self.assertTrue(out['changed']);self.assertEqual(out['generation'],2)
        select=dict(expected_generation=s['generation'],operation_id='select',action='select',expected_record=cp.digest(old),args=dict(project_id='123',task_id='t',explicit=True))
        code,out=cli('git-plan',dict(snapshot=snapshot(s,head),operation=select),'--domain','fixture','--head',head)
        self.assertEqual(code,0);self.assertTrue(out['changed'])
    def test_git_event_plan_bound_completion(self):
        s=cp.empty('fixture','git');r=record('git');o=op(s,r,'start','123');s=cp.transition(s,o['expected_generation'],o['operation_id'],'save',expected_record=None,**o['args']);head='a'*40
        old=cp.get_task(s,'123','t');n=copy.deepcopy(old);n.update(status='COMPLETE',completed=list(old['pending']),pending=[],evidence_refs=['baseline','proof-verify','proof-gui','proof-main','final-proof'],next_action='done')
        o=obs(old,n,{k:dict(status='PASS',evidence_ref='proof-'+k) for k in old['pending']},completion_ref='final-proof')
        code,out=cli('git-event-plan',dict(snapshot=snapshot(s,head),event='COMPLETE',operation=op(s,n,'complete','123'),observation=o),'--domain','fixture','--head',head,'--now',NOW,'--observation-pin',cp.digest(o))
        self.assertEqual(code,0);self.assertEqual(out['generation'],2)
        state=cp.git_snapshot(out['postimages']['checkpoints/active.json'].encode('ascii'),{k:v.encode('ascii') for k,v in out['postimages'].items() if k!='checkpoints/active.json'})
        self.assertEqual(cp.get_task(state,'123','t')['status'],'COMPLETE')
    @unittest.skipUnless(os.name=='posix','POSIX native checkpoint writer only')
    def test_attempt_only_bound_settlement_keeps_pending(self):
        self.r['attempt']=dict(id='pending',state='PENDING',operation_digest='a'*64,expected_effect='one fixture marker',observed_effect_ref=None)
        old=self.start();n=copy.deepcopy(old);n['attempt'].update(state='SETTLED',observed_effect_ref='fixture-proof');n['evidence_refs'].append('fixture-proof')
        o=obs(old,n,{},effect_ref='fixture-proof');code,out=self.save('AFTER_EFFECT',n,'settle',o)
        self.assertEqual(code,0);r=cp.get_task(self.store.load(),'a','t');self.assertEqual(r['pending'],old['pending']);self.assertEqual(r['attempt']['state'],'SETTLED')
    def test_legacy_git_plan_denies_attempt_only_and_new_complete(self):
        s=cp.empty('fixture','git');r=record('git',status='COMPLETE',pending=[]);head='a'*40
        code,out=cli('git-plan',dict(snapshot=snapshot(s,head),operation=op(s,r,'fake-new','123')),'--domain','fixture','--head',head);self.assertEqual(code,2)
        r=record('git',attempt=dict(id='pending',state='PENDING',operation_digest='a'*64,expected_effect='one fixture marker',observed_effect_ref=None));o=op(s,r,'start','123');s=cp.transition(s,o['expected_generation'],o['operation_id'],'save',expected_record=None,**o['args'])
        n=copy.deepcopy(cp.get_task(s,'123','t'));n['attempt'].update(state='SETTLED',observed_effect_ref='unobserved')
        code,out=cli('git-plan',dict(snapshot=snapshot(s,head),operation=op(s,n,'fake-settle','123')),'--domain','fixture','--head',head);self.assertEqual(code,2)
    @unittest.skipUnless(os.name=='posix','POSIX native checkpoint writer only')
    def test_unobserved_attempt_settlement_must_not_allow_replay(self):
        self.r['attempt']=dict(id='pending',state='PENDING',operation_digest='a'*64,expected_effect='one fixture marker',observed_effect_ref=None)
        old=self.start();n=copy.deepcopy(old);n['attempt'].update(state='SETTLED',observed_effect_ref='unobserved');code,out=self.save('AFTER_EFFECT',n,'fake-settle');self.assertEqual(code,2,'unobserved attempt settlement accepted')

if __name__=='__main__':unittest.main(verbosity=2)
