"""Focused UPDATE review regressions; no real application shutdown or dispatch."""
import copy
from pathlib import Path
import tempfile
import unittest

from . import checkpoint as cp, command_guard as cg

BASE=['authority','source','host','scope','recovery']
UPDATE={'update_target','update_entrypoint','update_running','update_tray',
        'update_stopped','update_active_job','update_legacy','update_lock_drift',
        'update_build_failure','update_relaunch'}


class UpdateReviewTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name).resolve()
        self.script=self.root/'update.py'
        self.script.write_bytes(b'raise SystemExit(0)\n')
        self.env=cg.actual_environment(self.root)
        self.contract=dict(schema=1,command_id='update',version='1',operation='UPDATE',
            project_id='fixture',source_identity='a'*40,scope_digest='b'*64,
            authority_ref='fixture-owner',entrypoint='update.py',
            inputs={'update.py':cg.file_hash(self.root,'update.py')},runtime='python',
            hosts=[self.env['host']],privilege='NORMAL',parameter_schema=[],
            required_checks=BASE+sorted(UPDATE),regression_refs=['fixture-review'])

    def envelope(self,contract=None,*,prepare=True):
        c=copy.deepcopy(self.contract if contract is None else contract)
        p=cg.prepare(c,[]) if prepare else dict(contract=c,parameters=[])
        pin=cp.digest(p)
        o=dict(review_digest=pin,source_identity=c['source_identity'],
               root_digest=self.env['root_digest'],host=self.env['host'],token=self.env['token'],
               checks={k:'PASS' for k in c['required_checks']},inputs=c['inputs'].copy())
        return dict(prepared=p,review_pin=pin,observation=o,observation_pin=cp.digest(o))

    def binding(self,contract=None):
        c=self.contract if contract is None else contract
        return dict({k:c[k] for k in 'command_id operation project_id source_identity scope_digest authority_ref privilege required_checks parameter_schema'.split()},parameters=[])

    def render(self,v):
        return cg.render(self.root,**v)

    def test_complete_review_not_execution(self):
        self.assertEqual(cg.UPDATE_REVIEW_CHECKS,UPDATE)
        v=self.envelope()
        out=self.render(v)
        self.assertEqual(out['status'],'PASS')
        self.assertIn('not runtime proof',out['reason'])
        if self.env['native_adapter']=='POSIX_PYTHON':
            out=cg.select_command(self.root,[v],self.binding())
            self.assertEqual((out['status'],out['dispatch']),('PASS',False))
        self.assertEqual(cg.reconcile_exit(0),'UNVERIFIED')

    def test_old_and_each_omitted_requirement_refused(self):
        for omitted in [UPDATE]+[{k} for k in sorted(UPDATE)]:
            with self.subTest(omitted=sorted(omitted)):
                c=dict(self.contract,required_checks=BASE+sorted(UPDATE-omitted))
                with self.assertRaisesRegex(ValueError,'update lifecycle review required'):
                    cg.prepare(c,[])
                v=self.envelope(c,prepare=False)
                out=self.render(v)
                self.assertEqual((out['status'],out['reason']),('UNVERIFIED','update lifecycle review required'))
                with self.assertRaisesRegex(ValueError,'update lifecycle review required'):
                    cg.select_command(self.root,[v],self.binding(c))

    def test_regression_references_required(self):
        for refs in ([],[' '],['valid','\t']):
            with self.subTest(refs=refs):
                with self.assertRaisesRegex(ValueError,'update lifecycle review required'):
                    cg.prepare(dict(self.contract,regression_refs=refs),[])

    def test_missing_or_unverified_observations(self):
        for k in sorted(UPDATE):
            for status in (None,'UNVERIFIED','NOT_RUN','BLOCKED','FAIL'):
                with self.subTest(check=k,status=status):
                    v=self.envelope();o=v['observation']
                    if status is None:o['checks'].pop(k)
                    else:o['checks'][k]=status
                    v['observation_pin']=cp.digest(o)
                    out=self.render(v)
                    self.assertEqual(out['status'],'FAIL' if status=='FAIL' else 'UNVERIFIED')
                    self.assertNotIn('entrypoint',out)

    def test_variant_cannot_downgrade_update(self):
        old=dict(self.contract,required_checks=BASE)
        out=cg.select_command(self.root,[self.envelope(old,prepare=False)],self.binding())
        self.assertNotEqual(out['status'],'PASS')
        self.assertFalse(out['dispatch'])
        with self.assertRaisesRegex(ValueError,'variant changes requested operation'):
            cg.select_command(self.root,[self.envelope(dict(self.contract,operation='BUILD'))],self.binding())

    def test_existing_pin_and_input_checks_preserved(self):
        v=self.envelope();o=v['observation'];o['checks']['update_running']='FAIL'
        self.assertEqual(self.render(v)['reason'],'observation pin mismatch')
        v=self.envelope();self.script.write_bytes(b'changed')
        self.assertEqual(self.render(v)['reason'],'input changed')
        self.script.unlink()
        self.assertEqual(self.render(v)['reason'],'required input missing')

    def test_unrelated_operations_compatible(self):
        for op in ('CLONE','BUILD','VERIFY'):
            with self.subTest(operation=op):
                c=dict(self.contract,operation=op,required_checks=BASE,regression_refs=[])
                self.assertEqual(self.render(self.envelope(c))['status'],'PASS')
        for reason in ('update lifecycle review required','update lifecycle evidence missing'):
            self.assertFalse(cg.failure_guidance(reason)['automatic_retry'])


if __name__=='__main__':
    unittest.main()
