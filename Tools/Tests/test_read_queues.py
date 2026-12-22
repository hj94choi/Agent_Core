"""Plan independent reads before intake and reconcile per-worker results."""
import unittest

from Agent_Harness.delivery import commitment, delivery, read_queues, run_checks


class ReadQueueTests(unittest.TestCase):
    def setUp(self):
        self.queues = read_queues(dict(c=5, a=10, b=7), workers=["x", "y"], start_gap_ms=3)
        self.steps = {key: dict(owner=owner, target=key, kind="read", after=[], action="inspect",
                                retry="diagnose", accept="matches fixture")
                      for owner, keys in self.queues.items() for key in keys}
        self.plan = dict(goal="Check all fixtures", owner="lead", steps=self.steps)
        self.targets = dict.fromkeys(self.steps, "a" * 40)
        self.pin = commitment(self.plan, self.targets)
        self.calls = []

    def drive(self, rows, worker="x", **changes):
        def observe(task):
            self.assertEqual(task["owner"], worker)
            self.calls.append(task["id"])
            return "PASS", "checked " + task["id"]

        options = dict(worker=worker, accepted=self.pin, observe=observe,
                       save=lambda key, row: row, control=lambda: "continue")
        return run_checks(self.plan, self.targets, rows, **{**options, **changes})

    def row(self, key, state):
        tasks = delivery(self.plan, self.targets, {}, accepted=self.pin)["next"]
        binding = next(t["binding"] for t in tasks if t["id"] == key)
        return dict(binding=binding, state=state, evidence="prior " + key)

    def test_longest_first_and_launch_gap(self):
        self.assertEqual(self.queues, {"x": ["a", "c"], "y": ["b"]})
        costs = dict(c=5, a=10, b=7)
        self.assertEqual(read_queues(costs, workers=["x", "y"]), {"x": ["a"], "y": ["b", "c"]})
        self.assertEqual(read_queues(costs, workers=["x", "y", "z"], start_gap_ms=20),
                         {"x": ["a", "b", "c"]})

    def test_reject_malformed_estimates_and_workers(self):
        for invalid in ({}, [], {"": 1}, {"a": 0}, {"a": -1}, {"a": 1.2}, {"a": True}):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                read_queues(invalid, workers=["x"])
        for workers in ([], "x", [""], ["x", "x"], list("abcde")):
            with self.subTest(workers=workers), self.assertRaises(ValueError):
                read_queues({"a": 1}, workers=workers)
        for gap in (-1, True, 0.5):
            with self.assertRaises(ValueError):
                read_queues({"a": 1}, workers=["x"], start_gap_ms=gap)

    def test_one_pin_across_progress_and_merged_receipts(self):
        first, second, reports = {}, {}, []
        self.assertFalse(self.drive(first, report=reports.append)["deliverable"])
        self.assertEqual([r["commitment"] for r in reports], [self.pin, self.pin])
        self.assertEqual(list(first), ["a", "c"])
        self.assertFalse(self.drive(second, "y")["deliverable"])
        self.assertEqual(list(second), ["b"])
        merged = {**first, **second}
        self.assertTrue(delivery(self.plan, self.targets, merged, accepted=self.pin)["deliverable"])
        self.drive(merged)
        self.assertEqual(self.calls, ["a", "c", "b"])

    def test_reject_missing_pin_foreign_owner_and_changed_assignment(self):
        for options in (dict(accepted=None), dict(worker="unknown"), dict(worker="")):
            with self.assertRaises(ValueError):
                self.drive({}, **options)
        self.steps["c"]["owner"] = "y"
        with self.assertRaises(ValueError):
            self.drive({})
        self.assertFalse(self.calls)

    def test_reject_dependency_or_write_even_on_other_queue(self):
        for change in (dict(after=["a"]), dict(kind="write")):
            self.steps["b"].update(kind="read", after=[])
            self.steps["b"].update(change)
            with self.assertRaises(ValueError):
                self.drive({}, accepted=commitment(self.plan, self.targets))
        self.assertFalse(self.calls)

    def test_resume_only_unstarted_reads(self):
        for state in ("PASS", "FAIL", "BLOCKED", "UNVERIFIED", "NOT_RUN"):
            self.calls.clear()
            self.drive({"a": self.row("a", state)})
            self.assertEqual(self.calls, ["a", "c"] if state == "NOT_RUN" else ["c"])
        self.calls.clear()
        self.drive({"a": dict(self.row("a", "NOT_RUN"), binding="f" * 64)})
        self.assertEqual(self.calls, ["c"])

    def test_busy_owner_holds_whole_queue_before_and_during_progress(self):
        for state in ("RUNNING", "UNCERTAIN"):
            busy = {"c": self.row("c", state)}
            self.drive(dict(busy))
            rows = {}
            self.drive(rows, report=lambda result: rows.update(busy))
            self.assertEqual(rows, busy)
        self.assertFalse(self.calls)

    def test_stop_during_progress(self):
        reports, rows = [], {}
        result = self.drive(rows, report=reports.append, control=lambda: "stop" if reports else "continue")
        self.assertEqual((result["status"], self.calls, rows), ("STOP", [], {}))
