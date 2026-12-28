"""Exercise the same receipt reader through its single and batch command paths."""
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from Tools import core


def save(path, data):
    body = json.dumps(data).encode("utf8")
    path.write_bytes(body)
    return hashlib.sha256(body).hexdigest()


class PinnedEvidenceTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.now = self.root / "now.json"
        self.manifest = self.root / "jobs.json"
        self.ref = "a" * 40
        self.receipt = dict(check="scoped_unittest", commit=self.ref, exit=0, completion="NOT_RUN",
                            status="PASS", stage="tests", expected_tests=2, tests=2,
                            required_tests=[], test_ids=["target", "other"],
                            outcomes={"target": "PASS", "other": "PASS"}, failures=0, errors=0,
                            skips=0, expected_failures=0, unexpected_successes=0)
        self.job = dict(id="one", ref=self.ref, receipt=self.now.name, sha256=save(self.now, self.receipt),
                        target=["target"], control=["other"])
        self.passed = ["PASS", "PASS", 2, 0, 0, 0, 0, 0]

    def call(self, *args):
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()):
            code = core.main(args)
            return code, json.loads(out.getvalue()) if out.getvalue() else None

    def batch(self, jobs, digest=None):
        actual = save(self.manifest, jobs)
        return self.call("test-evidence-batch", "--manifest", str(self.manifest), "--sha256", digest or actual)

    def single(self, *extra):
        return self.call("test-evidence", "--receipt", str(self.now), "--ref", self.ref, "--answer",
                         "--target-test", "target", "--control-test", "other", *extra)

    def test_recheck_same_path_even_with_identical_commit_and_inventory(self):
        pin = self.job["sha256"]
        self.assertEqual(self.single("--receipt-sha256", pin), (0, self.passed))
        self.assertEqual(self.batch([self.job]), (0, {"one": self.passed}))
        self.now.write_bytes(self.now.read_bytes() + b" ")
        self.assertEqual(self.single(), (0, self.passed))
        self.assertEqual(self.single("--receipt-sha256", pin), (2, None))
        self.assertEqual(self.batch([self.job]), (2, {"one": None}))
        self.assertEqual(self.single("--receipt-sha256", "short"), (2, None))

    def test_manifest_must_match_before_opening_any_jobs(self):
        with patch("Agent_Harness.outcome.test_evidence") as evaluate:
            self.assertEqual(self.batch([self.job], "0" * 64), (2, None))
            for invalid in ([], [self.job, self.job], [self.job] * 33, {}, [None]):
                self.assertEqual(self.batch(invalid), (2, None))
            for fields in (dict(id=""), dict(sha256=None), dict(target=[{}]), dict(control="other"),
                           dict(extra=1), dict(base_ref="b" * 40), dict(receipt="NUL.json"),
                           dict(target=["target", "target"]), dict(control=["other", "other"]),
                           dict(target=["other"]), dict(base_ref=self.ref, baseline_receipt="prior.json"),
                           dict(receipt="../now.json"), dict(receipt="C:now.json"),
                           dict(receipt=str(self.now)), dict(receipt="dir\\now.json")):
                job = dict(self.job, id="two")
                job.update(fields)
                with self.subTest(fields=fields):
                    self.assertEqual(self.batch([self.job, job]), (2, None))
            evaluate.assert_not_called()

    def test_missing_corrupt_and_oversize_evidence_never_masks_other_answers(self):
        bad = self.root / "private.json"
        other = dict(self.job, id="two", receipt=bad.name)
        for body in (None, b'{"same":1,"same":2}', b"\xff", b" " * 1_048_577):
            if body is not None:
                bad.write_bytes(body)
                other.update(sha256=hashlib.sha256(body).hexdigest())
            self.assertEqual(self.batch([other, self.job]), (2, {"two": None, "one": self.passed}))

    def test_keep_valid_mixed_subtest_counts_and_failures(self):
        bad = dict(self.receipt, exit=1, status="FAIL", errors=3, failures=1,
                   outcomes={"target": "ERROR", "other": "PASS"})
        prior = self.root / "prior.json"
        digest = save(prior, dict(bad, commit="b" * 40))
        first = dict(self.job, receipt=prior.name, ref="b" * 40, sha256=digest)
        second = dict(self.job, id="two", base_ref=first["ref"], baseline_receipt=prior.name,
                      sha256=save(self.now, dict(self.receipt, base=first["ref"], baseline_receipt_sha256=digest)))
        recovered = self.passed[:-1] + [1]
        self.assertEqual(self.batch([first, second]), (1, {"one": ["FAIL", "PASS", 2, 1, 0, 0, 0, 0],
                                                           "two": recovered}))
        prior.write_bytes(prior.read_bytes() + b" ")
        self.assertEqual(self.batch([first, second]), (2, {"one": None, "two": None}))

    def test_receipt_must_explain_its_error_and_failure_counts(self):
        for label, errors, failures in (("FAIL", 1, 1), ("SKIP", 0, 1)):
            body = dict(self.receipt, exit=1, status="FAIL", errors=errors, failures=failures,
                        skips=int(label == "SKIP"), outcomes={"target": label, "other": "PASS"})
            job = dict(self.job, sha256=save(self.now, body))
            self.assertEqual(self.single(), (2, None))
            self.assertEqual(self.batch([job]), (2, {"one": None}))

    def test_results_are_scoped_per_request_without_reusing_verdicts(self):
        body = dict(self.receipt, exit=1, status="FAIL", skips=1,
                    outcomes={"target": "SKIP", "other": "PASS"})
        first = dict(self.job, sha256=save(self.now, body))
        second = dict(first, id="two", target=["other"], control=["target"])
        code, answers = self.batch([first, second])
        self.assertEqual(code, 1)
        self.assertEqual(answers["one"][:2], ["UNVERIFIED", "PASS"])
        self.assertEqual(answers["two"][:2], ["PASS", "UNVERIFIED"])

    def test_cli_reads_receipts_without_loading_execution_tools(self):
        script = """
import runpy, sys
try:
    runpy.run_path("Tools/core.py", run_name="__main__")
finally:
    assert "Agent_Harness.receipts" in sys.modules
    assert "Agent_Harness.verification" not in sys.modules
    assert "Agent_Harness.unittest_runner" not in sys.modules
"""
        digest = save(self.manifest, [self.job])
        child = subprocess.run([sys.executable, "-I", "-B", "-c", script, "test-evidence-batch",
                                "--manifest", str(self.manifest), "--sha256", digest],
                               cwd=core.ROOT, capture_output=True, timeout=20)
        self.assertEqual(child.returncode, 0, child.stderr)
        self.assertEqual(json.loads(child.stdout), {"one": self.passed})
