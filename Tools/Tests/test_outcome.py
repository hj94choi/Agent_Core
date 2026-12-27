import json
from pathlib import Path
import subprocess
import sys
import unittest

from Agent_Harness.delivery import commitment, delivery
from Agent_Harness.outcome import assess


class ProjectOutcomeTests(unittest.TestCase):
    def setUp(self):
        plan = dict(goal="Export an accessible report", owner="lead", steps={
            "export": dict(owner="lead", target="report", kind="write", after=[],
                           action="Export", accept="Opens and totals agree", retry="Inspect file")
        })
        self.record = dict(plan=plan, targets={"report": "a" * 40}, receipts={}, control="continue")
        self.pin = commitment(plan, self.record["targets"])
        self.check = dict(artifact="b" * 64, proof="c" * 64, target="PASS", control="PASS")
        self.events = [self.check]
        self.case = dict(delivery=self.record, core="d" * 40, origin="live", window="closed",
                         events=self.events)
        self.row = dict(binding=delivery(**self.record)["next"][0]["binding"], state="PASS",
                        evidence="Private note core={} artifact={} proof={}".format(
                            self.case["core"], self.check["artifact"], self.check["proof"]))
        self.record["receipts"]["export"] = self.row

    def score(self):
        return assess(self.case, self.pin)

    def test_verified_single_case_cannot_establish_a_core_effect(self):
        result = self.score()
        self.assertEqual((result["status"], result["first"], result["latest"]),
                         ("VERIFIED", "PASS", "PASS"))
        self.assertEqual(result["interventions"], 0)
        self.assertTrue(result["linked"])
        self.assertEqual(result["core_effect"], "UNMEASURED")
        self.assertNotIn("Private note", json.dumps(result))

    def test_incomplete_coverage_does_not_imply_zero(self):
        for window in ("open", "unknown"):
            self.case["window"] = window
            self.assertEqual(self.score()["status"], "PROVISIONAL")
            self.assertIsNone(self.score()["interventions"])
        self.assertIsNone(self.score()["first"])
        self.events.append({"turn": "restart"})
        self.assertEqual(self.score()["minimum_interventions"], 1)

    def test_correction_and_replayed_proof_do_not_close_a_case(self):
        turn = {"turn": "T"}
        self.events.extend([turn, turn, self.check.copy()])
        result = self.score()
        self.assertEqual((result["status"], result["interventions"], result["checks"]),
                         ("REOPENED", 1, 1))
        self.events.append(dict(self.check, proof="e" * 64))
        self.assertEqual(self.score()["status"], "UNVERIFIED")
        self.row["evidence"] = self.row["evidence"].replace("c" * 64, "e" * 64)
        self.events.append(turn)
        self.assertEqual(self.score()["status"], "VERIFIED")
        self.assertEqual(self.score()["interventions"], 1)

    def test_fault_then_fix_preserves_failed_attempt(self):
        self.events.insert(0, dict(self.check, proof="e" * 64, control="FAIL"))
        self.assertEqual(self.score()["first"], "FAIL")
        self.assertEqual(self.score()["status"], "VERIFIED")
        self.events.append(dict(self.check, proof="f" * 64, target="FAIL"))
        self.assertEqual(self.score()["status"], "FAILED")
        self.assertEqual(self.score()["checks"], 3)

    def test_reference_sources_and_unknown_revision(self):
        for origin in ("retrospective", "simulation"):
            self.case["origin"] = origin
            self.assertEqual(self.score()["status"], "REFERENCE")
            self.assertIsNone(self.score()["first"])
        self.case.update(origin="live", core=None)
        self.assertEqual(self.score()["status"], "REFERENCE")

    def test_unrelated_claims_cannot_turn_into_proof(self):
        original = self.row["evidence"]
        for text in ("passed", original + "x", original + " artifact=" + "f" * 64,
                     original.replace("d" * 40, "1" * 40)):
            self.row["evidence"] = text
            self.assertEqual(self.score()["status"], "UNVERIFIED")
        self.row["evidence"] = original
        self.row["binding"] = "e" * 64
        self.assertEqual(self.score()["status"], "UNVERIFIED")

    def test_first_check_after_a_correction_is_still_recorded(self):
        self.events[:0] = [{"turn": "T"}, dict(self.check, proof="f" * 64, target="FAIL")]
        result = self.score()
        self.assertEqual((result["first"], result["latest"], result["interventions"]),
                         ("FAIL", "PASS", 1))

    def test_output_must_cover_writes_even_if_preflight_passed(self):
        steps = self.record["plan"]["steps"]
        steps["preview"] = dict(steps["export"], kind="read", action="Preview")
        steps["export"]["after"] = ["preview"]
        self.pin = commitment(self.record["plan"], self.record["targets"])
        rows = self.record["receipts"]
        rows.clear()
        rows["preview"] = dict(self.row, binding=delivery(**self.record)["next"][0]["binding"])
        rows["export"] = dict(self.row, binding=delivery(**self.record)["next"][0]["binding"],
                              evidence="Replaced output artifact=" + "f" * 64)
        self.assertEqual(self.score()["delivery"], "COMPLETE")
        self.assertEqual(self.score()["status"], "UNVERIFIED")
        rows["export"]["evidence"] = self.row["evidence"]
        self.assertEqual(self.score()["status"], "VERIFIED")

    def test_unordered_writes_require_evidence_covering_both(self):
        steps = self.record["plan"]["steps"]
        steps["copy"] = dict(steps["export"], action="Save second format")
        steps["review"] = dict(steps["export"], kind="read", after=["export", "copy"])
        self.pin = commitment(self.record["plan"], self.record["targets"])
        rows = self.record["receipts"]
        rows.clear()
        for key in ("export", "copy", "review"):
            step = next(t for t in delivery(**self.record)["next"] if t["id"] == key)
            rows[key] = dict(self.row, binding=step["binding"])
        self.assertEqual(self.score()["status"], "VERIFIED")
        rows["review"]["evidence"] = "Separate files only"
        self.assertEqual(self.score()["status"], "UNVERIFIED")

    def test_guarded_effect_includes_review_dependencies(self):
        plan = self.record["plan"]
        steps = plan["steps"]
        self.record["targets"]["data"] = "e" * 40
        steps["prepare"] = dict(steps["export"], target="data", action="Build input")
        for name in ("accuracy", "usability"):
            steps[name] = dict(steps["export"], kind="read", after=["prepare"], action=name)
        plan["review"] = dict(author="maker", reviewers=["A", "B"],
                              checks=["accuracy", "usability"], effects=["export"])
        self.pin = commitment(plan, self.record["targets"])
        rows = self.record["receipts"]
        rows.clear()
        for key in ("prepare", "accuracy", "usability", "export"):
            step = next(t for t in delivery(**self.record)["next"] if t["id"] == key)
            rows[key] = dict(self.row, binding=step["binding"],
                             evidence=self.row["evidence"] if key == "export" else "Checked")
        self.assertEqual(self.score()["delivery"], "COMPLETE")
        self.assertEqual(self.score()["status"], "VERIFIED")

    def test_gates_and_missing_checks(self):
        for control in ("pause", "stop"):
            self.record["control"] = control
            self.assertEqual(self.score()["status"], "UNVERIFIED")
        self.record["control"] = "continue"
        for state in ("RUNNING", "BLOCKED", "UNCERTAIN"):
            self.row["state"] = state
            self.assertEqual(self.score()["status"], "UNVERIFIED")
        self.row["state"] = "PASS"
        self.check["control"] = "UNVERIFIED"
        self.assertEqual(self.score()["status"], "UNVERIFIED")
        self.events.clear()
        self.assertEqual(self.score()["status"], "UNVERIFIED")

    def test_reject_conflicting_history_or_changed_intake(self):
        for invalid in (dict(self.check, target="FAIL"), {"turn": ""}, {"turn": "T", "body": "text"},
                        dict(self.check, proof="invalid"), dict(self.check, target="OK")):
            self.events.append(invalid)
            with self.assertRaises(ValueError):
                self.score()
            self.events.pop()
        self.record["plan"]["goal"] = "Less work"
        with self.assertRaises(ValueError):
            self.score()

    def test_cli_reports_unverified_and_invalid_separately(self):
        for window, expected in (("closed", 0), ("open", 1), ("invalid", 2)):
            self.case["window"] = window
            run = subprocess.run([sys.executable, "-I", "-B", "Tools/core.py", "outcome",
                                  "--accepted", self.pin], cwd=Path(__file__).resolve().parents[2],
                                 input=json.dumps(self.case).encode(), capture_output=True)
            self.assertEqual(run.returncode, expected, run.stdout + run.stderr)
            self.assertEqual(json.loads(run.stdout)["status"], ("VERIFIED", "PROVISIONAL", "INVALID")[expected])
