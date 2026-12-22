"""Duration hints can only reorder eligible reads within the host's limits."""
import json
from pathlib import Path
import subprocess
import sys
import unittest

from Agent_Harness.delivery import commitment
from Tools.Tests import test_sessions


class SessionOrderTests(unittest.TestCase):
    def setUp(self):
        self.host = test_sessions.SessionTests()
        self.host.setUp()

    def test_stable_known_slots_before_capacity_limit(self):
        host = self.host
        host.add("c")
        host.add("d")
        hints = {"d": 10, "c": 10, "a": 1}
        self.assertEqual(host.batch(capacity=4, duration_ms=hints), ["c", "b", "d", "a"])
        self.assertEqual(host.batch(duration_ms=hints), ["c", "b"])
        self.assertEqual(host.batch(capacity=1, duration_ms=hints), ["a"])
        self.assertEqual(host.batch(duration_ms=None), ["a", "b"])

    def test_owners_dependencies_and_write_grants_precede_ranking(self):
        host = self.host
        host.add("later", owner="a")
        host.add("dependent", after=["b"])
        for key in ("x", "y", "z"):
            host.add(key, kind="write")
        hints = {"a": 1, "b": 5, "later": 99, "dependent": 100}
        self.assertEqual(host.batch(capacity=4, duration_ms=hints, writes=["z", "y"]),
                         ["b", "a", "y", "z"])

    def test_unsettled_worker_leaves_one_parallel_slot(self):
        host = self.host
        host.add("c")
        host.add("d", owner="a")
        host.drive(max_calls=1, dispatch=lambda t: ("UNCERTAIN", "check launch"))
        hints = {"a": 100, "d": 99, "b": 2, "c": 9}
        self.assertEqual(host.batch(duration_ms=hints), ["c"])
        self.assertEqual(host.rows["a"]["state"], "UNCERTAIN")

    def test_dispatch_uses_snapshot_and_honors_budget_across_refill(self):
        host = self.host
        for key in ("b", "c"):
            host.add(key, after=["a"])
        hints = {"b": 1, "c": 5}

        def dispatch(task):
            hints["b"] = 10
            return host.observe(task)

        result = host.drive(duration_ms=hints, dispatch=dispatch, max_calls=2)
        self.assertEqual((result["calls_used"], host.calls), (2, ["a", "c"]))
        self.assertFalse(result["deliverable"])
        self.assertTrue(host.drive(duration_ms=hints)["deliverable"])
        self.assertEqual(host.calls, ["a", "c", "b"])

    def test_invalid_hints_stop_and_zero_budget_never_reserve(self):
        host = self.host
        host.add("publish", kind="write")
        for hints in ([], {"A": 1}, {"publish": 1}, {"a": 0}, {"a": -1},
                      {"a": True}, {"a": 1.5}, {"a": "1"}):
            with self.subTest(hints=hints), self.assertRaises(ValueError):
                host.drive(duration_ms=hints, writes=["publish"])
        valid = {"a": 1, "b": 3}
        self.assertEqual(host.drive(duration_ms=valid, control=lambda: "stop")["status"], "STOP")
        self.assertEqual(host.drive(duration_ms=valid, max_calls=0)["calls_used"], 0)
        self.assertEqual((host.calls, host.rows), ([], {}))

    def test_cli_repeated_hints_require_sessions_and_unique_step_ids(self):
        host = self.host
        request = dict(plan=host.plan, targets=host.targets, receipts={}, control="continue")
        pin = commitment(host.plan, host.targets)

        def call(*args):
            return subprocess.run([sys.executable, "-B", "Tools/core.py", "delivery",
                                   "--accepted", pin, *args], input=json.dumps(request),
                                  cwd=Path(__file__).resolve().parents[2],
                                  capture_output=True, text=True, timeout=30)

        first = ("--duration-ms", "a", "2")
        result = call("--sessions", "2", *first, "--duration-ms", "b", "10")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual([t["id"] for t in json.loads(result.stdout)["sessions"]], ["b", "a"])
        self.assertEqual(call(*first).returncode, 2)
        for key, value in (("a", "3"), ("unknown", "4"), ("b", "0"), ("b", "1.5")):
            with self.subTest(key=key, value=value):
                self.assertEqual(call("--sessions", "2", *first, "--duration-ms", key, value).returncode, 2)
