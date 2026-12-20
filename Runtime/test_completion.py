import copy
import unittest
from . import checkpoint as cp

NOW='2026-12-09T05:07:00Z'

def record(**kw):
    rec=dict(objective='synthetic completion fixture',scope={'allowed':['fixture'],'excluded':['external']},authority_ref='fixture-owner',source={'mode':'local','identity':'a'*40,'standards_digest':'b'*64},host_requirements=['fixture'],status='IN_PROGRESS',completed=[],pending=['gui','main'],evidence_refs=['baseline'],attempt=None,next_action='verify fixture',command_refs=[],updated_at=NOW,accepted=None,protected=False,retained=False,revision=0,sequence=0,previous_digest=None)
    rec.update(kw)
    return rec

def operation(s,r,name='event'):
    old=cp.get_task(s,'a','t')
    return dict(expected_generation=s['generation'],operation_id=name,action='save',expected_record=cp.digest(old) if old else None,args=dict(project_id='a',task_id='t',record=r))

def state(r=None):
    s=cp.empty('fixture','local')
    op=operation(s,r or record(),'start')
    return cp.transition(s,op['expected_generation'],op['operation_id'],'save',expected_record=op['expected_record'],**op['args'])

def obs(old,new,**kw):
    o=dict(record_digest=cp.digest(old),proposed_digest=cp.digest(new),source=new['source'],authority_verified=True,host_verified=True,effects_verified=True,evidence_applicable=True,settled_checks={x:dict(status='PASS',evidence_ref='proof-'+x) for x in set(old['pending'])-set(new['pending'])},completion_ref='final-proof')
    o.update(kw)
    return o

def event(s,new,kind='COMPLETE',observation=None,pin=None):
    return cp.event_plan(s,kind,operation(s,new),observation=observation,observation_pin=cp.digest(observation) if observation is not None and pin is None else pin,now=NOW)

class CompletionTests(unittest.TestCase):
    def setUp(self):
        self.s=state();self.old=cp.get_task(self.s,'a','t');self.new=copy.deepcopy(self.old);self.new.update(status='COMPLETE',completed=['gui','main'],pending=[],evidence_refs=['baseline','proof-gui','proof-main','final-proof'],next_action='complete')
    def refuse(self,new=None,kind='COMPLETE',observation=None,pin=None):
        before=cp.digest(self.s)
        with self.assertRaises(ValueError):event(self.s,new or self.new,kind,observation,pin)
        self.assertEqual(before,cp.digest(self.s))
    def test_no_evidence(self):self.refuse()
    def test_disguised_complete(self):self.refuse(kind='IMPLEMENTED',observation=obs(self.old,self.new))
    def test_missing_one_required_check(self):
        o=obs(self.old,self.new);o['settled_checks'].pop('gui');self.refuse(observation=o)
    def test_failed_check(self):
        o=obs(self.old,self.new);o['settled_checks']['gui']['status']='FAIL';self.refuse(observation=o)
    def test_different_candidate(self):
        o=obs(self.old,self.new);o['source']={**o['source'],'identity':'c'*40};self.refuse(observation=o)
    def test_wrong_pin(self):self.refuse(observation=obs(self.old,self.new),pin='f'*64)
    def test_changed_postimage(self):
        o=obs(self.old,self.new);new=copy.deepcopy(self.new);new['next_action']='different';self.refuse(new,observation=o)
    def test_lost_prior_evidence(self):
        n=copy.deepcopy(self.new);n['evidence_refs'].remove('baseline');self.refuse(n,observation=obs(self.old,n))
    def test_source_only_cannot_clear_gui(self):
        n=copy.deepcopy(self.old);n['pending']=['main'];self.refuse(n,'IMPLEMENTED')
    def test_independent_partial_settlement(self):
        n=copy.deepcopy(self.old);n['pending']=['main'];n['completed']=['gui'];n['evidence_refs']+=['proof-gui'];post=event(self.s,n,'VERIFIED',obs(self.old,n));self.assertEqual(cp.get_task(post,'a','t')['pending'],['main'])
    def test_partial_settlement_preserves_blocked_work(self):
        n=copy.deepcopy(self.old);n.update(status='BLOCKED',pending=['main'],completed=['gui'],evidence_refs=['baseline','proof-gui']);post=event(self.s,n,'BLOCKER',obs(self.old,n));self.assertEqual(cp.get_task(post,'a','t')['status'],'BLOCKED');self.assertEqual(cp.get_task(post,'a','t')['pending'],['main'])
    def test_observation_without_actual_effect_verification(self):
        self.refuse(observation=obs(self.old,self.new,effects_verified=False))
    def test_missing_completion_ref(self):
        self.refuse(observation=obs(self.old,self.new,completion_ref='unrecorded'))
    def test_actual_transition_and_history(self):
        post=event(self.s,self.new,observation=obs(self.old,self.new));self.assertEqual(cp.get_task(post,'a','t')['status'],'COMPLETE');self.assertEqual(post['generation'],self.s['generation']+1);self.assertEqual(post['projects']['a']['history']['1']['record'],self.old);cp.validate(post)
    def test_noop_preserved(self):
        self.assertEqual(event(self.s,self.old,'NO_CHANGE'),self.s)
    def test_plan_preserved(self):
        n=copy.deepcopy(self.old);n['next_action']='review exact candidate';post=event(self.s,n,'IMPLEMENTED');self.assertEqual(cp.get_task(post,'a','t')['pending'],self.old['pending'])
    def test_unsettled_effect_refused_and_bound_settlement_accepted(self):
        s=state(record(attempt=dict(id='x',state='PENDING',operation_digest='a'*64,expected_effect='one',observed_effect_ref=None)));old=cp.get_task(s,'a','t');n=copy.deepcopy(old);n.update(status='COMPLETE',pending=[],evidence_refs=['baseline','proof-gui','proof-main','final-proof','effect-proof']);n['attempt'].update(state='SETTLED',observed_effect_ref='effect-proof');o=obs(old,n,effect_ref='effect-proof')
        with self.assertRaises(ValueError):event(s,n,observation=o)
        with self.assertRaises(ValueError):event(s,n,'AFTER_EFFECT',obs(old,n,effect_ref='wrong'))
        self.assertEqual(cp.get_task(event(s,n,'AFTER_EFFECT',o),'a','t')['status'],'COMPLETE')
