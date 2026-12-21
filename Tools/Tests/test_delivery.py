import json
import subprocess
import sys
import unittest
from pathlib import Path

from Agent_Harness.delivery import commitment, delivery, run_checks


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        self.steps = {}
        self.plan = dict(goal="Verify both exports and deliver the first", owner="lead", steps=self.steps)
        self.targets = {"one": "a" * 40, "two": "b" * 40}
        self.rows = {}
        self.add("read")
        self.add("deliver", after=["read"], kind="write")
        self.add("verify", target="two")

    def add(self, key, target="one", after=None, kind="read"):
        self.steps[key] = dict(action="check " + key, target=target, owner="tester", after=after or [],
                               kind=kind, accept="matches the approved fixture", retry="compare old export")

    def report(self, control="continue"):
        return delivery(self.plan, self.targets, self.rows, control=control)

    def record(self, key, state="PASS"):
        task = next(t for t in self.report()["next"] if t["id"] == key)
        self.rows[key] = dict(state=state, binding=task["binding"], evidence="receipt/" + key)

    def test_complete_needs_every_receipt(self):
        for key in ("read", "deliver", "verify"):
            self.assertNotEqual(self.report()["status"], "COMPLETE")
            self.record(key)
        self.assertEqual(self.report()["status"], "COMPLETE")
        self.targets["one"] = "c" * 40
        out = self.report()
        self.assertEqual(out["blocked"]["deliver"]["reason"], "RECONCILE")
        self.assertEqual(out["passed"], ["verify"])
        self.assertFalse(out["next"])

    def test_independent_work_survives_hold(self):
        self.record("read", "BLOCKED")
        self.assertEqual([t["id"] for t in self.report()["next"]], ["verify"])
        self.record("verify")
        self.assertEqual(self.report()["status"], "BLOCKED")
        self.assertEqual(self.report()["waiting"], {"deliver": ["read"]})

    def test_mismatch_cannot_replay_a_write(self):
        self.record("read")
        self.record("deliver")
        self.steps["read"]["accept"] = "also preserves whitespace"
        self.assertIn("deliver", self.report()["blocked"])
        self.assertNotIn("read", self.report()["passed"])

    def test_one_writer_and_no_race(self):
        self.add("second", kind="write")
        self.assertEqual([t["id"] for t in self.report()["next"]], ["read", "verify"])
        self.record("read", "RUNNING")
        self.record("verify")
        self.assertEqual(self.report()["status"], "OBSERVE")
        self.rows["read"]["state"] = "PASS"
        self.assertEqual(len(self.report()["next"]), 1)

    def test_reconcile_failure_or_uncertainty(self):
        self.record("read")
        self.record("deliver", "FAIL")
        for state in ("FAIL", "UNCERTAIN", "UNVERIFIED"):
            self.rows["deliver"]["state"] = state
            self.assertEqual(self.report()["blocked"]["deliver"]["reason"], "RECONCILE")
            self.assertEqual([t["id"] for t in self.report()["next"]], ["verify"])

    def test_missing_result_after_acknowledgement_needs_matching_recovery(self):
        pin = commitment(self.plan, self.targets)
        self.record("read")
        self.record("deliver", "UNCERTAIN")
        self.rows["deliver"]["evidence"] = "ack/export-7, result unavailable"
        self.record("verify", "NOT_RUN")
        attempts = []

        def check(state):
            def observe(task):
                attempts.append((task["id"], task["reason"], task["action"]))
                return state, "receipt/verify"
            return run_checks(self.plan, self.targets, self.rows, accepted=pin,
                              control=lambda: "continue", save=lambda k, row: row, observe=observe)

        first = check("FAIL")
        self.assertEqual(attempts, [("verify", "NOT_RUN", self.steps["verify"]["action"])])
        self.assertEqual([task["id"] for task in first["next"]], ["verify"])
        second = check("PASS")
        self.assertEqual(attempts[1:], [("verify", "FAIL", self.steps["verify"]["retry"])])
        self.assertEqual(second["status"], "BLOCKED")
        self.assertEqual(second["blocked"]["deliver"]["reason"], "RECONCILE")
        self.assertFalse(second["deliverable"])

        unrelated = dict(self.rows, deliver=self.rows["verify"])
        rejected = delivery(self.plan, self.targets, unrelated, accepted=pin)
        self.assertFalse(rejected["deliverable"])
        self.assertFalse(rejected["next"])
        self.rows["deliver"].update(state="PASS", evidence="receipt/export-7")
        self.assertTrue(delivery(self.plan, self.targets, self.rows, accepted=pin)["deliverable"])

    def test_retry_is_different_and_bounded(self):
        attempted = []
        result = run_checks(self.plan, self.targets, self.rows,
                            control=lambda: "continue", save=lambda k, row: row,
                            observe=lambda t: (attempted.append(t["id"]) or "FAIL", "test output"))
        self.assertEqual(attempted, ["read", "verify"])
        self.assertTrue(all(t["action"] == "compare old export" for t in result["next"]))

    def test_followups_and_readback(self):
        reports, starts, log = [], [], {}
        def save(key, row):
            log[key] = row
            return log[key]
        out = run_checks(self.plan, self.targets, self.rows, control=lambda: "continue", save=save,
                         report=lambda r: reports.append(r["next"][0]["id"]),
                         observe=lambda t: (starts.append(t["id"]) or "PASS", "receipt"))
        self.assertEqual(starts, ["read", "verify"])
        self.assertEqual(reports, starts)
        self.assertEqual(log, self.rows)
        self.assertEqual([t["id"] for t in out["next"]], ["deliver"])
        self.assertEqual(out["status"], "CONTINUE")

    def test_explicit_control_after_progress(self):
        for signal in ("pause", "stop"):
            signals = iter(["continue", signal])
            out = run_checks(self.plan, self.targets, self.rows, report=lambda r: None,
                             control=lambda: next(signals), save=self.fail, observe=self.fail)
            self.assertEqual(out["status"], signal.upper())
            self.assertEqual(out["next"], [])

    def test_readback_failure_never_advances(self):
        with self.assertRaisesRegex(ValueError, "readback"):
            run_checks(self.plan, self.targets, self.rows, control=lambda: "continue",
                       observe=lambda t: ("PASS", "receipt"), save=lambda k, r: None)
        self.assertFalse(self.rows)

    def test_invalid_inputs(self):
        self.steps["read"]["after"] = ["deliver"]
        with self.assertRaisesRegex(ValueError, "Cyclic"):
            self.report()
        self.steps["read"]["after"] = ["gone"]
        with self.assertRaises(ValueError):
            self.report()
        self.steps.clear()
        with self.assertRaises(ValueError):
            self.report()

    def test_blank_claim_or_review_is_not_evidence(self):
        self.record("read")
        self.rows["read"]["evidence"] = ""
        with self.assertRaises(ValueError):
            self.report()
        self.rows["read"].update(evidence="receipt", state="REVIEWED")
        with self.assertRaises(ValueError):
            self.report()

    def test_substitute_plan_cannot_close_even_with_matching_receipts(self):
        pin = commitment(self.plan, self.targets)
        del self.steps["deliver"]
        for key in ("verify", "read"):
            self.record(key)
        self.assertEqual(self.report()["status"], "COMPLETE")
        self.assertFalse(self.report()["deliverable"])
        with self.assertRaisesRegex(ValueError, "original"):
            delivery(self.plan, self.targets, self.rows, accepted=pin)

    def test_rebound_revision_and_changed_terms(self):
        pin = commitment(self.plan, self.targets)
        self.targets["two"] = "c" * 40
        for key in ("read", "deliver", "verify"):
            self.record(key)
        with self.assertRaises(ValueError):
            delivery(self.plan, self.targets, self.rows, accepted=pin)
        self.targets["two"] = "b" * 40
        self.steps["verify"]["accept"] = "different condition"
        with self.assertRaises(ValueError):
            delivery(self.plan, self.targets, self.rows, accepted=pin)

    def test_bound_controls_and_completion(self):
        pin = commitment(self.plan, self.targets)
        for key in ("verify", "read", "deliver"):
            self.record(key)
        for signal in ("pause", "stop", "continue"):
            result = delivery(self.plan, self.targets, self.rows, control=signal, accepted=pin)
            self.assertEqual(result["deliverable"], signal == "continue")
            self.assertTrue(result["bound"])

    def test_progress_cannot_shrink_work_or_repeat_a_settled_read(self):
        with self.assertRaisesRegex(ValueError, "progress"):
            run_checks(self.plan, self.targets, self.rows, report=lambda r: self.steps.pop("deliver"),
                       control=lambda: "continue", save=self.fail, observe=self.fail)
        out = run_checks(self.plan, self.targets, self.rows,
                         report=lambda r: self.record(r["next"][0]["id"]),
                         control=lambda: "continue", save=self.fail, observe=self.fail)
        self.assertFalse(out["deliverable"])
        self.assertEqual(len(out["passed"]), 2)

    def test_cli(self):
        def call(data, *args):
            cli = Path(__file__).resolve().parents[1] / "core.py"
            proc = subprocess.run([sys.executable, "-B", cli, "delivery", *args], input=data.encode(),
                                  capture_output=True, timeout=20)
            return proc.returncode, json.loads(proc.stdout)["status"]
        def request():
            return json.dumps(dict(plan=self.plan, targets=self.targets, receipts=self.rows, control="continue"))
        self.assertEqual(call(request()), (1, "CONTINUE"))
        self.assertEqual(call('{"plan":{}, "plan":{}}'), (2, "INVALID"))
        for key in ("read", "verify", "deliver"):
            self.record(key)
        self.assertEqual(call(request()), (1, "UNBOUND"))
        pin = commitment(self.plan, self.targets)
        self.assertEqual(call(request(), "--accepted", pin), (0, "COMPLETE"))
        self.assertEqual(call(request(), "--accepted", "0" * 64), (2, "INVALID"))
