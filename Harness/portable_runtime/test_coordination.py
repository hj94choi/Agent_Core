import json
import subprocess
import sys
from dataclasses import asdict, replace
import threading
import unittest
from unittest.mock import patch

import coordination
from coordination import inspect, run_coordinated
from git_context import ReadBlocked
import test_regression


class CoordinationTests(unittest.TestCase):
    def setUp(self):
        self.fixture = test_regression.RegressionTests('test_exact_committed_snapshot_and_terminal_receipt')
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.setUp()
        self.plan = self.fixture.plan
        self.journal = self.fixture.journal
        self.git = self.fixture.git

    def execute(self, plan=None, **overrides):
        plan = self.plan if plan is None else plan
        args = dict(authorize=lambda _: replace(self.fixture.permit, plan=plan),
                    git=self.git, journal=self.journal, settled=lambda p, r: True)
        args.update(overrides)
        return run_coordinated(plan, **args)

    def test_pass_archives_claim_and_next_attempt_can_run(self):
        result = self.execute()
        self.assertEqual((result['status'], result['coordination']), ('PASS', 'RELEASED'))
        self.assertEqual(inspect(self.plan, journal=self.journal), 'NO_ACTIVE_CLAIM')
        self.assertEqual(len(list(self.journal.glob('.released-*'))), 1)
        self.assertEqual(self.execute(replace(self.plan, attempt_id='next'))['status'], 'PASS')

    def test_same_attempt_cannot_replay_after_release(self):
        self.execute()
        with self.assertRaisesRegex(ReadBlocked, 'ATTEMPT_EXISTS_RECONCILE'):
            self.execute()
        self.assertFalse((self.journal / coordination._ACTIVE).exists())

    def test_distinct_attempts_cannot_overlap(self):
        entered, finish = threading.Event(), threading.Event()
        results = []
        def settle(p, r):
            entered.set()
            return finish.wait(15)
        def first():
            try:
                results.append(self.execute(settled=settle))
            except BaseException as exc:
                results.append(exc)
        thread = threading.Thread(target=first)
        thread.start()
        try:
            self.assertTrue(entered.wait(15))
            with self.assertRaisesRegex(ReadBlocked, 'ACTIVE_CLAIM_RECONCILE'):
                self.execute(replace(self.plan, attempt_id='next'))
            self.assertFalse((self.journal / 'next').exists())
        finally:
            finish.set()
            thread.join(20)
        self.assertFalse(thread.is_alive())
        self.assertEqual(results[0]['coordination'], 'RELEASED')

    def test_separate_process_observes_active_claim(self):
        child = """import json, sys
from coordination import run_coordinated
from git_context import Binding, ReadBlocked
from regression import File, Plan, Permit
raw = json.loads(sys.argv[1])
raw['source'] = Binding(**raw['source'])
raw['files'] = tuple(File(**f) for f in raw['files'])
raw['tests'] = tuple(raw['tests'])
plan = Plan(**raw)
try:
    run_coordinated(plan, authorize=lambda p: Permit(plan, 'grant', True),
                    git=sys.argv[2], journal=sys.argv[3], settled=lambda p,r: True)
except ReadBlocked as exc:
    print(str(exc))
    sys.exit(0 if str(exc) == 'ACTIVE_CLAIM_RECONCILE' else 2)
sys.exit(3)
"""
        def settle(p, r):
            other = replace(self.plan, attempt_id='other-process')
            result = subprocess.run([sys.executable, '-B', '-c', child, json.dumps(asdict(other)),
                                     self.git, str(self.journal)], capture_output=True, text=True, timeout=20)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.strip(), 'ACTIVE_CLAIM_RECONCILE')
            self.assertFalse((self.journal / other.attempt_id).exists())
            return True
        self.assertEqual(self.execute(settled=settle)['coordination'], 'RELEASED')

    def test_authority_denial_does_not_create_claim(self):
        with self.assertRaisesRegex(ReadBlocked, 'AUTHORITY_CHANGED_OR_DENIED'):
            self.execute(authorize=lambda _: replace(self.fixture.permit, active=False))
        self.assertEqual(list(self.journal.iterdir()), [])

    def test_interruption_retains_claim(self):
        with patch('regression.run_suite', side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.execute()
        self.assertEqual(inspect(self.plan, journal=self.journal), 'DISPATCH_UNCERTAIN')
        with self.assertRaisesRegex(ReadBlocked, 'ACTIVE_CLAIM_RECONCILE'):
            self.execute(replace(self.plan, attempt_id='next'))

    def test_early_exit_retains_claim(self):
        self.fixture.prepare('os._exit(0)')
        self.plan = self.fixture.plan
        result = self.execute()
        self.assertEqual((result['status'], result['coordination']), ('UNVERIFIED', 'RETAINED'))
        self.assertEqual(inspect(self.plan, journal=self.journal), 'DISPATCH_UNCERTAIN')

    def test_completed_evidence_does_not_prove_settlement(self):
        result = self.execute(settled=lambda p, r: False)
        self.assertEqual((result['status'], result['coordination']), ('UNVERIFIED', 'RETAINED'))
        self.assertEqual(inspect(self.plan, journal=self.journal), 'COMPLETED_EVIDENCE_MATCHES')
        self.assertEqual(inspect(replace(self.plan, attempt_id='other'), journal=self.journal), 'CLAIM_MISMATCH')

    def test_mutated_log_blocks_release(self):
        def settle(p, r):
            (self.journal / 'attempt/regression.log').write_bytes(b'changed')
            return True
        result = self.execute(settled=settle)
        self.assertEqual((result['status'], result['coordination']), ('UNVERIFIED', 'RETAINED'))
        self.assertEqual(inspect(self.plan, journal=self.journal), 'EVIDENCE_MISMATCH')

    def test_tampered_snapshot_blocks_release(self):
        def settle(p, r):
            (self.journal / 'attempt/snapshot/app.py').write_bytes(b'changed')
            return True
        self.assertEqual(self.execute(settled=settle)['coordination'], 'RETAINED')
        self.assertEqual(inspect(self.plan, journal=self.journal), 'EVIDENCE_UNAVAILABLE')

    def test_denied_settlement_authority_retains(self):
        revoked = False
        def authorize(_):
            return replace(self.fixture.permit, active=not revoked)
        def settle(p, r):
            nonlocal revoked
            revoked = True
            return True
        result = self.execute(authorize=authorize, settled=settle)
        self.assertEqual((result['status'], result['coordination']), ('UNVERIFIED', 'RETAINED'))

    def test_preparation_block_can_archive_without_dispatch(self):
        self.plan = replace(self.plan, tests=('test_app.TestApp.test_wrong',))
        result = self.execute()
        self.assertEqual((result['status'], result['execution'], result['coordination']), ('BLOCKED', 'NOT_RUN', 'RELEASED'))

    def test_failure_with_complete_evidence_can_archive(self):
        self.fixture.prepare('self.fail("fixture")')
        self.plan = self.fixture.plan
        result = self.execute()
        self.assertEqual((result['status'], result['coordination']), ('FAIL', 'RELEASED'))

    def test_empty_claim_never_guesses_owner(self):
        (self.journal / coordination._ACTIVE).mkdir()
        self.assertEqual(inspect(self.plan, journal=self.journal), 'EVIDENCE_UNAVAILABLE')
        with self.assertRaisesRegex(ReadBlocked, 'ACTIVE_CLAIM_RECONCILE'):
            self.execute()

