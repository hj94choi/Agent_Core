"""Queue rotation for independent reads before owner commitments."""
from copy import deepcopy
import unittest

from Agent_Harness.delivery import read_queues, read_window


class ReadWindowTests(unittest.TestCase):
    def test_first_is_unchanged_and_two_rounds_balance_whole_queues(self):
        costs = dict(a=10, b=7, c=5)
        workers = ["lead", "peer"]
        baseline = read_queues(costs, workers=workers)
        self.assertEqual(read_window(costs, workers=workers, rounds=1), [baseline])
        window = read_window(costs, workers=workers, rounds=2)
        self.assertEqual(window, [baseline, {"lead": ["b", "c"], "peer": ["a"]}])
        self.assertEqual([sum(costs[k] for r in window for k in r[w]) for w in workers], [22, 22])

    def test_cumulative_load_and_ties_use_caller_order(self):
        workers = ["z", "x", "a"]
        costs = dict(long=10, medium=8, short=3)
        before = deepcopy((workers, costs))
        window = read_window(costs, workers=workers, rounds=4)
        self.assertEqual([list(r) for r in window], [workers] * 4)
        # Round two leaves z and a tied at 13, below x at 16.
        self.assertEqual([next(w for w in r if "long" in r[w]) for r in window],
                         ["z", "a", "z", "x"])
        for r in window:
            self.assertCountEqual([k for queue in r.values() for k in queue], costs.keys())
        self.assertEqual(window, read_window(costs, workers=workers, rounds=4))
        self.assertEqual((workers, costs), before)

    def test_equal_costs_keep_queues_stable_without_aliasing(self):
        costs = dict.fromkeys("abc", 5)
        window = read_window(costs, workers=("z", "x", "y"), rounds=3)
        expected = {"z": ["a"], "x": ["b"], "y": ["c"]}
        self.assertEqual(window, [expected] * 3)
        window[1]["z"].clear()
        self.assertEqual([window[0], window[2]], [expected, expected])

    def test_unused_workers_stay_idle(self):
        self.assertEqual(read_window({"one": 1}, workers=["lead", "idle"], rounds=2),
                         [{"lead": ["one"]}, {"lead": ["one"]}])

    def test_invalid_window_or_queue_inputs(self):
        for rounds in (0, -1, 5, True, 1.5, None, "2"):
            with self.subTest(rounds=rounds), self.assertRaises(ValueError):
                read_window({"a": 1}, workers=["lead"], rounds=rounds)
        for costs, workers in (({}, ["lead"]), ({"a": 0}, ["lead"]), ({"a": 1}, ["x", "x"])):
            with self.assertRaises(ValueError):
                read_window(costs, workers=workers, rounds=2)
