"""Filesystem checkpoint tests using isolated, synthetic read-only tasks."""
import hashlib
import json
from dataclasses import replace
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from harness import workflow
from harness.policy import Decision, Request
from harness.validation import verification_identity


class CheckpointRecoveryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.sha = 'a'*40
        self.standards = {'AOS': 'b'*40, 'Engineering_Standards': 'c'*40}
        req = Request('task', 'Example', self.sha, 'inspect_metadata', ('README.md',))
        identity = verification_identity(self.standards, {('EVIDENCE_IDENTITY', 'tests'): ('fixture:private-ref',)})
        self.plan = workflow.Task('task', self.sha, request=req, verification=identity)
        self.preflight = workflow.advance(workflow.advance(self.plan, 'plan', source_sha=self.sha),
                                          'preflight', source_sha=self.sha)
        self.host = 'fixture-host'
        self.attempt = 'attempt-1'

    def save(self, task=None, **changes):
        args = dict(directory=self.root, task=self.preflight if task is None else task,
                    host_id=self.host, attempt_id=self.attempt)
        args.update(changes)
        return workflow.save_checkpoint(**args)

    def resume(self, digest, **changes):
        args = dict(directory=self.root, digest=digest, current=self.plan, host_id=self.host,
                    attempt_id=self.attempt, snapshot=(self.sha, False), standards=self.standards)
        args.update(changes)
        return workflow.resume_checkpoint(**args)

    def path(self, digest):
        return self.root / ('checkpoint-' + digest + '.json')

    def test_roundtrip_is_immutable_and_redacted(self):
        digest = self.save()
        path = self.path(digest)
        raw = path.read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), digest)
        self.assertLess(len(raw), 4096)
        for forbidden in (b'README.md', b'fixture:private-ref', b'Example', self.sha.encode(), self.host.encode()):
            self.assertNotIn(forbidden, raw)
        mtime = path.stat().st_mtime_ns
        self.assertEqual(self.save(), digest)
        self.assertEqual(path.stat().st_mtime_ns, mtime)
        self.assertEqual(len(list(self.root.iterdir())), 1)
        result = self.resume(digest)
        self.assertEqual((result.status, result.reason, result.task),
                         ('PREFLIGHT_REQUIRED', 'RECHECK_REQUIRED', self.preflight))

    def test_current_plan_authority_source_and_host_must_match(self):
        digest = self.save()
        other_req = replace(self.plan.request, paths=('other.py',))
        other_identity = verification_identity({'AOS': 'd'*40, 'Engineering_Standards': 'c'*40},
                                               {('EVIDENCE_IDENTITY', 'tests'): ('fixture:private-ref',)})
        for changes in (dict(host_id='other-host'), dict(attempt_id='other-attempt'),
                        dict(current=replace(self.plan, request=other_req)), dict(current=replace(self.plan, max_attempts=3)),
                        dict(current=replace(self.plan, verification=other_identity), standards=dict(other_identity[1])),
                        dict(snapshot=('f'*40, False)), dict(snapshot=(self.sha, True)),
                        dict(snapshot=(self.sha, 0)), dict(standards={'AOS': 'f'*40}),
                        dict(current=self.preflight)):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.resume(digest, **changes)

    def test_interrupted_or_terminal_execution_cannot_replay(self):
        started = workflow.advance(self.preflight, 'metadata_decision', source_sha=self.sha,
                                   decision=Decision(True, 'METADATA_ONLY', self.plan.request))
        for state in ('VERIFY', 'REVIEW', 'FINALIZE', 'BLOCKED', 'CANCELLED'):
            task = replace(started, state=state)
            result = self.resume(self.save(task))
            self.assertEqual(result.status, 'BLOCKED')
            self.assertEqual(result.attempts, 1)
            self.assertIsNone(result.task)
            self.assertEqual(result.reason, 'RECONCILIATION_REQUIRED' if state in ('VERIFY','REVIEW') else 'TERMINAL_CHECKPOINT_REVIEW_REQUIRED')
        exhausted = replace(started, attempts=started.max_attempts)
        result = self.resume(self.save(exhausted))
        self.assertEqual((result.status, result.reason, result.attempts, result.task),
                         ('BLOCKED', 'RETRY_BUDGET_EXHAUSTED', 2, None))

    def test_corrupt_or_partial_record_is_not_replaced(self):
        digest = self.save()
        path = self.path(digest)
        path.write_bytes(b'{partial')
        with self.assertRaises(ValueError):
            self.resume(digest)
        with self.assertRaises(ValueError):
            self.save()
        self.assertEqual(path.read_bytes(), b'{partial')
        with self.assertRaises(FileNotFoundError):
            self.resume('f'*64)

    def test_invalid_identity_and_directory_block_before_write(self):
        for changes in (dict(host_id='../bad'), dict(attempt_id=''), dict(task=workflow.Task('task', self.sha)),
                        dict(directory=self.root/'missing')):
            with self.subTest(changes=changes), self.assertRaises((ValueError, FileNotFoundError)):
                self.save(**changes)
        self.assertFalse(list(self.root.iterdir()))
        for digest in ('../bad', 'a'*63, 'A'*64, None):
            with self.subTest(digest=digest), self.assertRaises(ValueError):
                self.resume(digest)

    def test_nonregular_entry_and_oversized_data_are_rejected(self):
        digest = self.save()
        path = self.path(digest)
        path.unlink()
        path.mkdir()
        with self.assertRaises(ValueError):
            self.resume(digest)
        with self.assertRaises(ValueError):
            self.save()
        path.rmdir()
        path.write_bytes(b'x'*4097)
        with self.assertRaises(ValueError):
            self.resume(digest)

    def test_windows_permission_error_for_nonregular_entry_preserves_conflict(self):
        digest = self.save()
        path = self.path(digest)
        path.unlink()
        path.mkdir()
        with patch.object(workflow.os, 'open', side_effect=PermissionError('fixture')) as opened:
            with self.assertRaises(ValueError):
                self.save()
            opened.assert_called_once()
        self.assertTrue(path.is_dir())
        path.rmdir()
        with patch.object(workflow.os, 'open', side_effect=PermissionError('fixture')):
            with self.assertRaises(PermissionError):
                self.save()
        self.assertFalse(path.exists())
        self.save()
        raw = path.read_bytes()
        with patch.object(workflow.os, 'open', side_effect=PermissionError('fixture')):
            with self.assertRaises(PermissionError):
                self.save()
        self.assertEqual(path.read_bytes(), raw)

    def test_untrusted_or_malformed_record_cannot_advance(self):
        raw = json.loads(self.path(self.save()).read_bytes())
        for patch in (dict(schema_version=True), dict(attempts=True), dict(state='UNKNOWN'), dict(extra='value')):
            altered = dict(raw, **patch)
            data = json.dumps(altered, sort_keys=True, separators=(',', ':')).encode('utf-8')
            digest = hashlib.sha256(data).hexdigest()
            self.path(digest).write_bytes(data)
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                self.resume(digest)

    def test_legacy_checkpoint_roundtrip_preserved(self):
        task = workflow.advance(self.preflight, 'metadata_decision', source_sha=self.sha,
                                decision=Decision(True, 'METADATA_ONLY', self.plan.request))
        self.assertEqual(workflow.restore(json.loads(json.dumps(workflow.checkpoint(task))), source_sha=self.sha), task)


if __name__ == '__main__':
    unittest.main()
