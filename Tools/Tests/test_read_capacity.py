"""Capacity recommendations from matched read measurements."""
from copy import deepcopy
import json
import unittest

from Agent_Harness.read_capacity import choose_read_capacity


class ReadCapacityTests(unittest.TestCase):
    def test_one_worker_and_json_report(self):
        result = choose_read_capacity({"a": {1: 8}, "b": {1: 12}}, capacity=1,
                                      minimum_efficiency_pct=100)
        self.assertEqual(json.loads(json.dumps(result)), dict(count=1, details=[
            dict(count=1, total_us=20, efficiency_bp=10000, meets_floor=True,
                 compared_to=1, saving_us=0, wins=0)]))

    def test_compare_with_current_choice_and_keep_fewer_on_tie(self):
        blocks = {"a": {1: 120, 2: 70, 3: 75, 4: 70}, "b": {4: 80, 3: 85, 2: 80, 1: 150}}
        original = deepcopy(blocks)
        result = choose_read_capacity(blocks, capacity=4)
        self.assertEqual(blocks, original)
        self.assertEqual(result["count"], 2)
        self.assertEqual([r["compared_to"] for r in result["details"]], [1, 1, 2, 2])
        self.assertEqual([r["saving_us"] for r in result["details"]], [0, 120, -10, 0])
        self.assertEqual(result["details"][1]["efficiency_bp"], 9000)

    def test_aggregate_floor_exact_and_one_microsecond_below(self):
        n = 2 ** 60
        for extra, choice in ((0, 3), (1, 1)):
            blocks = {"a": {1: 25*n, 2: 16*n, 3: 10*n},
                      "b": {1: 29*n, 2: 16*n, 3: 10*n + extra}}
            result = choose_read_capacity(blocks, capacity=3, minimum_efficiency_pct=90)
            self.assertEqual(result["count"], choice)
            self.assertEqual(result["details"][2]["efficiency_bp"], 9000 - extra)
            self.assertIs(result["details"][2]["meets_floor"], extra == 0)

    def test_one_outlier_or_half_wins_cannot_force_more_workers(self):
        for keys in ("ab", "abc"):
            blocks = dict.fromkeys(keys, {1: 100, 2: 96})
            blocks["a"] = {1: 100, 2: 10}
            result = choose_read_capacity(blocks, capacity=2, min_saving_us=4)
            self.assertEqual(result["count"], 1)
            self.assertEqual(result["details"][1]["wins"], 1)

    def test_majority_still_needs_mean_saving_above_margin(self):
        for last, choice in ((104, 1), (103, 1), (102, 2)):
            blocks = {"a": {1: 100, 2: 91}, "b": {1: 100, 2: 91}, "c": {1: 100, 2: last}}
            result = choose_read_capacity(blocks, capacity=2, min_saving_us=5)
            self.assertEqual(result["details"][1]["wins"], 2)
            self.assertEqual(result["count"], choice)

    def test_invalid_controls_or_block_ids(self):
        row = {1: 12, 2: 6}
        for key, values in (("capacity", [True, 0, 5, 2.0, None]),
                            ("minimum_efficiency_pct", [True, -1, 101, 90.0, "90"]),
                            ("min_saving_us", [False, -1, 1.0, None])):
            for value in values:
                with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                    choose_read_capacity(dict.fromkeys("ab", row), **{"capacity": 2, key: value})
        for blocks in (None, [], {}, {"a": row}, {"": row, "a": row}, {"a": row, 2: row},
                       {"a": row, " b": row}):
            with self.subTest(blocks=blocks), self.assertRaises(ValueError):
                choose_read_capacity(blocks, capacity=2)

    def test_reject_partial_extra_or_invalid_timings(self):
        for row in (None, [1, 2], {1: 8}, {1: 8, 2: 4, 3: 3}, {1: 8, 3: 4}, {True: 8, 2: 4},
                    {1: 8, 2.0: 4}, {1: 8, "2": 4}, {1: True, 2: 4}, {1: 8, 2: 4.0},
                    {1: 0, 2: 1}, {1: 8, 2: -1}, {1: 8, 2: "4"}):
            with self.subTest(row=row), self.assertRaises(ValueError):
                choose_read_capacity({"a": {1: 8, 2: 4}, "b": row}, capacity=2)
