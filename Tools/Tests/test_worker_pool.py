"""Simulated process masks only. These tests never change host settings."""
import unittest

from Agent_Harness.worker_pool import shared_worker_pool


class WorkerPoolTests(unittest.TestCase):
    def setUp(self):
        self.cores = [(0, 1), [5, 4], (2, 3), [6], [7]]
        self.original = frozenset({2, 3, 4, 6, 7, 9})
        self.mask = set(self.original)
        self.writes = []

    def apply(self, mask):
        self.assertIsInstance(mask, frozenset)
        self.writes.append(mask)
        self.mask.clear()
        self.mask.update(mask)

    def pool(self, **options):
        args = dict(cores=self.cores, workers=2, current=lambda: self.mask, apply=self.apply)
        return shared_worker_pool(**{**args, **options})

    def test_shared_pool_respects_preference_allowed_siblings_and_reserved_cores(self):
        for count, expected in ((2, {4, 2}), (3, {4, 2, 6}), (4, {4, 2, 6, 7})):
            with self.pool(workers=count) as pool:
                self.assertIsInstance(pool, frozenset)
                self.assertEqual(pool, expected)
                self.assertEqual(self.mask, expected)
            self.assertEqual(self.mask, self.original)
            self.assertEqual(self.writes[-2:], [expected, self.original])

    def test_already_matching_mask_requires_no_write(self):
        with self.pool(current=lambda: frozenset({4, 3})) as pool:
            self.assertEqual(pool, {4, 3})
        self.assertFalse(self.writes)

    def test_reject_invalid_inputs_before_changes(self):
        for value in (True, 1, 5, 2.0, "3", None):
            with self.subTest(workers=value), self.assertRaises(ValueError), self.pool(workers=value):
                self.fail("Invalid worker count accepted")
        for groups in (None, [], {2, 4}, [2, 4], [(2,), (4,), []], [[2, 2], [4]],
                       [[2], [4], [2]], [[2], [4], [True]], [[2], [-1]], [[2], [4.0]]):
            with self.subTest(cores=groups), self.assertRaises(ValueError), self.pool(cores=groups):
                self.fail("Invalid topology accepted")
        for mask in (None, [], [2, 4], set(), {True, 2, 4}, {2, -1}, {2, 4.0}, {2, 3, 9}):
            with self.subTest(mask=mask), self.assertRaises(ValueError), self.pool(current=lambda: mask):
                self.fail("Invalid mask or insufficient eligible cores")
        for kwargs in (dict(current=None), dict(apply=None)):
            with self.assertRaises(ValueError), self.pool(**kwargs):
                self.fail("Missing callback accepted")
        self.assertFalse(self.writes)

    def test_body_interruption_restores_original(self):
        with self.assertRaises(KeyboardInterrupt), self.pool():
            raise KeyboardInterrupt
        self.assertEqual(self.mask, self.original)
        self.assertEqual(self.writes, [{2, 4}, self.original])

    def test_partial_setter_failure_restores_before_propagating(self):
        def partial(mask):
            self.apply(mask)
            if mask != self.original:
                raise OSError("partial change")

        with self.assertRaisesRegex(OSError, "partial change"), self.pool(apply=partial):
            self.fail("Body entered despite setter failure")
        self.assertEqual(self.mask, self.original)
        self.assertEqual(self.writes, [{2, 4}, self.original])

    def test_wrong_readback_prevents_entry_and_restores(self):
        def wrong(mask):
            self.apply(mask if mask == self.original else frozenset({2}))

        with self.assertRaisesRegex(RuntimeError, "selected pool"), self.pool(apply=wrong):
            self.fail("Body entered despite mismatched mask")
        self.assertEqual(self.mask, self.original)

    def test_failed_restore_is_observable(self):
        def ignore_restore(mask):
            if mask != self.original:
                self.apply(mask)

        with self.assertRaisesRegex(RuntimeError, "restoration"), self.pool(apply=ignore_restore):
            self.assertEqual(self.mask, {2, 4})
