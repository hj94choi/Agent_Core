"""Queue rotation for independent reads before owner commitments."""
from copy import deepcopy
import unittest

from Agent_Harness.delivery import read_queues, read_window
from Agent_Harness.read_capacity import read_batches


class ReadBatchTests(unittest.TestCase):
    def test_carry_finish_times_without_repaying_start_delay(self):
        batches = {"first": {"x": 8}, "next": {"x": 4, "y": 3}, "last": {"z": 1}}
        offsets = {"a": 0, "b": 5}
        original = deepcopy((batches, offsets))
        # At 8 and 5 the second worker takes x, the first takes y.
        # At 11 and 9 the second worker is again available first.
        self.assertEqual(read_batches(batches, workers=["a", "b"], start_offsets_ms=offsets),
                         {"a": {"first": ["x"], "next": ["y"]},
                          "b": {"next": ["x"], "last": ["z"]}})
        self.assertEqual((batches, offsets), original)

    def test_preserve_batch_identity_and_skip_idle_workers(self):
        batches = {str(i): {"x": 1} for i in range(4)}
        result = read_batches(batches, workers=("b", "a", "idle"),
                              start_offsets_ms={"idle": 100, "a": 0, "b": 0})
        self.assertEqual(list(result), ["b", "a"])
        self.assertEqual(result, {"b": {"0": ["x"], "2": ["x"]},
                                  "a": {"1": ["x"], "3": ["x"]}})
        result["b"]["0"].clear()
        self.assertEqual(result["b"]["2"], ["x"])

    def test_keep_pairwise_refinement_and_cover_each_read_once(self):
        costs = dict(zip("abcdef", (8, 5, 4, 3, 2, 2)))
        workers = ["a", "b", "c"]
        result = read_batches({"suite": costs}, workers=workers,
                              start_offsets_ms=dict.fromkeys(workers, 0))
        queues = [result[w]["suite"] for w in workers]
        self.assertCountEqual([item for queue in queues for item in queue], costs.keys())
        self.assertEqual([sum(costs[item] for item in q) for q in queues], [8, 8, 8])

    def test_reject_invalid_inputs_including_a_later_batch(self):
        good = {"one": {"x": 1}}
        for batches in (None, {}, [], {" ": {"x": 1}}, {**good, "bad": {"x": True}},
                        {**good, "bad": {}}, {str(i): {"x": 1} for i in range(5)}):
            with self.subTest(batches=batches), self.assertRaises(ValueError):
                read_batches(batches, workers=["a"], start_offsets_ms={"a": 0})
        for offsets in (None, {}, {"a": -1}, {"a": 1.0}, {"a": 0, "b": 1}):
            with self.subTest(offsets=offsets), self.assertRaises(ValueError):
                read_batches(good, workers=["a"], start_offsets_ms=offsets)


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
