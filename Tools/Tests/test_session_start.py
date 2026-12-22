"""Compare equivalent read workloads with launch delay and warm worker reuse."""
from copy import deepcopy
import unittest

from Agent_Harness.delivery import choose_read_schedule, read_queues


class SessionStartTests(unittest.TestCase):
    def setUp(self):
        self.workers = ["x", "y"]
        self.offsets = {"x": 0, "y": 3}
        self.costs = {1: dict(a=7, b=4, c=3), 2: dict(a=10, b=7, c=5)}

    def choose(self, **changes):
        options = dict(workers=self.workers, start_offsets_ms=self.offsets)
        return choose_read_schedule(self.costs, **{**options, **changes})

    def test_irregular_offsets_and_ties_use_worker_order(self):
        costs = dict(a=10, b=7, c=5, d=4)
        offsets = dict(z=13, y=3, x=0)
        queues = read_queues(costs, workers=["x", "y", "z"], start_offsets_ms=offsets)
        self.assertEqual(queues, {"x": ["a", "c"], "y": ["b", "d"]})
        self.assertEqual(offsets, {"x": 0, "y": 3, "z": 13})
        self.assertEqual(read_queues(costs, workers=self.workers, start_offsets_ms=self.offsets),
                         read_queues(costs, workers=self.workers, start_gap_ms=3))

    def test_reject_mixed_or_malformed_offsets(self):
        for offsets in ([], {}, dict(x=0), dict(x=0, y=3, z=4), dict(x=0, y=-1),
                        dict(x=0, y=0.5), dict(x=0, y=True)):
            with self.subTest(offsets=offsets), self.assertRaises(ValueError):
                read_queues(self.costs[1], workers=self.workers, start_offsets_ms=offsets)
        with self.assertRaises(ValueError):
            read_queues(self.costs[1], workers=self.workers, start_offsets_ms=self.offsets,
                        start_gap_ms=1)

    def test_reuse_pays_startup_once_without_changing_inputs(self):
        inputs = self.workers, self.offsets, self.costs
        before = deepcopy(inputs)
        single = self.choose()
        self.assertEqual((single["count"], single["estimated_ms"]), (1, 14))
        repeated = self.choose(rounds=3)
        self.assertEqual((repeated["count"], repeated["estimated_ms"]), (2, 15 + 2 * 12))
        self.assertEqual(repeated["first"], {"x": ["a", "c"], "y": ["b"]})
        self.assertEqual(repeated["repeat"], {"x": ["a"], "y": ["b", "c"]})
        self.assertEqual(inputs, before)

    def test_margin_requires_strict_saving_and_ties_prefer_fewer(self):
        self.assertEqual(self.choose(rounds=3, min_saving_ms=3)["count"], 1)
        self.assertEqual(self.choose(rounds=3, min_saving_ms=2)["count"], 2)
        self.costs[1]["a"] = 8
        self.assertEqual(self.choose()["count"], 1)

    def test_worker_unused_in_first_round_cannot_be_assumed_warm(self):
        self.costs[2] = dict(a=2, b=2, c=2)
        result = self.choose(rounds=5, start_offsets_ms=dict(x=0, y=7))
        self.assertEqual((result["count"], result["estimated_ms"]), (1, 70))

    def test_later_group_can_clear_margin_after_small_gain(self):
        costs = {n: dict.fromkeys("abc", ms) for n, ms in [(1, 4), (2, 5), (3, 6)]}
        result = choose_read_schedule(costs, workers=["x", "y", "z"],
                                      start_offsets_ms=dict(x=0, y=0, z=0), min_saving_ms=5)
        self.assertEqual((result["count"], result["estimated_ms"]), (3, 6))

    def test_contention_can_make_third_worker_slower(self):
        costs = {n: dict.fromkeys("abcdef", ms) for n, ms in [(1, 4), (2, 5), (3, 9)]}
        options = dict(workers=["x", "y", "z"], start_offsets_ms=dict(x=0, y=1, z=2))
        result = choose_read_schedule(costs, **options)
        self.assertEqual((result["count"], result["estimated_ms"]), (2, 16))
        self.assertEqual(set(result["first"]), {"x", "y"})
        costs[3] = dict.fromkeys("abcdef", 4)
        result = choose_read_schedule(costs, **options)
        self.assertEqual((result["count"], result["estimated_ms"]), (3, 10))

    def test_reject_incomparable_control_inputs(self):
        a, b = self.costs.values()
        for costs in (None, [], {}, {1: a}, {2: b}, {True: a, 2: b}, {1: a, 2: b, 3: b},
                      {1: a, 2: dict(a=1, b=1, d=1)}, {1: a, 2: dict(b, c=True)},
                      {1: a, 2: dict(b, c=0)}, {1: a, 2: dict(b, c=1.5)}):
            with self.subTest(costs=costs), self.assertRaises(ValueError):
                choose_read_schedule(costs, workers=self.workers, start_offsets_ms=self.offsets)

    def test_reject_invalid_controls(self):
        for key, values in (
            ("workers", ["xy", [], ["x", "x"]]),
            ("rounds", [0, -1, True, 1.5]),
            ("min_saving_ms", [-1, True, 0.5]),
            ("start_offsets_ms", [None, dict(x=1, y=2), dict(x=0, y=False), dict(x=0)]),
        ):
            for value in values:
                with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                    self.choose(**{key: value})
        with self.assertRaises(ValueError):
            choose_read_schedule({1: {"a": 1}, 2: {"a": 1}, 3: {"a": 1}},
                                 workers=["x", "y", "z"], start_offsets_ms=dict(x=0, y=3, z=2))
