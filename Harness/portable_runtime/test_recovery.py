import hashlib
import threading
import unittest
from dataclasses import replace
from unittest.mock import patch

import coordination
from coordination import RecoveryObservation, recover_recorded, run_coordinated
from git_context import ReadBlocked
import test_regression


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.fixture = test_regression.RegressionTests('test_exact_committed_snapshot_and_terminal_receipt')
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.setUp()
        self.plan = self.fixture.plan
        self.journal = self.fixture.journal

    def execute(self, settled=lambda p, r: False):
        return run_coordinated(self.plan, authorize=lambda _: replace(self.fixture.permit, plan=self.plan),
                               git=self.fixture.git, journal=self.journal, settled=settled)

    def observe(self, request):
        return RecoveryObservation(request, 'recovery-grant', True, True)

    def recover(self, observe=None):
        return recover_recorded(self.plan, journal=self.journal, observe=observe or self.observe)

    def test_recovery_preserves_terminal_and_never_replays(self):
        self.assertEqual(self.execute()['coordination'], 'RETAINED')
        terminal = self.journal / 'attempt/terminal.json'
        before = terminal.read_bytes()
        result = self.recover()
        self.assertEqual((result['coordination'], result['original_status'], result['replay']), ('RELEASED', 'PASS', 'NOT_RUN'))
        self.assertEqual(terminal.read_bytes(), before)
        archive = self.journal / ('.released-' + result['claim_id'])
        self.assertIn(hashlib.sha256(before).hexdigest(), (archive / 'recovery.json').read_text())
        self.assertTrue((archive / 'release.json').exists())
        self.assertTrue((self.journal / coordination._CONTROLLER).is_file())
        with self.assertRaisesRegex(ReadBlocked, 'ATTEMPT_EXISTS_RECONCILE'):
            self.execute()

    def test_recovery_of_recorded_not_run_preserves_blocked(self):
        self.plan = replace(self.plan, tests=('test_app.TestApp.test_wrong',))
        self.execute()
        self.assertEqual(self.recover()['original_status'], 'BLOCKED')

    def test_recovery_of_failed_test_preserves_failure(self):
        self.fixture.prepare('self.fail("fixture")')
        self.plan = self.fixture.plan
        self.execute()
        self.assertEqual(self.recover()['original_status'], 'FAIL')

    def test_uncertain_dispatch_never_released(self):
        self.fixture.prepare('os._exit(0)')
        self.plan = self.fixture.plan
        self.execute()
        with self.assertRaisesRegex(ReadBlocked, 'RECOVERY_EVIDENCE_NOT_COMPLETE'):
            self.recover()
        self.assertTrue((self.journal / coordination._ACTIVE).is_dir())

    def test_observation_denial_or_mismatch_retains(self):
        self.execute()
        for change in ({'active': False}, {'settled': False}, {'grant_id': ''}):
            with self.subTest(change=change), self.assertRaisesRegex(ReadBlocked, 'RECOVERY_AUTHORITY_OR_SETTLEMENT_UNVERIFIED'):
                self.recover(lambda r: replace(self.observe(r), **change))
        with self.assertRaisesRegex(ReadBlocked, 'RECOVERY_AUTHORITY_OR_SETTLEMENT_UNVERIFIED'):
            self.recover(lambda r: self.observe(replace(r, host_id='other')))
        self.assertTrue((self.journal / coordination._ACTIVE).is_dir())

    def test_revoked_between_observations_blocks(self):
        self.execute()
        calls = 0
        def observe(request):
            nonlocal calls
            calls += 1
            return replace(self.observe(request), active=calls == 1)
        with self.assertRaisesRegex(ReadBlocked, 'RECOVERY_AUTHORITY_OR_SETTLEMENT_UNVERIFIED'):
            self.recover(observe)
        self.assertTrue((self.journal / coordination._ACTIVE).is_dir())

    def test_revocation_after_receipts_before_archive_retains_claim(self):
        self.execute()
        active = self.journal / coordination._ACTIVE
        def observe(request):
            return replace(self.observe(request), active=not (active / 'release.json').exists())
        with self.assertRaisesRegex(ReadBlocked, 'RECOVERY_AUTHORITY_OR_SETTLEMENT_UNVERIFIED'):
            self.recover(observe)
        self.assertTrue(active.is_dir())
        self.assertTrue((active / 'recovery.json').is_file())
        self.assertEqual(self.recover()['coordination'], 'RELEASED')

    def test_log_change_during_observation_blocks(self):
        self.execute()
        def observe(request):
            (self.journal / 'attempt/regression.log').write_bytes(b'changed')
            return self.observe(request)
        with self.assertRaisesRegex(ReadBlocked, 'RECOVERY_EVIDENCE_CHANGED'):
            self.recover(observe)

    def test_live_controller_blocks_recovery(self):
        def settle(p, r):
            with self.assertRaisesRegex(ReadBlocked, 'ACTIVE_CLAIM_RECONCILE'):
                self.recover()
            return True
        self.assertEqual(self.execute(settle)['coordination'], 'RELEASED')

    def test_two_recovery_controllers_cannot_overlap(self):
        self.execute()
        entered, finish = threading.Event(), threading.Event()
        results = []
        def observe(request):
            entered.set()
            return replace(self.observe(request), settled=finish.wait(15))
        def first():
            try:
                results.append(self.recover(observe))
            except BaseException as exc:
                results.append(exc)
        thread = threading.Thread(target=first)
        thread.start()
        try:
            self.assertTrue(entered.wait(15))
            with self.assertRaisesRegex(ReadBlocked, 'ACTIVE_CLAIM_RECONCILE'):
                self.recover()
        finally:
            finish.set()
            thread.join(20)
        self.assertFalse(thread.is_alive())
        self.assertEqual(results[0]['coordination'], 'RELEASED')

    def test_crash_before_archive_can_recover_exact_release(self):
        with patch('pathlib.Path.rename', side_effect=OSError('fixture')), self.assertRaises(OSError):
            self.execute(lambda p, r: True)
        active = self.journal / coordination._ACTIVE
        self.assertTrue((active / 'release.json').is_file())
        result = self.recover()
        self.assertEqual(result['coordination'], 'RELEASED')

    def test_tampered_release_blocks(self):
        self.execute()
        (self.journal / coordination._ACTIVE / 'release.json').write_text('{}')
        with self.assertRaisesRegex(ReadBlocked, 'RECOVERY_RELEASE_MISMATCH'):
            self.recover()

    def test_lock_hardlink_blocks(self):
        import os
        lock = self.journal / coordination._CONTROLLER
        lock.write_bytes(b'')
        os.link(lock, self.journal / 'other-link')
        with self.assertRaisesRegex(ReadBlocked, 'CONTROLLER_LOCK_UNAVAILABLE'):
            self.execute()

    def test_recovery_interruption_after_receipt_resumes_without_replay(self):
        self.execute()
        active = self.journal / coordination._ACTIVE
        terminal = self.journal / 'attempt/terminal.json'
        original = terminal.read_bytes()
        with patch('pathlib.Path.rename', side_effect=OSError('fixture')), self.assertRaises(OSError):
            self.recover()
        receipt = (active / 'recovery.json').read_bytes()
        result = self.recover()
        self.assertEqual(result['replay'], 'NOT_RUN')
        archive = self.journal / ('.released-' + result['claim_id'])
        self.assertEqual((archive / 'recovery.json').read_bytes(), receipt)
        self.assertEqual(terminal.read_bytes(), original)

    def test_recovery_resume_rechecks_grant_identity(self):
        self.execute()
        with patch('pathlib.Path.rename', side_effect=OSError('fixture')), self.assertRaises(OSError):
            self.recover()
        active = self.journal / coordination._ACTIVE
        old = (active / 'recovery.json').read_bytes()
        with self.assertRaisesRegex(ReadBlocked, 'RECOVERY_RECEIPT_MISMATCH'):
            self.recover(lambda r: replace(self.observe(r), grant_id='another-grant'))
        self.assertEqual((active / 'recovery.json').read_bytes(), old)
        self.assertTrue(active.is_dir())

    def test_recovery_partial_receipt_does_not_overwrite(self):
        self.execute()
        active = self.journal / coordination._ACTIVE
        receipt = active / 'recovery.json'
        receipt.write_bytes(b'{')
        with self.assertRaises(ReadBlocked):
            self.recover()
        self.assertEqual(receipt.read_bytes(), b'{')
        self.assertTrue(active.is_dir())
