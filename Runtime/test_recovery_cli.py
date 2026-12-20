"""Only the changed recovery/VERIFY delivery route; no native Windows dispatch."""
import base64
import unittest

from . import checkpoint as cp
from . import test_delivery_cli as fixtures


class RecoveryTests(unittest.TestCase):
    # Reuse the existing fixture setup and CLI driver, not its test methods.
    setUp=fixtures.DeliveryTests.setUp
    envelope=fixtures.DeliveryTests.envelope
    cli=fixtures.DeliveryTests.cli
    def test_read_only_verification_artifact_separate_from_update(self):
        c=dict(self.contract,operation='VERIFY',required_checks=['authority','source','host','scope','recovery'])
        body,pin,obs_pin=self.envelope(c)
        code,out=self.cli(body,pin,obs_pin)
        self.assertEqual((code,out['status'],out['operation'],out['dispatch'],out['native_acceptance']),
                         (0,'ARTIFACT_READY','VERIFY',False,'UNVERIFIED'))
        self.assertEqual(base64.b64decode(out['content_base64'],validate=True),self.data)
        # Changing the operation in the reviewed contract is not an escape route.
        body['prepared']['contract']['operation']='UPDATE'
        code,out=self.cli(body,pin,obs_pin)
        self.assertNotEqual(code,0);self.assertNotIn('content_base64',out)

    def test_failed_update_reports_only_actual_missing_checks(self):
        body,pin,_=self.envelope()
        o=body['observation'];o['checks']['update_legacy']='UNVERIFIED';o['checks']['update_entrypoint']='FAIL'
        o['checks'].pop('update_tray')
        code,out=self.cli(body,pin,cp.digest(o))
        self.assertEqual((code,out['status'],out['dispatch']),(1,'FAIL',False))
        self.assertEqual(out['unresolved_checks'],{'update_entrypoint':'FAIL','update_legacy':'UNVERIFIED','update_tray':'UNVERIFIED'})
        self.assertEqual(out['next_action'],'VERIFY_OR_REPAIR_UNRESOLVED_CHECKS')
        self.assertNotIn('content_base64',out)

    def test_unverified_update_can_continue_with_separate_verified_diagnostic(self):
        body,pin,_=self.envelope();o=body['observation'];o['checks']['update_legacy']='NOT_RUN'
        code,out=self.cli(body,pin,cp.digest(o))
        self.assertEqual((code,out['status'],out['unresolved_checks']),(2,'UNVERIFIED',{'update_legacy':'NOT_RUN'}))
        self.assertNotIn('content_base64',out)
        c=dict(self.contract,operation='VERIFY',required_checks=['authority','source','host','scope','recovery'])
        v,vpin,opin=self.envelope(c);code,out=self.cli(v,vpin,opin)
        self.assertEqual((code,out['operation'],out['dispatch']),(0,'VERIFY',False))
        # The original UPDATE still fails with its original independent pins.
        code,out=self.cli(body,pin,cp.digest(o));self.assertEqual(code,2)

    def test_untrusted_observation_does_not_generate_diagnostics(self):
        body,pin,obs_pin=self.envelope();body['observation']['checks']['update_legacy']='FAIL'
        code,out=self.cli(body,pin,obs_pin)
        self.assertEqual((code,out['reason']),(2,'observation pin mismatch'))
        self.assertNotIn('unresolved_checks',out);self.assertNotIn('content_base64',out)

    def test_verify_still_requires_original_checks(self):
        c=dict(self.contract,operation='VERIFY',required_checks=['authority','source','host','scope','recovery'])
        body,pin,_=self.envelope(c);body['observation']['checks']['authority']='UNVERIFIED'
        code,out=self.cli(body,pin,cp.digest(body['observation']))
        self.assertEqual((code,out['status'],out['unresolved_checks']),(2,'UNVERIFIED',{'authority':'UNVERIFIED'}))
        self.assertNotIn('content_base64',out)
