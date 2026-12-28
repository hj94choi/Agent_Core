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

    def answer(self, *extra):
        args = ["test-evidence", "--answer", "--ref", self.ref, "--receipt", str(self.path),
                "--target-test", "export.requested", "--control-test", "export.legacy", *extra]
        output = io.StringIO()
        with redirect_stdout(output), redirect_stderr(io.StringIO()):
            code = core.main(args)
        return code, output.getvalue()

    def test_answer_includes_every_test_and_no_evidence_metadata(self):
        self.save({**self.cases, "more": "PASS", "another": "PASS"},
                  answer=["FAIL"], event={"control": None})
        self.assertEqual(self.answer(), (0, '["PASS","PASS",4,0,0,0,0,0]\n'))

    def test_answer_keeps_unconfirmed_and_counts_failed_ids_once(self):
        self.save({**self.cases, "export.requested": "SKIP", "other": "ERROR"}, errors=3)
        self.assertEqual(self.answer(), (1, '["UNVERIFIED","FAIL",3,1,1,0,0,0]\n'))

    def test_answer_recomputes_changes_and_counts_beyond_examples(self):
        old = {**self.cases, "export.requested": "FAIL", "steady": "ERROR", "steady2": "FAIL"}
        digest = self.save(old, prior=True)
        current = {**old, "export.requested": "PASS", "steady": "FAIL", "export.legacy": "FAIL"}
        current.update({f"more.case{i}": "ERROR" for i in range(6)})
        self.save(current, baseline_receipt_sha256=digest, comparison={"recovered": []})
        args = ("--baseline-receipt", str(self.prior), "--base-ref", self.base)
        self.assertEqual(self.answer(*args), (1, '["PASS","FAIL",10,9,0,1,2,1]\n'))
        self.assertEqual(self.answer(), (2, ""))
        self.prior.write_bytes(self.prior.read_bytes() + b" ")
        self.assertEqual(self.answer(*args), (2, ""))

    def test_invalid_evidence_never_emits_a_final_answer(self):
        for changes in (dict(commit=self.base), dict(stage="process_exit"), dict(tests=1)):
            self.save(self.cases, **changes)
            self.assertEqual(self.answer(), (2, ""))
        self.path.write_bytes(b'{"status":"FAIL","status":"PASS"}')
        self.assertEqual(self.answer(), (2, ""))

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
