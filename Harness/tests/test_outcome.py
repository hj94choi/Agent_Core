import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest

from harness.outcome import PROFILES, assess_outcome, outcome_requirements, plan_evidence_disposition
from harness.policy import Request


class OutcomeTests(unittest.TestCase):
    def fixture(self, claim='self_update'):
        plan = dict(claim=claim, repository='Example', candidate_sha='a'*40,
                    baseline_sha='b'*40, host_id='host-1', attempt_id='attempt-1',
                    standards={'AOS': 'c'*40})
        if claim == 'official_publication':
            plan['contract_sha'] = 'd'*40
        if claim == 'branch_finalization':
            plan.update(branch='feature/example', branch_tip_sha='e'*40)
        identity = {k: v for k, v in plan.items() if k != 'standards'}
        plan['evidence_refs'] = {name: 'observed:'+name for name, _ in PROFILES[claim]}
        report = dict(identity=identity, standards=plan['standards'], dirty=False,
                      stages=[dict(stage=name, kind=kind, identity=identity.copy(),
                                   status='PASS', evidence_ref='observed:'+name)
                              for name, kind in PROFILES[claim]])
        return plan, report

    def test_full_update_supplied_evidence_only(self):
        plan, report = self.fixture()
        gate = assess_outcome(plan, report)
        self.assertEqual(gate.status, 'PASS')
        self.assertEqual(len(gate.evidence), 10)

    def test_dependency_review_does_not_establish_update(self):
        plan, report = self.fixture()
        report['stages'] = [r for r in report['stages'] if r['stage'] == 'dependency_prepare']
        report['stages'][0]['kind'] = 'SOURCE_INSPECTION'
        self.assertEqual(assess_outcome(plan, report).status, 'BLOCKED')

    def test_fetch_failure_precedes_missing_later_stages(self):
        plan, report = self.fixture()
        report['stages'] = [r for r in report['stages'] if r['stage'] == 'remote_fetch']
        report['stages'][0]['status'] = 'FAIL'
        self.assertEqual(assess_outcome(plan, report).reason, 'OUTCOME_STAGE_FAILED')

    def test_any_required_stage_missing_or_unverified(self):
        plan, report = self.fixture()
        for i in range(len(report['stages'])):
            with self.subTest(stage=i):
                missing = copy.deepcopy(report)
                missing['stages'].pop(i)
                self.assertEqual(assess_outcome(plan, missing).status, 'BLOCKED')
                for status in ('UNVERIFIED', 'NOT_RUN', 'INFRA_ERROR', 'CONFIG_ERROR'):
                    invalid = copy.deepcopy(report)
                    invalid['stages'][i]['status'] = status
                    self.assertEqual(assess_outcome(plan, invalid).status, 'BLOCKED')

    def test_no_source_or_fixture_substitution(self):
        plan, report = self.fixture()
        for kind in ('SOURCE_INSPECTION', 'BUILD_EXECUTION', 'SYNTHETIC'):
            altered = copy.deepcopy(report)
            altered['stages'][1]['kind'] = kind
            self.assertEqual(assess_outcome(plan, altered).reason, 'STAGE_EVIDENCE_MISMATCH')

    def test_other_host_attempt_or_revision_not_reusable(self):
        plan, report = self.fixture()
        for key, value in (('host_id', 'other'), ('attempt_id', 'other'),
                           ('baseline_sha', 'd'*40), ('candidate_sha', 'e'*40)):
            altered = copy.deepcopy(report)
            altered['stages'][1]['identity'][key] = value
            self.assertEqual(assess_outcome(plan, altered).status, 'BLOCKED')
        self.assertEqual(assess_outcome(dict(plan, host_id='other'), report).status, 'BLOCKED')

    def test_approval_cannot_override_and_duplicate_blocks(self):
        plan, report = self.fixture()
        report['owner_approved'] = True
        report['stages'][0]['status'] = 'UNVERIFIED'
        self.assertEqual(assess_outcome(plan, report).status, 'BLOCKED')
        report['stages'].append(report['stages'][0])
        self.assertEqual(assess_outcome(plan, report).reason, 'INVALID_OR_DUPLICATE_STAGE')

    def test_other_claims_are_separate(self):
        for claim in ('source_review', 'build', 'runtime', 'unit_regression'):
            plan, report = self.fixture(claim)
            self.assertEqual(assess_outcome(plan, report).status, 'PASS')
            self.assertEqual(assess_outcome(dict(plan, claim='self_update'), report).status, 'BLOCKED')

    def test_dirty_missing_ref_or_same_revision_block(self):
        plan, report = self.fixture()
        self.assertEqual(assess_outcome(plan, dict(report, dirty=True)).status, 'BLOCKED')
        self.assertEqual(assess_outcome(dict(plan, baseline_sha=plan['candidate_sha']), report).status, 'BLOCKED')
        report['stages'][0]['evidence_ref'] = ' '
        self.assertEqual(assess_outcome(plan, report).status, 'BLOCKED')

    def test_required_refs_bound_before_execution(self):
        from harness.validation import verification_identity
        plan, report = self.fixture()
        gate = assess_outcome(plan, report)
        self.assertEqual((gate.evidence, gate.standards),
                         verification_identity(plan['standards'], outcome_requirements(plan)))
        report['stages'][0]['evidence_ref'] = 'unplanned:ref'
        self.assertEqual(assess_outcome(plan, report).reason, 'STAGE_EVIDENCE_MISMATCH')
        del plan['evidence_refs']['remote_fetch']
        self.assertEqual(assess_outcome(plan, report).reason, 'INVALID_OUTCOME_REQUIREMENTS')

    def test_official_publication_requires_project_regression_and_contract(self):
        plan, report = self.fixture('official_publication')
        self.assertEqual(assess_outcome(plan, report).status, 'PASS')
        failure = copy.deepcopy(report)
        failure['stages'][0]['status'] = 'FAIL'
        self.assertEqual(assess_outcome(plan, failure).reason, 'OUTCOME_STAGE_FAILED')
        failure['stages'].pop(0)
        self.assertEqual(assess_outcome(plan, failure).status, 'BLOCKED')
        generic = copy.deepcopy(report)
        generic['stages'][1]['kind'] = 'BUILD_EXECUTION'
        self.assertEqual(assess_outcome(plan, generic).reason, 'STAGE_EVIDENCE_MISMATCH')
        self.assertEqual(assess_outcome(dict(plan, contract_sha='e'*40), report).status, 'BLOCKED')
        self.assertEqual(assess_outcome(dict(plan, contract_sha=None), report).reason, 'INVALID_BUILD_CONTRACT')

    def test_one_evidence_reference_cannot_satisfy_different_stages(self):
        plan, report = self.fixture('official_publication')
        plan['evidence_refs']['contract_build'] = plan['evidence_refs']['contract_regression']
        report['stages'][1]['evidence_ref'] = report['stages'][0]['evidence_ref']
        self.assertEqual(assess_outcome(plan, report).reason, 'INVALID_OUTCOME_REQUIREMENTS')

    def test_existing_validation_request_binding(self):
        plan, report = self.fixture()
        req = Request('task', 'Example', plan['candidate_sha'], 'inspect_metadata', ('README.md',))
        gate = assess_outcome(plan, report, request=req)
        self.assertEqual(gate.request, req)
        wrong = Request('task', 'Other', plan['candidate_sha'], 'inspect_metadata', ('README.md',))
        self.assertEqual(assess_outcome(plan, report, request=wrong).status, 'BLOCKED')

    def branch_fixture(self):
        plan, report = self.fixture('branch_finalization')
        report['stages'][0]['classification'] = 'MERGED'
        report['stages'][1].update(
            disposition='DELETED_VERIFIED', authorized=True, required_checks_pass=True,
            temporary=True, integration_verified=True, recovery_verified=True,
            unprotected_verified=True, no_open_pr_verified=True, lease_verified=True,
            remote_absent=True, checked_tip_sha=plan['branch_tip_sha'],
            authorization_ref='owner:scope', recovery_ref='git:recoverable-tip')
        return plan, report

    def test_branch_finalization_verified_disposition(self):
        plan, report = self.branch_fixture()
        self.assertEqual(assess_outcome(plan, report).status, 'PASS')
        report['stages'].pop()
        self.assertEqual(assess_outcome(plan, report).status, 'BLOCKED')

    def test_branch_finalization_rejects_unsafe_deletion(self):
        plan, report = self.branch_fixture()
        for field in ('authorized', 'required_checks_pass', 'temporary', 'integration_verified',
                      'recovery_verified', 'unprotected_verified', 'no_open_pr_verified',
                      'lease_verified', 'remote_absent'):
            altered = copy.deepcopy(report)
            altered['stages'][1][field] = False
            self.assertEqual(assess_outcome(plan, altered).status, 'BLOCKED', field)
        for state in ('ACTIVE', 'RETAINED', 'ABANDONED_CANDIDATE', 'UNKNOWN'):
            altered = copy.deepcopy(report)
            altered['stages'][0]['classification'] = state
            self.assertEqual(assess_outcome(plan, altered).status, 'BLOCKED', state)
        report['stages'][1]['checked_tip_sha'] = 'f'*40
        self.assertEqual(assess_outcome(plan, report).status, 'BLOCKED')

    def test_branch_finalization_retention_requires_observed_ref_and_reason(self):
        plan, report = self.branch_fixture()
        row = report['stages'][1]
        row.update(disposition='RETAINED', remote_absent=False,
                   observed_tip_sha=plan['branch_tip_sha'],
                   retention_reason='safe deletion unavailable', next_action='owner review')
        self.assertEqual(assess_outcome(plan, report).status, 'PASS')
        for field in ('retention_reason', 'next_action', 'observed_tip_sha'):
            altered = copy.deepcopy(report)
            del altered['stages'][1][field]
            self.assertEqual(assess_outcome(plan, altered).status, 'BLOCKED')
        row['disposition'] = 'UNVERIFIED'
        self.assertEqual(assess_outcome(plan, report).status, 'BLOCKED')

    def test_branch_finalization_cli_rejects_retention_for_different_tip(self):
        plan, report = self.branch_fixture()
        source = Path(__file__).resolve().parents[1]
        env = dict(os.environ, PYTHONPATH=str(source))
        for tip, expected_exit, expected_reason in (
                (plan['branch_tip_sha'], 0, 'SUPPLIED_REQUIRED_EVIDENCE_MATCHES'),
                ('f'*40, 1, 'UNVERIFIED_BRANCH_RETENTION')):
            with self.subTest(tip=tip):
                report['stages'][1].update(disposition='RETAINED', remote_absent=False,
                                           observed_tip_sha=tip, retention_reason='observed retained',
                                           next_action='reconcile')
                result = subprocess.run(
                    [sys.executable, '-B', '-m', 'harness.outcome'],
                    input=json.dumps(dict(plan=plan, report=report)), text=True,
                    capture_output=True, env=env, timeout=10, check=False)
                self.assertEqual(result.returncode, expected_exit, result.stderr or result.stdout)
                evidence = json.loads(result.stdout)
                self.assertEqual(evidence['reason'], expected_reason)
                self.assertEqual(evidence['scope'], 'SUPPLIED_OUTCOME_EVIDENCE_ONLY')

    def test_branch_finalization_binds_branch_and_tip(self):
        plan, report = self.branch_fixture()
        for branch in ('main', 'release/v1.0.0', 'feature/../x', 'fix/other'):
            self.assertEqual(assess_outcome(dict(plan, branch=branch), report).status, 'BLOCKED')
        self.assertEqual(assess_outcome(dict(plan, branch_tip_sha='f'*40), report).status, 'BLOCKED')


