"""Balance independent read windows before pinning ownership."""
from copy import deepcopy
from itertools import chain
import unittest

from Agent_Harness.delivery import read_window
from Agent_Harness.read_capacity import balance_read_window


class BalanceWindowTests(unittest.TestCase):
    def setUp(self):
        self.items = {f"{key}{i}": cost for key, cost in (("long", 22), ("short", 14))
                      for i in range(3)}
        self.costs = {"one": {key: 16 if key.startswith("long") else 10 for key in self.items},
                      "two": self.items.copy(), "three": self.items.copy()}

    def plan(self, costs):
        return balance_read_window(self.items, workers=list(self.costs), rounds=2, worker_ms=costs)

    def test_uneven_workers_and_read_identity(self):
        original = deepcopy(self.costs)
        first = read_window(self.items, workers=list(self.costs), rounds=2)
        refined = self.plan(self.costs)
        self.assertEqual(self.costs, original)
        self.assertEqual(self.plan(self.costs), refined)
        for before, after in zip(first, refined):
            self.assertCountEqual(chain.from_iterable(after.values()), self.items.keys())
            self.assertEqual({w: len(q) for w, q in before.items()},
                             {w: len(q) for w, q in after.items()})

        def peak(window):
            return max(sum(self.costs[w][key] for batch in window for key in batch[w])
                       for w in self.costs)

        self.assertEqual((peak(first), peak(refined)), (72, 64))

    def test_ties_preserve_queues_and_idle_workers(self):
        self.assertEqual(self.plan(dict.fromkeys(self.costs, self.items)),
                         read_window(self.items, workers=list(self.costs), rounds=2))
        small = {"a": 12}
        self.assertEqual(balance_read_window(small, workers=["x", "y"], rounds=1,
                                             worker_ms={"x": small, "y": small}),
                         [{"x": ["a"]}])

    def test_reject_unmatched_or_invalid_timings(self):
        for row in (None, {}, {**self.items, "other": 8},
                    *({**self.items, "long1": x} for x in [True, 0, -1, 1.5, "1"])):
            with self.subTest(row=row), self.assertRaises(ValueError):
                self.plan({**self.costs, "two": row})
        for obs in (None, {"one": self.items}, {**self.costs, "extra": self.items}):
            with self.assertRaises(ValueError):
                self.plan(obs)
