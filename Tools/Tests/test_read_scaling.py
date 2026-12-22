"""Compare read throughput and efficiency on matching blocks."""
import json
import unittest

from Agent_Harness.delivery import compare_read_scaling


class ReadScalingTests(unittest.TestCase):
    def test_weighted_totals_and_block_ids_not_position(self):
        before = {"x": (120, 80), "y": [240, 120]}
        after = {"y": [216, 90], "x": (108, 60)}
        result = compare_read_scaling(before, after, workers=3)
        self.assertEqual(json.loads(json.dumps(result, allow_nan=False)), dict(
            base_efficiency=0.6, candidate_efficiency=0.72, efficiency_delta_pp=12,
            serial_saving_pct=10, parallel_saving_pct=25, paired_efficiency_wins=2, improved=True))

    def test_slower_serial_baseline_cannot_buy_an_efficiency_gain(self):
        before = dict.fromkeys("xy", (100, 60))
        after = dict.fromkeys("xy", (110, 54))
        result = compare_read_scaling(before, after, workers=2)
        self.assertGreater(result["efficiency_delta_pp"], 0)
        self.assertEqual((result["serial_saving_pct"], result["parallel_saving_pct"]), (-10, 10))
        self.assertFalse(result["improved"])

    def test_serial_gain_outpaces_parallel_gain_or_ties_it(self):
        before = dict.fromkeys("xy", (100, 50))
        for serial, delta in ((80, -50 / 9), (90, 0)):
            after = dict.fromkeys("xy", (serial, 45))
            result = compare_read_scaling(before, after, workers=4)
            self.assertAlmostEqual(result["efficiency_delta_pp"], delta)
            self.assertEqual(result["paired_efficiency_wins"], 0)
            self.assertFalse(result["improved"])

    def test_one_outlier_or_half_the_blocks_is_insufficient(self):
        for count in (2, 3):
            before = {str(i): (100, 50) for i in range(count)}
            after = dict.fromkeys(before, (100, 55))
            after["0"] = (100, 30)
            result = compare_read_scaling(before, after, workers=3)
            self.assertGreater(result["efficiency_delta_pp"], 0)
            self.assertEqual(result["paired_efficiency_wins"], 1)
            self.assertFalse(result["improved"])

    def test_integer_decision_when_float_display_ties(self):
        n = 2 ** 60
        before = dict.fromkeys("xy", (2 * n, n))
        after = dict.fromkeys("xy", (2 * n, n - 1))
        result = compare_read_scaling(before, after, workers=2)
        self.assertEqual(result["base_efficiency"], result["candidate_efficiency"])
        self.assertGreater(result["efficiency_delta_pp"], 0)
        self.assertTrue(result["improved"])

    def test_majority_still_requires_aggregate_improvement(self):
        before = dict.fromkeys("abc", (100, 50))
        for last, improved in ((51, True), (60, False), (61, False)):
            after = {"a": (100, 45), "b": (100, 45), "c": (100, last)}
            result = compare_read_scaling(before, after, workers=3)
            self.assertEqual(result["paired_efficiency_wins"], 2)
            self.assertIs(result["improved"], improved)

    def test_reject_unmatched_blocks_and_invalid_controls(self):
        valid = dict.fromkeys("ab", (2, 1))
        for n in (True, 1, 5, 2.0, "3", None):
            with self.subTest(workers=n), self.assertRaises(ValueError):
                compare_read_scaling(valid, valid, workers=n)
        for ids in ([], ["a"], ["a", ""], ["a", " b"], ["a", "b "], ["a", 2]):
            blocks = dict.fromkeys(ids, (2, 1))
            with self.subTest(ids=ids), self.assertRaises(ValueError):
                compare_read_scaling(blocks, blocks, workers=2)
        for bad in (None, [], dict.fromkeys("ac", (2, 1))):
            with self.assertRaises(ValueError):
                compare_read_scaling(valid, bad, workers=2)

    def test_reject_invalid_pairs_on_either_side(self):
        valid = dict.fromkeys("ab", (2, 1))
        for pair in (None, "12", {1, 2}, [1], [1, 2, 3], (0, 1), (2, -1),
                     (True, 1), (2, False), (2.0, 1), (2, "1")):
            bad = dict(valid, b=pair)
            for left, right in ((valid, bad), (bad, valid)):
                with self.subTest(pair=pair), self.assertRaises(ValueError):
                    compare_read_scaling(left, right, workers=2)
