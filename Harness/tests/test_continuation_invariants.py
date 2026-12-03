"""Dependency-free regression checks for complete continuation reporting."""
from itertools import combinations, product
import unittest

from harness import orchestration as orch
from harness.policy import Scope


class ContinuationInvariantTests(unittest.TestCase):
    def test_empty_plan_never_reports_all_verified(self):
        with self.assertRaises(ValueError):
            orch.continue_work(())
        # Keep legacy non-dispatch planning behavior.
        self.assertIsNone(orch.ready(()))

    def test_host_change_defers_only_unavailable_work(self):
        win = orch.Work(Scope('windows', 'Example_App', 'a'*40, ('tests/win.py',)), requires=('windows_runtime',))
        review = orch.Work(Scope('review', 'Example_App', 'a'*40, ('README.md',)), requires=('git_read',))
        after = orch.Work(Scope('after', 'Example_App', 'a'*40, ('src/app.py',)), ('windows',), ('git_read',))
        tasks = (win, review, after)
        first = orch.continue_work(tasks, capabilities=('git_read',), untouched=('windows', 'review', 'after'))
        self.assertEqual(first.task_id, 'review')
        self.assertEqual(dict(first.states), {'windows':'WAITING_CAPABILITY', 'review':'READY', 'after':'WAITING_DEPENDENCY'})
        self.assertEqual(orch.ready(tasks, capabilities=('git_read',)), 'review')
        done = (orch.Disposition(review.scope, 'VERIFIED', 'fixture:review'),)
        second = orch.continue_work(tasks, done, capabilities=('windows_runtime', 'git_read'), untouched=('windows','after'))
        self.assertEqual(second.task_id, 'windows')
        self.assertEqual(dict(second.states)['review'], 'VERIFIED')

    def test_missing_or_uncertain_record_is_not_untouched(self):
        task = orch.Work(Scope('a', 'Example_App', 'a'*40, ('README.md',)), requires=('git_read',))
        for kw in ({}, {'untouched': ()}):
            step = orch.continue_work((task,), capabilities=('git_read',), **kw)
            self.assertIsNone(step.task_id)
            self.assertEqual(dict(step.states)['a'], 'UNVERIFIED')
        for state in ('DEFERRED','BLOCKED','FAILED','OWNER_WAIT','UNVERIFIED'):
            outcome = orch.Disposition(task.scope, state, 'fixture:prior')
            self.assertIsNone(orch.continue_work((task,), (outcome,), capabilities=('git_read',), untouched=()).task_id)
            with self.assertRaises(ValueError):
                orch.continue_work((task,), (outcome,), capabilities=('git_read',), untouched=('a',))

    def test_capability_and_untouched_validation(self):
        task = orch.Work(Scope('a', 'Example_App', 'a'*40, ('README.md',)), requires=('git_read',))
        for capabilities in (None, ['git_read'], ('git_read','git_read'), (True,), ('bad/name',)):
            with self.subTest(capabilities=capabilities), self.assertRaises(ValueError):
                orch.continue_work((task,), capabilities=capabilities, untouched=('a',))
        for untouched in (['a'], ('a','a'), ('other',), (False,)):
            with self.subTest(untouched=untouched), self.assertRaises(ValueError):
                orch.continue_work((task,), capabilities=('git_read',), untouched=untouched)
        for requires in (None, ('bad/name',), ('git_read','git_read'), ['git_read']):
            with self.subTest(requires=requires), self.assertRaises(ValueError):
                orch.continue_work((orch.Work(task.scope, requires=requires),), untouched=('a',))

    def test_global_stop_and_capability_only_block(self):
        task = orch.Work(Scope('a', 'Example_App', 'a'*40, ('README.md',)), requires=('git_read',))
        step = orch.continue_work((task,), untouched=('a',))
        self.assertEqual((step.task_id,step.reason), (None,'CAPABILITY_BLOCKED'))
        step = orch.continue_work((task,), capabilities=('git_read',), untouched=('a',), stop=True)
        self.assertEqual((step.task_id,step.reason), (None,'GLOBAL_STOP'))

    def test_generated_dependency_and_disposition_invariants(self):
        # Every ordered three-node DAG, every disposition combination, and
        # both stop states. No random seed or third-party dependency required.
        ids = ('a', 'b', 'c')
        edges = tuple(combinations(ids, 2))
        statuses = (None, 'VERIFIED', 'DEFERRED', 'BLOCKED', 'FAILED',
                    'OWNER_WAIT', 'UNVERIFIED')
        for mask in product((False, True), repeat=len(edges)):
            deps = {name: tuple(a for (a, b), enabled in zip(edges, mask)
                                if enabled and b == name) for name in ids}
            work = tuple(orch.Work(Scope(name, 'Example_Core', 'a'*40,
                                         ('README.md',)), deps[name]) for name in ids)
            for observed in product(statuses, repeat=len(ids)):
                done = {name for name, state in zip(ids, observed) if state == 'VERIFIED'}
                outcomes = tuple(orch.Disposition(task.scope, state, 'fixture:'+task.scope.task_id)
                                 for task, state in zip(work, observed) if state is not None)
                if any(not set(deps[name]) <= done for name in done):
                    with self.assertRaises(ValueError):
                        orch.continue_work(work, outcomes)
                    continue
                eligible = tuple(name for name, state in zip(ids, observed)
                                 if state is None and set(deps[name]) <= done)
                waiting = tuple(name for name, state in zip(ids, observed)
                                if state is None and not set(deps[name]) <= done)
                for stop in (False, True):
                    result = orch.continue_work(work, outcomes, stop=stop)
                    expected_states = tuple((name, state if state is not None else
                                             ('WAITING_DEPENDENCY' if name in waiting else
                                              'GLOBAL_STOP' if stop else 'READY'))
                                            for name, state in zip(ids, observed))
                    expected_reason = ('GLOBAL_STOP' if stop else 'READY' if eligible else
                                       'ALL_VERIFIED' if len(done) == len(ids) else 'BLOCKED_REMAINDER')
                    self.assertEqual(result.task_id, None if stop or not eligible else eligible[0])
                    self.assertEqual(result.reason, expected_reason)
                    self.assertEqual(result.waiting, waiting)
                    self.assertEqual(result.states, expected_states)


if __name__ == '__main__':
    unittest.main()
