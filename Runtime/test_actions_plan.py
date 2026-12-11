"""Actions-aware source planning, synthetic observations only; no CI dispatch."""
import unittest
from . import checkpoint as cp, command_guard as cg


class ActionsPlanTests(unittest.TestCase):
    def setUp(self):
        base={'app.py':dict(blob='a'*40,mode='100644')}
        post={'app.py':dict(blob='b'*40,mode='100644')}
        self.review=dict(repository_id=1,base_head='1'*40,kind='BUG_FIX',objective='repair',allowed_paths=['app.py'],cause_paths=['app.py'],evidence_refs=['repro'],base=base,proposed=post)
        self.current=dict(repository_id=1,head='1'*40,files=base)
        self.checks={k:dict(**{'class':kind},check_digest=c*64,inputs=['app.py'],reuse='inputs',prior=None) for k,kind,c in [('local','affected','a'),('release','mandatory','b'),('extra','affected','c')]}
        self.actions=dict(effect=True,trigger='NONE',trigger_minutes=0,remaining_minutes=None,checks={},observation_ref='fixture:observed')

    def envelope(self):
        return dict(review_pin=cp.digest(self.review),current_pin=cp.digest(self.current),candidate_digest=cp.digest(self.review['proposed']),context_digest='d'*64,risk='routine',checks=self.checks,actions=self.actions)

    def plan(self,legacy=False):
        v=self.envelope()
        if legacy:del v['actions']
        return cg.optimized_source_plan(self.review,self.current,v['review_pin'],v['current_pin'],v,cp.digest(v))

    def receipt(self,key):
        c=self.checks[key];post=self.review['proposed']
        c['prior']=dict(status='PASS',evidence_ref='fixture:receipt',check_digest=c['check_digest'],context_digest='d'*64,input_digest=cp.digest(post),candidate_digest=cp.digest(post),candidate_head='2'*40)

    def remote(self,key,minutes,automatic=False):
        self.actions['checks'][key]=dict(minutes=minutes,automatic=automatic)

    def test_no_trigger_unknown_budget_allows_source_and_local(self):
        out=self.plan();v=out['verification'];self.assertEqual(out['status'],'PLAN_READY')
        self.assertTrue(out['writes']);self.assertEqual(v['actions']['planned_minutes'],0)
        self.assertEqual(v['next_action'],'RUN_LOCAL_CHECKS');self.assertEqual(v['checks']['release']['execution'],'LOCAL')
        self.assertFalse(v['dispatch']);self.assertEqual(v['acceptance'],'UNVERIFIED')

    def test_unknown_and_unnecessary_trigger_withhold_writes_not_checks(self):
        for trigger,reason in [('UNKNOWN','ACTIONS_TRIGGER_UNKNOWN'),('UNNECESSARY','ACTIONS_TRIGGER_UNNECESSARY')]:
            self.actions.update(trigger=trigger,trigger_minutes=None)
            out=self.plan();v=out['verification'];self.assertEqual(out['status'],'BLOCKED');self.assertEqual(out['reason'],reason)
            self.assertEqual(out['writes'],{});self.assertEqual(v['actions']['withheld_paths'],['app.py'])
            self.assertEqual(v['checks']['release']['action'],'RUN');self.assertEqual(v['checks']['release']['execution'],'LOCAL')

    def test_local_first_and_reuse_prevent_ci_replay(self):
        self.remote('release',4,True);self.remote('extra',5)
        self.actions.update(trigger='REQUIRED',trigger_minutes=4,remaining_minutes=9)
        out=self.plan();self.assertEqual(out['reason'],'LOCAL_CHECKS_FIRST')
        self.receipt('local');self.receipt('extra');out=self.plan();v=out['verification']
        self.assertEqual(out['status'],'PLAN_READY');self.assertEqual(v['checks']['release']['execution'],'WAIT_TRIGGER')
        self.assertEqual(v['checks']['extra']['action'],'REUSE');self.assertEqual(v['actions']['planned_minutes'],4)
        self.assertEqual(v['actions']['remaining_after_plan'],5)
        self.receipt('release');self.assertEqual(self.plan()['reason'],'ACTIONS_TRIGGER_UNNECESSARY')

    def test_required_trigger_unknown_or_insufficient_budget(self):
        self.remote('release',4,True);self.receipt('local');self.receipt('extra')
        self.actions.update(trigger='REQUIRED',trigger_minutes=4)
        self.assertEqual(self.plan()['reason'],'ACTIONS_BUDGET_UNKNOWN')
        self.actions['remaining_minutes']=3;self.assertEqual(self.plan()['reason'],'ACTIONS_BUDGET_INSUFFICIENT')
        self.actions['remaining_minutes']=4;self.assertEqual(self.plan()['verification']['actions']['planned_minutes'],4)

    def test_manual_budget_prioritizes_mandatory_and_preserves_blocked(self):
        self.current=dict(repository_id=1,head='2'*40,files=self.review['proposed']);self.actions['effect']=False
        self.receipt('local');self.remote('extra',4);self.remote('release',4);self.actions['remaining_minutes']=4
        v=self.plan()['verification'];self.assertEqual(v['checks']['release']['execution'],'ACTIONS')
        self.assertEqual(v['checks']['extra']['execution'],'BLOCKED');self.assertEqual(v['checks']['extra']['action'],'RUN')
        self.assertEqual(v['actions']['planned_minutes'],4);self.assertEqual(v['pending_checks'],['extra','release'])
        self.actions['remaining_minutes']=None;out=self.plan();self.assertEqual(out['status'],'BLOCKED')
        self.assertEqual(out['verification']['pending_checks'],['extra','release'])

    def test_manual_ci_deferred_while_local_pending(self):
        self.remote('release',1);self.actions['remaining_minutes']=1
        v=self.plan()['verification'];self.assertEqual(v['checks']['release']['execution'],'DEFER_LOCAL')
        self.assertEqual(v['actions']['planned_minutes'],0)

    def test_invalid_observation_effect_and_pin_rejected(self):
        self.actions['effect']=False
        with self.assertRaisesRegex(ValueError,'effect binding'):self.plan()
        self.actions['effect']=True;self.actions['observation_ref']=None
        with self.assertRaisesRegex(ValueError,'observation required'):self.plan()
        self.actions['observation_ref']='fixture:observed';self.actions['remaining_minutes']=True
        with self.assertRaisesRegex(ValueError,'budget or trigger'):self.plan()
        self.actions['remaining_minutes']=None;v=self.envelope();pin=cp.digest(v);v['actions']['remaining_minutes']=9
        with self.assertRaisesRegex(ValueError,'pin mismatch'):cg.optimized_source_plan(self.review,self.current,v['review_pin'],v['current_pin'],v,pin)

    def test_legacy_plan_unchanged_and_no_source_delta_effect_still_checked(self):
        v=self.plan(legacy=True)['verification'];self.assertNotIn('actions',v);self.assertEqual(v['next_action'],'APPLY_REVIEWED_SOURCE')
        self.current=dict(repository_id=1,head='2'*40,files=self.review['proposed']);self.actions.update(trigger='UNKNOWN',trigger_minutes=None)
        out=self.plan();self.assertEqual(out['status'],'BLOCKED');self.assertEqual(out['verification']['actions']['withheld_paths'],[])


if __name__=='__main__':unittest.main()