class EvidenceDispositionTests(unittest.TestCase):
    def fixture(self):
        identity = dict(evidence_ref='receipt-1', storage_ref='local:object-1', sha256='a'*64,
                        source_sha='b'*40, attempt_id='attempt-1', host_id='host-1')
        plan = dict(identity=identity)
        observation = dict(identity=identity.copy(), identity_current=True, scope_allowed=True,
                           owned=True, references_checked=True, retention_reviewed=True,
                           review_ref='review-1', cleanup_reason='temporary', recovery_required=False,
                           active_claim=False, legal_or_security_hold=False, required_for_acceptance=False,
                           required_for_recovery=False, live_reference=False, unique_required_content=False)
        return plan, observation

    def test_local_only_candidate_without_external_storage(self):
        plan, observed = self.fixture()
        self.assertEqual(plan_evidence_disposition(plan, observed)['disposition'], 'CLEANUP_CANDIDATE')

    def test_active_reference_hold_and_required_evidence_keep(self):
        plan, observed = self.fixture()
        for key in ('active_claim', 'legal_or_security_hold', 'required_for_acceptance',
                    'required_for_recovery', 'live_reference', 'unique_required_content'):
            with self.subTest(key=key):
                self.assertEqual(plan_evidence_disposition(plan, dict(observed, **{key: True}))['disposition'], 'KEEP')

    def test_unknown_observations_retain(self):
        plan, observed = self.fixture()
        for key in ('owned', 'references_checked', 'retention_reviewed', 'review_ref', 'active_claim',
                    'legal_or_security_hold', 'required_for_acceptance', 'required_for_recovery',
                    'live_reference', 'unique_required_content', 'scope_allowed', 'identity_current'):
            missing = dict(observed)
            del missing[key]
            self.assertEqual(plan_evidence_disposition(plan, missing)['disposition'], 'RETAIN', key)

    def test_denied_scope_blocks(self):
        plan, observed = self.fixture()
        self.assertEqual(plan_evidence_disposition(plan, dict(observed, scope_allowed=False))['disposition'], 'BLOCKED')

    def test_changed_identity_and_other_attempt_retain(self):
        plan, observed = self.fixture()
        for key, value in (('storage_ref', 'other'), ('sha256', 'b'*64), ('source_sha', 'c'*40),
                           ('attempt_id', 'other'), ('host_id', 'other'), ('evidence_ref', 'other')):
            changed = dict(observed, identity=dict(observed['identity'], **{key: value}))
            self.assertEqual(plan_evidence_disposition(plan, changed)['disposition'], 'RETAIN', key)
        self.assertEqual(plan_evidence_disposition(plan, dict(observed, identity_current=False))['disposition'], 'RETAIN')

    def test_duplicate_requires_distinct_accessible_verified_original(self):
        plan, observed = self.fixture()
        observed['cleanup_reason'] = 'redundant'
        self.assertEqual(plan_evidence_disposition(plan, observed)['disposition'], 'RETAIN')
        other = dict(observed['identity'], storage_ref='other:object-2')
        replacement = dict(identity=other, readback_verified=True, retained=True, accessible=True, readback_ref='readback-1')
        observed['replacement'] = replacement
        self.assertEqual(plan_evidence_disposition(plan, observed)['disposition'], 'CLEANUP_CANDIDATE')
        for key in ('readback_verified', 'retained', 'accessible', 'readback_ref'):
            altered = dict(observed, replacement=dict(replacement, **{key: None}))
            self.assertEqual(plan_evidence_disposition(plan, altered)['disposition'], 'RETAIN', key)
        for key, value in (('storage_ref', observed['identity']['storage_ref']), ('sha256', 'c'*64), ('attempt_id', 'other')):
            altered = dict(observed, replacement=dict(replacement, identity=dict(other, **{key: value})))
            self.assertEqual(plan_evidence_disposition(plan, altered)['disposition'], 'RETAIN', key)

    def test_recovery_policy_and_purpose_required(self):
        plan, observed = self.fixture()
        for reason in ('old', None, 'complete'):
            self.assertEqual(plan_evidence_disposition(plan, dict(observed, cleanup_reason=reason))['disposition'], 'RETAIN')
        self.assertEqual(plan_evidence_disposition(plan, dict(observed, recovery_required=None))['disposition'], 'RETAIN')
        observed['recovery_required'] = True
        self.assertEqual(plan_evidence_disposition(plan, observed)['disposition'], 'RETAIN')
        observed.update(recovery_verified=True, recovery_ref='restore-1')
        self.assertEqual(plan_evidence_disposition(plan, observed)['disposition'], 'CLEANUP_CANDIDATE')

    def test_candidate_is_not_removal_or_authority(self):
        plan, observed = self.fixture()
        result = plan_evidence_disposition(plan, dict(observed, authorized=True, deleted=True))
        self.assertEqual(result, dict(disposition='CLEANUP_CANDIDATE', reason='RETENTION_REVIEW_MATCHES',
                                      scope='SUPPLIED_RETENTION_METADATA_ONLY'))


if __name__ == '__main__':
    unittest.main()
