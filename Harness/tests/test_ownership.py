from dataclasses import replace
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from harness.orchestration import Disposition, Work
from harness.ownership import Claim, Ledger, check_scope, identity, plan, propose_claim, propose_release, snapshot_bytes
from harness.policy import Scope


class OwnershipTests(unittest.TestCase):
    def setUp(self):
        self.a = Work(Scope('a', 'Example_Core', 'a'*40, ('src/a.py',)))
        self.b = Work(Scope('b', 'Example_Core', 'a'*40, ('src/b.py',)))
        self.c = Work(Scope('c', 'Example_App', 'b'*40, ('src/a.py',)), ('a',))
        self.claim = Claim(self.a.scope, 'executor-a', 'attempt-a', 1)
        self.empty = Ledger(0)
        self.work = (self.a, self.b, self.c)
        self.active = propose_claim(self.work, (), self.empty, identity(self.empty), self.claim)

    def test_same_file_duplicate_and_parent_conflicts(self):
        for scope in (replace(self.b.scope, paths=('SRC/A.PY',)),
                      replace(self.b.scope, paths=('src',)),
                      replace(self.b.scope, source_sha='c'*40),
                      replace(self.b.scope, task_id='A', target='Example_App')):
            with self.subTest(scope=scope):
                step = plan((Work(scope),), (), self.active)
                self.assertEqual((step.task_id, step.reason), (None, 'OWNERSHIP_BLOCKED'))
                with self.assertRaises(ValueError):
                    propose_claim((Work(scope),), (), self.active, identity(self.active), Claim(scope, 'b', 'b', 2))

    def test_independent_continuation_and_dependencies(self):
        result = plan(self.work, (), self.active)
        self.assertEqual(result.task_id, 'b')
        self.assertEqual(dict(result.states), {'a':'WAITING_OWNERSHIP', 'b':'READY', 'c':'WAITING_DEPENDENCY'})
        self.assertEqual(plan(self.work, (), self.active, stop=True).reason, 'GLOBAL_STOP')
        second = propose_claim(self.work, (), self.active, identity(self.active), Claim(self.b.scope, 'b', 'b', 2))
        self.assertEqual(plan(self.work, (), second).reason, 'OWNERSHIP_BLOCKED')

    def test_claim_proposal_preserves_stop(self):
        claim = Claim(self.b.scope, 'b', 'b', 2)
        self.assertEqual(plan(self.work, (), self.active, stop=True).reason, 'GLOBAL_STOP')
        with self.assertRaisesRegex(ValueError, 'ownership claim not ready'):
            propose_claim(self.work, (), self.active, identity(self.active), claim, stop=True)
        self.assertEqual(propose_claim(self.work, (), self.active, identity(self.active), claim).claims[-1], claim)

    def test_capability_and_untouched_claim_selection(self):
        from itertools import product
        work = (replace(self.a, requires=('python',)), self.b)
        counts = [0, 0, 0, 0]
        for capabilities, untouched, occupied, stop in product(
                ((), ('python',)), ((), ('a',), ('b',), ('a', 'b')),
                (None, 'a', 'b'), (False, True)):
            prior = () if occupied is None else (Claim(next(w.scope for w in work if w.scope.task_id == occupied), 'prior', 'prior', 1),)
            ledger = Ledger(len(prior), prior)
            eligible = [w.scope.task_id for w in work if not stop and w.scope.task_id in untouched
                        and w.scope.task_id != occupied and set(w.requires) <= set(capabilities)]
            kw = dict(stop=stop, capabilities=capabilities, untouched=untouched)
            with self.subTest(capabilities=capabilities, untouched=untouched, occupied=occupied, stop=stop):
                self.assertEqual(plan(work, (), ledger, **kw).task_id, eligible[0] if eligible else None)
                counts[0] += 1
                for item in work:
                    claim = Claim(item.scope, 'worker', 'next', ledger.generation + 1)
                    counts[1] += 1
                    if item.scope.task_id in eligible:
                        self.assertEqual(propose_claim(work, (), ledger, identity(ledger), claim, **kw).claims[-1], claim)
                        counts[2] += 1
                    else:
                        with self.assertRaisesRegex(ValueError, 'ownership claim not ready'):
                            propose_claim(work, (), ledger, identity(ledger), claim, **kw)
                        counts[3] += 1
        self.assertEqual(counts, [48, 96, 12, 84])

    def test_portable_claim_keeps_uncertainty_and_unreleased_dependencies(self):
        work = (self.a, replace(self.c, requires=('git_read',)), self.b)
        done = (Disposition(self.a.scope, 'VERIFIED', 'fixture'),)
        kw = dict(capabilities=('git_read',), untouched=('b', 'c'))
        result = plan(work, done, self.active, **kw)
        self.assertEqual(result.task_id, 'b')
        self.assertEqual(dict(result.states)['c'], 'WAITING_OWNERSHIP')
        with self.assertRaisesRegex(ValueError, 'ownership claim not ready'):
            propose_claim(work, done, self.active, identity(self.active), Claim(self.c.scope, 'c', 'c', 2), **kw)
        with self.assertRaisesRegex(ValueError, 'ownership claim not ready'):
            propose_claim(work, (), self.active, identity(self.active), Claim(self.b.scope, 'b', 'b', 2), capabilities=('git_read',))
        with self.assertRaises(ValueError):
            propose_claim(work, done, self.active, identity(self.active), Claim(self.b.scope, 'b', 'b', 2), untouched=('a', 'b'))

    def test_invalid_and_stale_scope_fails_closed(self):
        with self.assertRaises(ValueError):
            propose_claim(self.work, (), self.active, identity(self.empty), Claim(self.b.scope, 'b', 'b', 2))
        for bad in (Ledger(True), Ledger(1, (self.claim, self.claim)),
                    Ledger(1, (replace(self.claim, scope=replace(self.a.scope, target='RESTRICTED_PROJECT')),)),
                    Ledger(1, (replace(self.claim, scope=replace(self.a.scope, paths=('src/a.py', 'SRC/A.PY'))),))):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                identity(bad)
        self.assertTrue(check_scope(self.active, identity(self.active), self.claim, self.a.scope))
        self.assertFalse(check_scope(self.active, identity(self.active), self.claim, self.b.scope))
        self.assertFalse(check_scope(self.active, identity(self.active), replace(self.claim, executor='other'), self.a.scope))
        self.assertFalse(check_scope(self.active, identity(self.active), self.claim, replace(self.a.scope, paths=('src',))))

    def test_release_requires_exact_verified_disposition(self):
        for status in ('FAILED', 'BLOCKED', 'UNVERIFIED', 'DEFERRED', 'OWNER_WAIT'):
            with self.assertRaises(ValueError):
                propose_release(self.active, identity(self.active), self.claim, Disposition(self.a.scope, status, 'fixture'))
        for outcome in (Disposition(self.b.scope, 'VERIFIED', 'fixture'), Disposition(self.a.scope, 'VERIFIED', '')):
            with self.assertRaises(ValueError):
                propose_release(self.active, identity(self.active), self.claim, outcome)
        done = Disposition(self.a.scope, 'VERIFIED', 'fixture')
        released = propose_release(self.active, identity(self.active), self.claim, done)
        self.assertEqual(released.claims, ())
        self.assertNotEqual(identity(released), identity(self.empty))
        self.assertEqual(plan((self.a, self.c), (done,), released).task_id, 'c')
        with self.assertRaises(ValueError):
            propose_release(released, identity(self.active), self.claim, done)

    def test_old_claim_cannot_be_reused_and_unreleased_claim_blocks_completion(self):
        done = Disposition(self.a.scope, 'VERIFIED', 'fixture')
        self.assertEqual(plan((self.a,), (done,), self.active).reason, 'OWNERSHIP_RECONCILIATION_REQUIRED')
        released = propose_release(self.active, identity(self.active), self.claim, done)
        self.assertEqual(plan((self.a,), (done,), released).reason, 'ALL_VERIFIED')
        with self.assertRaises(ValueError):
            propose_claim((self.a,), (), released, identity(released), self.claim)
        new_claim = replace(self.claim, generation=3)
        renewed = propose_claim((self.a,), (), released, identity(released), new_claim)
        self.assertFalse(check_scope(renewed, identity(renewed), self.claim, self.a.scope))
        self.assertTrue(check_scope(renewed, identity(renewed), new_claim, self.a.scope))

    def test_disposable_git_compare_and_swap_rejects_stale_reservation(self):
        # Local transport feasibility only: never touch a user or remote ref.
        with tempfile.TemporaryDirectory(prefix='ownership-fixture-') as folder:
            root = Path(folder).resolve()
            env = {k:v for k,v in os.environ.items() if not k.upper().startswith('GIT_')}
            env.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull)
            def git(*args, data=None, check=True):
                return subprocess.run(['git', *args], cwd=root, env=env, input=data,
                                      capture_output=True, check=check, timeout=60)
            git('init', '--bare', '--template=')
            ref = 'refs/ownership-fixture/ledger'
            def blob(ledger):
                return git('hash-object', '-w', '--stdin', data=snapshot_bytes(ledger)).stdout.decode().strip()
            first = blob(self.empty)
            git('update-ref', ref, first, '0'*40)
            other = Claim(self.a.scope, 'executor-b', 'attempt-b', 1)
            rival = propose_claim(self.work, (), self.empty, identity(self.empty), other)
            winner = blob(self.active)
            git('update-ref', ref, winner, first)
            rejected = git('update-ref', ref, blob(rival), first, check=False)
            self.assertNotEqual(rejected.returncode, 0)
            self.assertEqual(git('rev-parse', ref).stdout.decode().strip(), winner)
            self.assertEqual(git('cat-file', 'blob', winner).stdout, snapshot_bytes(self.active))
            self.assertEqual(plan(self.work, (), self.active).task_id, 'b')

    def test_verified_predecessor_with_unreleased_claim_blocks_dependent(self):
        done = Disposition(self.a.scope, 'VERIFIED', 'fixture')
        work = (self.a, self.c, self.b)
        result = plan(work, (done,), self.active)
        self.assertEqual(result.task_id, 'b')
        self.assertEqual(dict(result.states)['c'], 'WAITING_OWNERSHIP')
        with self.assertRaises(ValueError):
            propose_claim(work, (done,), self.active, identity(self.active), Claim(self.c.scope, 'c', 'c', 2))
        self.assertEqual(plan((self.a, self.c), (done,), self.active).reason, 'OWNERSHIP_BLOCKED')
        released = propose_release(self.active, identity(self.active), self.claim, done)
        self.assertEqual(plan(work, (done,), released).task_id, 'c')
        self.assertEqual(plan(work, (done,), self.active, stop=True).reason, 'GLOBAL_STOP')

    def test_unreconciled_predecessor_blocks_transitive_dependency(self):
        d = Work(Scope('d', 'Example_Worker', 'd'*40, ('src/d.py',)), ('c',))
        work = (d, self.c, self.a, self.b)
        outcomes = (Disposition(self.a.scope, 'VERIFIED', 'fixture-a'),
                    Disposition(self.c.scope, 'VERIFIED', 'fixture-c'))
        self.assertEqual(plan(work, outcomes, self.active).task_id, 'b')
        self.assertEqual(dict(plan(work, outcomes, self.active).states)['d'], 'WAITING_OWNERSHIP')
        with self.assertRaises(ValueError):
            propose_claim(work, outcomes, self.active, identity(self.active), Claim(d.scope, 'd', 'd', 2))
        released = propose_release(self.active, identity(self.active), self.claim, outcomes[0])
        self.assertEqual(plan(work, outcomes, released).task_id, 'd')
