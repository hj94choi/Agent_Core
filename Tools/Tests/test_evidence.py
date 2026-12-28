"""A scoped run can inform an outcome without executing project code again."""
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from Agent_Harness.git_source import SourceError
from Agent_Harness.outcome import test_evidence as summarize
from Tools import core


class TestEvidenceTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "current.json"
        self.prior = self.path.with_name("prior.json")
        self.base, self.ref = "a" * 40, "b" * 40
        self.cases = {"export.requested": "PASS", "export.legacy": "PASS"}

    def save(self, cases, *, prior=False, **fields):
        path = self.prior if prior else self.path
        states = list(cases.values())
        ok = all(v == "PASS" for v in states)
        data = dict(check="scoped_unittest", base=self.base, commit=self.base if prior else self.ref,
                    completion="NOT_RUN", stage="tests", test_ids=list(cases), outcomes=cases,
                    expected_tests=len(cases), tests=len(cases), required_tests=[],
                    failures=states.count("FAIL"), errors=states.count("ERROR"), skips=states.count("SKIP"),
                    unexpected_successes=0, expected_failures=0, status="PASS" if ok else "FAIL",
                    exit=0 if ok else 1, selectors=["private_context"])
        data.update(fields)
        path.write_bytes(json.dumps(data).encode())
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def report(self, **kwargs):
        return summarize(self.path, self.ref, ["export.requested"], ["export.legacy"], **kwargs)

    def test_exact_event_with_no_private_context_or_project_import(self):
        digest = self.save(self.cases)
        result = self.report()
        self.assertEqual(result["event"], dict(artifact=self.ref, proof=digest, target="PASS", control="PASS"))
        self.assertEqual(result["completion"], "NOT_RUN")
        self.assertNotIn("private_context", json.dumps(result))
        self.assertEqual(result, self.report())
        self.assertEqual(digest, hashlib.sha256(self.path.read_bytes()).hexdigest())

    def test_no_hidden_failures_or_credit_for_skips(self):
        for name, state, expected in (("export.requested", "ERROR", ("FAIL", "PASS")),
                                      ("export.legacy", "SKIP", ("PASS", "UNVERIFIED")),
                                      ("extra", "FAIL", ("PASS", "FAIL"))):
            with self.subTest(name=name):
                self.save({**self.cases, name: state})
                event = self.report()["event"]
                self.assertEqual((event["target"], event["control"]), expected)

    def test_reject_incomplete_substituted_or_ambiguous_results(self):
        for changes in (dict(stage="process_exit"), dict(commit=self.base), dict(exit=1),
                        dict(tests=1), dict(expected_tests=3), dict(required_tests=["missing"])):
            self.save(self.cases, **changes)
            with self.assertRaises(SourceError):
                self.report()
        self.save(self.cases)
        for ids in ([], ["missing"], ["export.requested"], ["export.legacy"] * 2):
            with self.assertRaises(ValueError):
                summarize(self.path, self.ref, ["export.requested"], ids)

    def test_compare_actual_ids_across_exact_revisions(self):
        before = {**self.cases, "again": "FAIL", "fixed": "ERROR"}
        digest = self.save(before, prior=True)
        after = {**self.cases, "export.legacy": "FAIL", "again": "ERROR", "fixed": "PASS", "new": "PASS"}
        self.save(after, baseline_receipt_sha256=digest, comparison={"still_failing": []})
        result = self.report(base=self.base, baseline=self.prior)
        self.assertIn("review", result)
        for key, name in (("regressed", "export.legacy"), ("still_failing", "again"),
                          ("recovered", "fixed"), ("added", "new")):
            self.assertEqual(result["comparison"][key], dict(count=1, examples=[name]))
        self.save(self.cases, baseline_receipt_sha256=digest)
        with self.assertRaisesRegex(ValueError, "missing baseline"):
            self.report(base=self.base, baseline=self.prior)

    def test_replay_wrong_base_and_rewritten_baseline_cannot_show_recurrence(self):
        digest = self.save(self.cases, prior=True)
        self.save(self.cases, baseline_receipt_sha256=digest)
        for values in ({}, dict(base=self.base), dict(baseline=self.prior),
                       dict(base=self.ref, baseline=self.prior), dict(base="f" * 40, baseline=self.prior)):
            with self.assertRaises(ValueError):
                self.report(**values)
        self.prior.write_bytes(self.prior.read_bytes() + b" ")
        with self.assertRaisesRegex(ValueError, "baseline supplied"):
            self.report(base=self.base, baseline=self.prior)

    def test_compact_even_when_many_tests_fail(self):
        self.save({**self.cases, **{f"tests.case_{i}": "FAIL" for i in range(998)}})
        summary = self.report()
        self.assertEqual(summary["failed"]["count"], 998)
        self.assertEqual(len(summary["failed"]["examples"]), 5)
        self.assertLess(len(json.dumps(summary)), self.path.stat().st_size)

    def test_cli_exit_codes(self):
        args = ["test-evidence", "--ref", self.ref, "--receipt", str(self.path),
                "--target-test", "export.requested", "--control-test", "export.legacy"]
        for expected, state in ((0, "PASS"), (1, "FAIL"), (1, "SKIP"), (2, None)):
            self.save({**self.cases, "export.legacy": state})
            output = io.StringIO()
            with redirect_stdout(output), redirect_stderr(io.StringIO()):
                self.assertEqual(core.main(args), expected)
            if expected == 2:
                self.assertFalse(output.getvalue())
            else:
                self.assertIn("event", json.loads(output.getvalue()))
