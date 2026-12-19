"""Local project learning and recovery without an external service or display."""

import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from Agent_Harness.feedback import from_receipt, observation, record
from Agent_Harness.git_source import SourceError
from Tools.core_desk import run_action, recommendations, restore_plan, save_copy

CLI = Path(__file__).resolve().parents[1] / "core.py"


class ProjectFeedback(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name).resolve()
        self.src = self.folder / "app"
        self.src.mkdir()
        self.git("init", "-qb", "main")
        self.git("config", "core.autocrlf", "false")
        self.sample = self.src / "private-user-file.txt"
        self.sample.write_bytes(b"local-only demo\x00")
        self.base = self.commit()

    def git(self, *args):
        cmd = ["git", "-C", self.src, "-c", "user.name=Fixture", "-c", "user.email=test@example.invalid",
               "-c", "commit.gpgsign=false", *args]
        return subprocess.check_output(cmd, text=True).strip()

    def commit(self):
        self.git("add", ".")
        self.git("commit", "-qm", "sample")
        return self.git("rev-parse", "HEAD")

    def cli(self, *args, code=0):
        p = subprocess.run([sys.executable, "-B", CLI, *args], capture_output=True, text=True)
        self.assertEqual(p.returncode, code, p.stdout + p.stderr)
        return json.loads(p.stdout.splitlines()[-1])

    def event(self, source, symptom="failure", origin="native", work="upgrade", status="FAIL", **kw):
        return observation(self.src, source, "update", status, origin=origin, workload=work,
                           proof=symptom, symptoms=[symptom], **kw)

    def test_exact_duplicate_and_different_symptoms(self):
        for row in (self.event(self.base), self.event(self.base), self.event("a"*40, "different")):
            report = record(self.src, self.folder, row)
        self.assertEqual(report["observations"], 2)
        self.assertFalse(report["topics"][0]["repeated"])
        report = record(self.src, self.folder, self.event("b"*40))
        self.assertTrue(report["topics"][0]["repeated"])
        self.assertIsNone(report["topics"][0]["interventions"])
        self.assertEqual(report["completion"], "NOT_RUN")
        self.assertIn("반복", recommendations(report)[0])
        with self.assertRaises(SourceError):
            record(self.src, self.folder, self.event(self.base, status="PASS"))

    def test_project_workload_and_simulation_isolation(self):
        rows = [self.event(self.base), self.event("a"*40, work="install"),
                self.event("b"*40, origin="simulation"), self.event("c"*40, work="other",
                           status="PASS", elapsed_ms=203, interventions=0)]
        for row in rows:
            summary = record(self.src, self.folder, row)
        self.assertEqual(len(summary["topics"]), 4)
        self.assertFalse(any(row["repeated"] for row in summary["topics"]))
        measured = next(row for row in summary["topics"] if row["measured_passes"])
        self.assertEqual((measured["median_ms"], measured["interventions"]), (203, 0))
        other = self.folder / "another"
        other.mkdir()
        self.assertEqual(record(other, self.folder)["observations"], 0)
        with self.assertRaises(SourceError):
            record(other, self.folder, rows[0])
        with self.assertRaises(SourceError):
            record(self.src, self.src, rows[0])

    def test_disagreements_or_child_exit_never_contribute_success(self):
        for stage in ("child", "process_exit", "tests"):
            r = dict(check="scoped_unittest", status="UNVERIFIED", stage=stage, commit=self.base,
                     exit=7, outcomes={"example.test": "PASS"}, expected_tests=1)
            event = from_receipt(self.src, r)
            self.assertEqual((event["status"], event["category"]), ("UNVERIFIED", "test_exit"))

    def test_cross_project_review_excludes_duplicate_roots_and_simulations(self):
        other = self.folder / "other"
        other.mkdir()
        record(self.src, self.folder, self.event(self.base))
        args = ["feedback", "--repo", self.src, "--repo", self.src, "--repo", other,
                "--observations", self.folder]
        for origin, expected in [("simulation", 0), ("native", 1)]:
            event = observation(other, "c"*40, "update", "FAIL", proof="result",
                                origin=origin, workload="upgrade")
            record(other, self.folder, event)
            summary = self.cli(*args)
            self.assertEqual(len(summary["projects"]), 2)
            self.assertEqual(len(summary["common_review"]), expected)
            self.assertNotIn(str(self.src), json.dumps(summary))
            self.assertEqual(summary["completion"], "NOT_RUN")
        self.assertEqual(summary["common_review"][0]["projects"], 2)

    def test_no_default_storage_and_no_content_in_local_database(self):
        args = ["verify", "--repo", self.src]
        self.sample.unlink()
        plain = self.cli(*args, code=1)
        self.assertNotIn("feedback", plain)
        self.assertFalse(list(self.folder.glob("*.sqlite3")))
        result = self.cli(*args, "--observations", self.folder, code=1)
        self.assertTrue(result["feedback"]["saved"])
        self.assertEqual(result["feedback"]["review_next"], ["workspace"])
        repeat = run_action("diagnose", self.src, self.folder)
        self.assertEqual(repeat[3]["observations"], 1)
        raw = next(self.folder.glob("*.sqlite3")).read_bytes()
        for forbidden in (self.sample.name, str(self.src), "local-only demo"):
            self.assertNotIn(forbidden.encode(), raw)
        bad = self.cli(*args, "--observations", self.src, code=1)
        self.assertFalse(bad["feedback"]["saved"])
        self.assertEqual(bad["status"], "REVIEW")

    def test_real_unit_failures_and_recovery(self):
        for i in range(3):
            (self.src / "test_sample.py").write_text(
                f"import unittest\nclass Test(unittest.TestCase):\n    def test_case(self): self.assertEqual({i}, 2)\n")
            head = self.commit()
            receipt = self.cli("audit", "--repo", self.src, "--base-ref", self.base,
                               "--ref", head, "--allow-path", "test_sample.py", "--unit-test",
                               "test_sample.Test", "--expected-tests", "1", "--observations",
                               self.folder, code=int(i < 2))
            self.assertTrue(receipt["feedback"]["saved"])
        topic = record(self.src, self.folder)["topics"][0]
        self.assertEqual((topic["repeated"], topic["affected_revisions"], topic["latest_observation"]),
                         (True, 2, "PASS"))

    def test_blocked_scope_is_separate_from_tests(self):
        self.sample.write_bytes(b"other")
        result = self.cli("audit", "--repo", self.src, "--base-ref", self.base,
                          "--ref", self.commit(), "--allow-path", "other.py", "--unit-test",
                          "test_never", "--expected-tests", "1", "--observations", self.folder, code=1)
        self.assertEqual(result["tests"], "NOT_RUN")
        self.assertEqual(result["feedback"]["review_next"], ["scope"])

    def test_recovery_review_and_recheck(self):
        name = self.sample.name
        result = run_action("backup", self.src, self.folder, (self.folder, [name]))
        self.assertEqual(result[0], "PASS", result[1])
        path = Path(result[1][-1])
        self.sample.unlink()
        preview = run_action("preview", self.src, self.folder, path)
        self.assertEqual(preview[0], "PREVIEW")
        self.assertFalse(self.sample.exists())
        self.sample.write_bytes(b"new work")
        denied = run_action("restore", self.src, self.folder, preview[2])
        self.assertEqual(denied[0], "BLOCKED")
        self.assertEqual(self.sample.read_bytes(), b"new work")
        self.sample.unlink()
        new_plan = run_action("preview", self.src, self.folder, path)
        ok = run_action("restore", self.src, self.folder, new_plan[2])
        self.assertEqual(ok[0], "PASS")
        self.assertEqual(self.sample.read_bytes(), b"local-only demo\x00")
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertIsNone(run_action("preview", self.src, self.folder, path)[2])

    def test_damaged_copy_blocked_and_initial_commit_is_unknown(self):
        self.assertEqual(run_action("verify", self.src)[0], "UNVERIFIED")
        p, _ = save_copy(self.src, self.folder, [self.sample.name])
        self.sample.unlink()
        (p.parent / "files" / self.sample.name).write_bytes(b"wrong")
        with self.assertRaises(SourceError):
            restore_plan(self.src, p)
        self.assertFalse(self.sample.exists())
        (self.src / "next").write_text("next")
        self.commit()
        status, _, _, report = run_action("verify", self.src, self.folder)
        self.assertEqual(status, "REVIEW")
        self.assertEqual(report["topics"][0]["category"], "source")

    def test_desk_controller_forgets_preview_after_another_action(self):
        from unittest.mock import Mock
        from queue import Queue
        from Tools.core_desk import Desk
        desk = Desk.__new__(Desk)
        desk.root, desk.folder, desk.busy, desk.notes = self.src, self.folder, False, []
        desk.window, desk.progress, desk.tabs = Mock(), Mock(), Mock()
        desk.output, desk.insights = Mock(), Mock()
        desk.storage, desk.state = Mock(), Mock()
        desk.buttons = {name: Mock() for name in ("open", "diagnose", "restore", "copy", "folder")}
        desk.results = Queue()
        desk.plan = None
        desk.root = None
        desk.refresh()
        desk.buttons["open"].configure.assert_any_call(style="Main.TButton")
        desk.root = self.src
        desk.refresh()
        desk.buttons["diagnose"].configure.assert_any_call(style="Main.TButton")
        desk.buttons["folder"].configure.assert_any_call(text="연결 해제")
        desk.folder = None
        desk.refresh()
        desk.buttons["folder"].configure.assert_called_with(text="기록 연결")
        desk.folder = self.folder

        def click(name, data=None):
            desk.start(name, data)
            if desk.busy:
                result = desk.results.get(timeout=10)
                desk.results.put(result)
                desk.poll(name)
            self.assertFalse(desk.busy)
            return desk.buttons["restore"].configure.call_args.kwargs["state"]

        p, _ = save_copy(self.src, self.folder, [self.sample.name])
        self.sample.unlink()
        self.assertEqual(click("preview", p), "normal")
        self.assertEqual(click("diagnose"), "disabled")
        self.assertTrue(desk.notes)
        desk.copy()
        copied = desk.window.clipboard_append.call_args.args[0]
        self.assertNotIn(self.sample.name, copied)
        self.assertNotIn(str(self.src), copied)
        self.assertEqual(click("preview", p), "normal")
        self.assertEqual(click("restore", desk.plan), "disabled")
        self.assertTrue(self.sample.exists())

    def test_storage_bound(self):
        for n in range(259):
            record(self.src, self.folder, self.event(f"{n:040x}"))
        self.assertEqual(record(self.src, self.folder)["observations"], 256)
