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

    def test_global_stop_blocks_claim_with_and_without_host_context(self):
        from harness.orchestration import HostCheck, HostContext
        context = HostContext('host', 'STANDARD', (
            HostCheck(self.a.scope, 'host', 'STANDARD', 'NORMAL', True, True),))
        for options in ({}, {'host_context': context, 'untouched': ('a',)}):
            with self.subTest(options=options):
                self.assertEqual(plan((self.a,), (), self.empty, stop=True,
                                      **options).reason, 'GLOBAL_STOP')
                with self.assertRaises(ValueError):
                    propose_claim((self.a,), (), self.empty, identity(self.empty),
                                  self.claim, stop=True, **options)

    def test_host_context_elevated_normal_and_standard_only(self):
        from harness.orchestration import HostCheck, HostContext
        a = HostCheck(self.a.scope, 'workstation-b', 'ELEVATED', 'STANDARD_ONLY', True, True)
        b = HostCheck(self.b.scope, 'workstation-b', 'ELEVATED', 'NORMAL', True, True)
        ctx = HostContext('workstation-b', 'ELEVATED', (a, b))
        opts = dict(untouched=('a', 'b', 'c'), host_context=ctx)
        step = plan(self.work, (), self.empty, **opts)
        self.assertEqual(step.task_id, 'b')
        self.assertEqual(dict(step.states)['a'], 'WAITING_CAPABILITY')
        with self.assertRaises(ValueError):
            propose_claim(self.work, (), self.empty, identity(self.empty), self.claim, **opts)
        allowed = replace(a, host_id='workstation-a', token='STANDARD')
        other = HostContext('workstation-a', 'STANDARD', (allowed,))
        self.assertEqual(plan(self.work, (), self.empty, untouched=('a','b','c'),
                              host_context=other).task_id, 'a')

    def test_host_context_requires_exact_current_policy_tools_and_token(self):
        from harness.orchestration import HostCheck, HostContext
        check = HostCheck(self.a.scope, 'host', 'STANDARD', 'NORMAL', True, True)
        for row in (replace(check, policy_allowed=False), replace(check, tools_available=False),
                    replace(check, privilege='ADMIN_REQUIRED'), replace(check, privilege='UNKNOWN'),
                    replace(check, token='UNKNOWN')):
            with self.subTest(row=row):
                ctx = HostContext('host', row.token, (row,))
                step = plan((self.a,), (), self.empty, untouched=('a',), host_context=ctx)
                self.assertEqual((step.task_id, step.reason), (None, 'CAPABILITY_BLOCKED'))
        elevated = replace(check, token='ELEVATED', privilege='ADMIN_REQUIRED')
        self.assertEqual(plan((self.a,), (), self.empty, untouched=('a',),
                              host_context=HostContext('host','ELEVATED',(elevated,))).task_id, 'a')
        self.assertIsNone(plan((self.a,), (), self.empty, untouched=('a',),
                               host_context=HostContext('host','STANDARD')).task_id)

    def test_host_context_rejects_transplanted_stale_and_malformed_checks(self):
        from harness.orchestration import HostCheck, HostContext
        check = HostCheck(self.a.scope, 'host', 'STANDARD', 'NORMAL', True, True)
        for ctx in (HostContext('other','STANDARD',(check,)),
                    HostContext('host','ELEVATED',(check,)),
                    HostContext('host','STANDARD',(check,check)),
                    HostContext('host','STANDARD',(replace(check, policy_allowed=1),)),
                    HostContext('host','STANDARD',(replace(check, scope=replace(self.a.scope, source_sha='b'*40)),))):
            with self.subTest(ctx=ctx), self.assertRaises(ValueError):
                plan((self.a,), (), self.empty, untouched=('a',), host_context=ctx)

    def test_host_context_preserves_attempt_and_dependency_guards(self):
        from harness.orchestration import HostCheck, HostContext
        ctx = HostContext('host','STANDARD',tuple(
            HostCheck(item.scope,'host','STANDARD','NORMAL',True,True) for item in self.work))
        self.assertIsNone(plan(self.work, (), self.empty, host_context=ctx).task_id)
        done = Disposition(self.a.scope, 'VERIFIED', 'git:prior-evidence')
        step = plan(self.work, (done,), self.active, untouched=('b','c'), host_context=ctx)
        self.assertEqual(step.task_id, 'b')
        self.assertEqual(dict(step.states)['c'], 'WAITING_OWNERSHIP')
        self.assertEqual(plan(self.work, (done,), self.empty, untouched=('b','c'),
                              host_context=ctx, stop=True).reason, 'GLOBAL_STOP')
        failed = Disposition(self.a.scope, 'FAILED', 'git:prior-failure')
        step = plan(self.work, (failed,), self.empty, untouched=('b','c'), host_context=ctx)
        self.assertEqual(dict(step.states)['a'], 'FAILED')

    def test_host_context_portable_cli_does_not_restore_old_eligibility(self):
        import hashlib, io, json, sys
        from contextlib import redirect_stdout
        from dataclasses import asdict
        from types import SimpleNamespace
        from unittest.mock import patch
        from harness import ownership as owner
        from harness.orchestration import HostCheck, HostContext
        raw = json.dumps(dict(schema=1,work=[asdict(self.a),asdict(self.b)],outcomes=[],
                              untouched=['a','b'],ownership=asdict(self.empty))).encode()
        args = ['ownership','--snapshot-sha256',hashlib.sha256(raw).hexdigest()]
        def cli(ctx, actual):
            with patch.object(sys,'argv',args+['--host-context',json.dumps(asdict(ctx))]), \
                    patch.object(sys,'stdin',SimpleNamespace(buffer=io.BytesIO(raw))), \
                    patch.object(owner,'_observe_local_token',return_value=actual), redirect_stdout(io.StringIO()) as out:
                rc = owner.main()
            return rc, json.loads(out.getvalue())
        for name, token, task in (('host-a','STANDARD',self.a), ('host-b','ELEVATED',self.b)):
            ctx = HostContext(name,token,(HostCheck(task.scope,name,token,'NORMAL',True,True),))
            rc, report = cli(ctx, token)
            self.assertEqual(rc, 0)
            self.assertEqual((report['task_id'],report['authority'],report['dispatch']),
                             (task.scope.task_id,'UNVERIFIED','NOT_RUN'))
        rc, report = cli(HostContext('host','STANDARD'), 'STANDARD')
        self.assertEqual((rc, report['reason']), (1,'CAPABILITY_BLOCKED'))

    def test_local_token_observer_windows_paths(self):
        import ctypes
        from ctypes import wintypes
        from types import SimpleNamespace
        from unittest.mock import Mock, patch
        from harness.ownership import _observe_local_token
        def scenario(*, thread=False, error=1008, process=True, elevated=0,
                     information=True, valid_size=True):
            def open_thread(_, access, as_self, handle):
                self.assertEqual((access, as_self), (8, True))
                if thread:
                    handle._obj.value = 123
                return thread
            def open_process(_, access, handle):
                self.assertEqual(access, 8)
                if process:
                    handle._obj.value = 456
                return process
            def read_token(handle, field, data, size, returned):
                self.assertEqual((handle.value, field, size), (456, 20, ctypes.sizeof(wintypes.DWORD)))
                data._obj.value = elevated
                returned._obj.value = size if valid_size else 0
                return information
            kernel = SimpleNamespace(GetCurrentThread=Mock(return_value=1),
                                     GetCurrentProcess=Mock(return_value=2), CloseHandle=Mock(return_value=True))
            security = SimpleNamespace(OpenThreadToken=Mock(side_effect=open_thread),
                                       OpenProcessToken=Mock(side_effect=open_process),
                                       GetTokenInformation=Mock(side_effect=read_token))
            with patch('sys.platform', 'win32'), patch.object(ctypes, 'WinDLL', create=True,
                    side_effect=[kernel, security]), patch.object(ctypes, 'get_last_error', create=True, return_value=error):
                result = _observe_local_token()
            if thread:
                security.OpenProcessToken.assert_not_called()
                security.GetTokenInformation.assert_not_called()
                self.assertEqual(kernel.CloseHandle.call_args.args[0].value, 123)
            elif error != 1008:
                security.OpenProcessToken.assert_not_called()
                kernel.CloseHandle.assert_not_called()
            elif process:
                self.assertEqual(kernel.CloseHandle.call_args.args[0].value, 456)
            else:
                security.GetTokenInformation.assert_not_called()
                kernel.CloseHandle.assert_not_called()
            return result
        self.assertEqual(scenario(), 'STANDARD')
        self.assertEqual(scenario(elevated=1), 'ELEVATED')
        self.assertEqual(scenario(thread=True), 'UNKNOWN')
        self.assertEqual(scenario(error=5), 'UNKNOWN')
        self.assertEqual(scenario(process=False), 'UNKNOWN')
        self.assertEqual(scenario(information=False), 'UNKNOWN')
        self.assertEqual(scenario(valid_size=False), 'UNKNOWN')
        self.assertEqual(scenario(elevated=2), 'UNKNOWN')

    def test_selected_dispatch_scope_requires_current_selection(self):
        import hashlib, json
        from dataclasses import asdict, replace
        from unittest.mock import patch
        from harness import ownership as owner
        from harness.orchestration import HostCheck, HostContext
        from harness.policy import Scope

        scope = Scope('selected', 'Demo', 'a' * 40, ('tests/test_demo.py',))
        work = Work(scope, requires=('python',))
        context = HostContext('host', 'STANDARD', (
            HostCheck(scope, 'host', 'STANDARD', 'NORMAL', True, True),))
        raw = json.dumps(dict(schema=1, work=[asdict(work)], outcomes=[],
                              untouched=['selected'], ownership=asdict(Ledger(0)))).encode()
        sha = hashlib.sha256(raw).hexdigest()
        args = dict(requested=scope, host_id='host', host_context=context,
                    capabilities=('python',), stop=False)
        with patch.object(owner, '_observe_local_token', return_value='STANDARD') as observe:
            owner.require_selected_scope(raw, sha, **args)
            self.assertEqual(observe.call_count, 2)
            for updates in (dict(stop=True), dict(stop=0), dict(capabilities=()),
                            dict(host_id='other'), dict(host_context=None),
                            dict(host_context=replace(context, checks=())),
                            dict(requested=replace(scope, source_sha='b' * 40)),
                            dict(requested=replace(scope, paths=('tests/test_other.py',)))):
                with self.subTest(updates=updates), self.assertRaises(ValueError):
                    owner.require_selected_scope(raw, sha, **dict(args, **updates))
            with self.assertRaises(ValueError):
                owner.require_selected_scope(raw, '0' * 64, **args)
        with patch.object(owner, '_observe_local_token', side_effect=('STANDARD', 'ELEVATED')):
            with self.assertRaisesRegex(ValueError, 'HOST_TOKEN_MISMATCH'):
                owner.require_selected_scope(raw, sha, **args)

    def test_linux_token_observer_credentials(self):
        from unittest.mock import patch, mock_open
        from harness.ownership import _observe_local_token

        def observe(uid=1000, gid=1000, groups=(1000,), *, changed=False,
                    mutate=lambda raw: raw, caps=(0, 0, 0, 0)):
            raw = ('Uid:\t' + '\t'.join([str(uid)] * 4) + '\nGid:\t'
                   + '\t'.join([str(gid)] * 4) + '\nGroups:\t'
                   + ' '.join(map(str, groups)) + '\n'
                   + ''.join(f'{key}:\t{value:016x}\n' for key, value in
                             zip(('CapInh', 'CapPrm', 'CapEff', 'CapAmb'), caps))).encode('ascii')
            with patch('sys.platform', 'linux'), \
                    patch('os.getresuid', create=True, side_effect=[(uid,) * 3, (uid + int(changed),) * 3]), \
                    patch('os.getresgid', create=True, return_value=(gid,) * 3), \
                    patch('os.getgroups', create=True, return_value=list(groups)), \
                    patch('builtins.open', mock_open(read_data=mutate(raw))) as reader:
                result = _observe_local_token()
                reader.assert_called_once_with('/proc/thread-self/status', 'rb')
                reader().read.assert_called_once_with(65537)
                return result

        self.assertEqual(observe(), 'STANDARD')
        self.assertEqual(observe(uid=0, gid=0, groups=(), caps=(0, 1, 1, 0)), 'ELEVATED')
        for options in (
                dict(gid=0), dict(groups=(0, 1000)), dict(caps=(0, 1, 1, 0)),
                dict(caps=(0, 0, 1, 0)), dict(caps=(0, 1, 0, 1)), dict(changed=True),
                dict(mutate=lambda raw: raw.replace(b'1000\t1000\t1000\t1000', b'1000\t1001\t1000\t1000', 1)),
                dict(mutate=lambda raw: raw.replace(b'Groups:\t1000', b'Groups:\t1001')),
                dict(mutate=lambda raw: raw.replace(b'CapAmb:', b'Other:')),
                dict(mutate=lambda raw: raw + b'Uid:\t1000\t1000\t1000\t1000\n'),
                dict(mutate=lambda raw: raw.replace(b'CapEff:\t0000000000000000', b'CapEff:\tinvalid')),
                dict(mutate=lambda raw: raw[:-1]), dict(mutate=lambda raw: b'X' * 65537)):
            with self.subTest(options=options):
                self.assertEqual(observe(**options), 'UNKNOWN')
        with patch('sys.platform', 'linux'), patch('builtins.open', side_effect=OSError('fixture')):
            self.assertEqual(_observe_local_token(), 'UNKNOWN')

    def test_local_token_observer_unavailable(self):
        import ctypes
        from unittest.mock import patch
        from harness.ownership import _observe_local_token
        with patch('sys.platform', 'darwin'):
            self.assertEqual(_observe_local_token(), 'UNKNOWN')
        with patch('sys.platform', 'win32'), patch.object(ctypes, 'WinDLL', create=True,
                                                       side_effect=OSError('fixture')):
            self.assertEqual(_observe_local_token(), 'UNKNOWN')

    def test_local_token_gate_matches_only_known_actual_token(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from harness import ownership as owner
        with patch.object(owner, '_observe_local_token', return_value='ELEVATED') as observe:
            self.assertIsNone(owner._local_token_gate(None))
            observe.assert_not_called()
            self.assertIsNone(owner._local_token_gate(SimpleNamespace(token='ELEVATED')))
            self.assertEqual(owner._local_token_gate(SimpleNamespace(token='STANDARD')), 'HOST_TOKEN_MISMATCH')
        with patch.object(owner, '_observe_local_token', return_value='UNKNOWN'):
            self.assertEqual(owner._local_token_gate(SimpleNamespace(token='UNKNOWN')), 'HOST_TOKEN_UNVERIFIED')

    def test_local_token_cli_gate_before_and_after_planning(self):
        import io, json, sys
        from contextlib import redirect_stdout
        from types import SimpleNamespace
        from unittest.mock import patch
        from harness import ownership as owner
        from harness.orchestration import HostContext
        context = HostContext('host', 'STANDARD')
        for extra, dispatch_name in (([], 'resume_plan'),):
            for tokens, calls, reason in ((('UNKNOWN',), 0, 'HOST_TOKEN_UNVERIFIED'),
                                          (('ELEVATED',), 0, 'HOST_TOKEN_MISMATCH'),
                                          (('STANDARD', 'ELEVATED'), 1, 'HOST_TOKEN_MISMATCH'),
                                          (('STANDARD', 'UNKNOWN'), 1, 'HOST_TOKEN_UNVERIFIED')):
                with self.subTest(extra=extra, tokens=tokens), \
                        patch.object(sys,'argv',['ownership','--snapshot-sha256','a'*64,'--host-context','{}']+extra), \
                        patch.object(sys,'stdin',SimpleNamespace(buffer=io.BytesIO(b'fixture'))), \
                        patch.object(owner,'_host_cli',return_value=context), \
                        patch.object(owner,'_observe_local_token',side_effect=tokens), \
                        patch.object(owner,dispatch_name) as dispatch, redirect_stdout(io.StringIO()) as out:
                    self.assertEqual(owner.main(), 2)
                    self.assertEqual(dispatch.call_count, calls)
                    self.assertEqual(json.loads(out.getvalue()),
                                     dict(status='BLOCKED',reason=reason,authority='UNVERIFIED',dispatch='NOT_RUN'))

    def test_host_capabilities_cannot_be_bypassed_by_claim(self):
        a = replace(self.a, requires=('windows_runtime',))
        work = (a, self.b, self.c)
        opts = dict(capabilities=('git_read',), untouched=('a','b','c'))
        self.assertEqual(plan(work, (), self.empty, **opts).task_id, 'b')
        with self.assertRaises(ValueError):
            propose_claim(work, (), self.empty, identity(self.empty), self.claim, **opts)
        with self.assertRaises(ValueError):
            propose_claim(work, (), self.empty, identity(self.empty), self.claim, capabilities=('windows_runtime',))
        claim = propose_claim(work, (), self.empty, identity(self.empty), self.claim,
                              capabilities=('windows_runtime',), untouched=('a','b','c'))
        self.assertEqual(claim, self.active)
        # Availability on another PC cannot transfer or release the existing claim.
        step = plan(work, (), claim, **opts)
        self.assertEqual(step.task_id, 'b')
        self.assertEqual(dict(step.states)['a'], 'WAITING_OWNERSHIP')

    def test_portable_snapshot_on_changed_host(self):
        import json, hashlib
        from dataclasses import asdict
        from harness.ownership import resume_plan
        a = replace(self.a, requires=('windows_runtime',))
        b = replace(self.b, requires=('git_read',))
        record = dict(schema=1, work=[asdict(a),asdict(b),asdict(self.c)], outcomes=[],
                      untouched=['a','b','c'], ownership=asdict(self.empty))
        raw = json.dumps(record,sort_keys=True).encode()
        digest = hashlib.sha256(raw).hexdigest()
        self.assertEqual(resume_plan(raw,digest,capabilities=('git_read',)).task_id,'b')
        self.assertEqual(resume_plan(raw,digest,capabilities=('windows_runtime',)).task_id,'a')
        self.assertEqual(resume_plan(raw,digest,capabilities=()).reason,'CAPABILITY_BLOCKED')
        with self.assertRaises(ValueError):
            resume_plan(raw+b' ',digest,capabilities=('git_read',))
        record['untouched']=['b','c']
        record['ownership']=asdict(self.active)
        raw=json.dumps(record).encode(); digest=hashlib.sha256(raw).hexdigest()
        step=resume_plan(raw,digest,capabilities=('windows_runtime','git_read'))
        self.assertEqual(step.task_id,'b')
        self.assertEqual(dict(step.states)['a'],'UNVERIFIED')
        self.assertEqual(dict(step.states)['c'],'WAITING_DEPENDENCY')

    def test_portable_snapshot_rejects_bad_schema_and_duplicate_fields(self):
        import json, hashlib
        from dataclasses import asdict
        from harness.ownership import resume_plan
        record = dict(schema=1, work=[asdict(self.a)], outcomes=[], untouched=['a'], ownership=asdict(self.empty))
        for invalid in (dict(record, schema=True), dict(record, unexpected='field'),
                        dict(record, work=[dict(asdict(self.a), requires='git_read')]),
                        dict(record, untouched=['missing']), dict(record, ownership=None)):
            raw=json.dumps(invalid).encode()
            with self.subTest(record=invalid), self.assertRaises(ValueError):
                resume_plan(raw,hashlib.sha256(raw).hexdigest(),capabilities=())
        raw=b'{"schema":1,"schema":1}'
        with self.assertRaises(ValueError):
            resume_plan(raw,hashlib.sha256(raw).hexdigest(),capabilities=())

    def test_portable_cli_returns_read_only_state(self):
        import hashlib
        import json
        import sys
        from dataclasses import asdict
        task = replace(self.a, requires=('git_read',))
        raw = json.dumps(dict(schema=1, work=[asdict(task)], outcomes=[], untouched=['a'],
                              ownership=asdict(self.empty))).encode()
        # A parent isolated runner inserts src in sys.path, not PYTHONPATH.
        # Resolve the same checkout explicitly rather than importing an installed copy.
        source = Path(__file__).resolve().parents[1]
        args = [sys.executable, '-E', '-s', '-B', '-m', 'harness.ownership',
                '--snapshot-sha256', hashlib.sha256(raw).hexdigest()]
        for extra, expected, reason in (([],1,'CAPABILITY_BLOCKED'), (['--capability','git_read'],0,'READY'),
                                         (['--capability','git_read','--stop'],1,'GLOBAL_STOP')):
            r = subprocess.run(args+extra, cwd=source, input=raw, capture_output=True, timeout=15)
            self.assertEqual(r.returncode,expected,r.stderr)
            self.assertTrue(r.stdout, r.stderr)
            report = json.loads(r.stdout)
            self.assertEqual((report['reason'],report['authority'],report['dispatch']), (reason,'UNVERIFIED','NOT_RUN'))
        r = subprocess.run(args, cwd=source, input=raw+b' ', capture_output=True, timeout=15)
        self.assertEqual(r.returncode,2)
        self.assertEqual(json.loads(r.stdout)['reason'],'PORTABLE_PLAN_INVALID')


class FeedbackTests(unittest.TestCase):
    def setUp(self):
        from harness import ownership as owner
        self.owner = owner
        self.source = (11, 22)
        self.candidate = 'a'*40
        self.base = Work(Scope('base', 'Example_Core', self.candidate, ('src/base.py',)), requires=('windows',))
        self.review_scope = Scope('review', 'Example_Core', self.candidate, ('src/review.py',))
        self.ledger = Ledger(0)
        self.current = ((10, 'a'*64), (11, 'b'*64))

    def select(self, **changes):
        args = dict(source=self.source, current=self.current, reviews=(), review_scope=self.review_scope,
                    capabilities=('git_read',), untouched=('base',))
        args.update(changes)
        ledger = args.pop('ledger', self.ledger)
        work = args.pop('work', (self.base,))
        outcomes = args.pop('outcomes', ())
        expected = args.pop('expected', identity(ledger))
        return self.owner.plan_feedback(work, outcomes, ledger, expected, **args)

    def review(self, comment_id=10, revision='a'*64, decision='REWORK', task_id='fix', candidate=None):
        return self.owner.FeedbackReview(comment_id, revision, decision, candidate or self.candidate, task_id, 'git:review')

    def test_pagination_same_timestamp_and_edited_body(self):
        rows = [dict(id=n, body=str(n), updated_at='same') for n in (10, 11, 12, 13)]
        calls = []
        def page(n, size):
            calls.append(n)
            return rows[(n-1)*size:n*size]
        first = self.owner.collect_feedback(page, page_size=2)
        self.assertEqual(calls, [1, 2, 3]*2)
        rows[1]['body'] = 'edited at same timestamp'
        second = self.owner.collect_feedback(page, page_size=2)
        self.assertEqual([n for n, rev in second if dict(first)[n] != rev], [11])
        self.assertEqual(self.owner.collect_feedback(page, page_size=2), second)

    def test_incomplete_duplicate_and_drifting_pages_fail(self):
        from unittest.mock import Mock
        row = dict(id=1, body='one')
        for fn in (lambda n, size: [row], lambda n, size: None,
                   lambda n, size: [dict(id=True, body='one')]):
            with self.assertRaises(ValueError):
                self.owner.collect_feedback(fn, page_size=1, max_pages=3)
        changed = Mock(side_effect=[[row], [dict(id=1, body='two')]])
        with self.assertRaises(ValueError):
            self.owner.collect_feedback(changed, page_size=2)
        with self.assertRaises(OSError):
            self.owner.collect_feedback(Mock(side_effect=OSError('offline')))

    def test_new_review_automatically_selected_without_mutation_proposal(self):
        first = self.select()
        self.assertEqual(first.pending, (10, 11))
        self.assertEqual(first.continuation.task_id, first.review_task)
        self.assertFalse(first.review_current)
        self.assertEqual(len(first.work), 2)
        resumed = self.select(work=first.work, untouched=('base', first.review_task))
        self.assertEqual(resumed.work, first.work)
        self.assertEqual(resumed.review_task, first.review_task)
        self.assertEqual(resumed.continuation.task_id, first.review_task)
        unknown = self.select(work=first.work, untouched=('base',))
        self.assertIsNone(unknown.continuation.task_id)

    def test_review_state_restore_and_changed_candidate(self):
        import hashlib
        fix = Work(Scope('fix', 'Example_Core', self.candidate, ('src/fix.py',)), requires=('git_read',))
        rows = (self.review(), self.review(11, 'b'*64, 'CONSOLIDATE'))
        raw = self.owner.feedback_state_bytes(self.source, rows)
        digest = hashlib.sha256(raw).hexdigest()
        restored = self.owner.restore_feedback_state(raw, digest, self.source)
        self.assertEqual(restored, rows)
        with self.assertRaises(ValueError):
            self.owner.restore_feedback_state(raw, digest, (11, 23))
        with self.assertRaises(ValueError):
            self.owner.restore_feedback_state(raw+b' ', digest, self.source)
        next_step = self.select(reviews=restored, proposals=(fix, fix), untouched=('base', 'fix'))
        self.assertTrue(next_step.review_current)
        self.assertEqual(next_step.work.count(fix), 1)
        self.assertEqual(next_step.continuation.task_id, 'fix')
        stale = self.select(work=next_step.work, reviews=restored,
                            review_scope=replace(self.review_scope, source_sha='b'*40), untouched=('base', 'fix'))
        self.assertFalse(stale.review_current)
        self.assertEqual(stale.stale_tasks, ('fix',))
        self.assertNotEqual(stale.continuation.task_id, 'fix')

    def test_changed_linked_request_blocks_dependent_integration(self):
        fix = Work(Scope('fix', 'Example_Core', self.candidate, ('src/fix.py',)))
        merge = Work(Scope('merge', 'Example_Core', self.candidate, ('src/merge.py',)), ('fix',))
        rows = (self.review(), self.review(11, 'b'*64, 'CONSOLIDATE'))
        result = self.select(work=(self.base, fix, merge), outcomes=(Disposition(fix.scope, 'VERIFIED', 'git:old'),),
                             reviews=rows, current=((10, 'c'*64), (11, 'b'*64)), untouched=('base', 'merge'))
        self.assertEqual(result.pending, (10,))
        self.assertEqual(result.stale_tasks, ('fix',))
        self.assertEqual(dict(result.continuation.states)['fix'], 'UNVERIFIED')
        self.assertNotEqual(result.continuation.task_id, 'merge')
        self.assertEqual(result.continuation.task_id, result.review_task)

    def test_offline_and_deleted_feedback_do_not_erase_prior_state(self):
        rows = (self.review(),)
        local = Work(Scope('independent', 'Example_Core', self.candidate, ('src/other.py',)))
        missing = self.select(reviews=rows, current=(), work=(local,), untouched=('independent',))
        self.assertEqual(missing.missing, (10,))
        self.assertFalse(missing.review_current)
        self.assertEqual(missing.continuation.task_id, 'independent')
        offline = self.select(reviews=rows, current=None, work=(local,), untouched=('independent',))
        self.assertFalse(offline.intake_current)
        self.assertFalse(offline.review_current)
        self.assertIsNone(offline.review_task)
        self.assertEqual(offline.continuation.task_id, 'independent')

    def test_ownership_and_unreviewed_proposal_fail_closed(self):
        occupied = Claim(self.review_scope, 'executor', 'attempt', 1)
        active = Ledger(1, (occupied,))
        result = self.select(ledger=active)
        self.assertEqual(dict(result.continuation.states)[result.review_task], 'WAITING_OWNERSHIP')
        with self.assertRaises(ValueError):
            self.select(ledger=active, expected=identity(self.ledger))
        fix = Work(Scope('fix', 'Example_Core', self.candidate, ('src/fix.py',)))
        with self.assertRaises(ValueError):
            self.select(proposals=(fix,), untouched=('base','fix'))
        reviewed = self.select(reviews=(self.review(),), proposals=(fix,))
        self.assertEqual(dict(reviewed.continuation.states)['fix'], 'UNVERIFIED')

    def test_git_snapshot_can_resume_in_new_checkout(self):
        import hashlib
        raw = self.owner.feedback_state_bytes(self.source, (self.review(),))
        digest = hashlib.sha256(raw).hexdigest()
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            repo = root / 'repo'
            repo.mkdir()
            def git(cwd, *args, data=None):
                return subprocess.run(['git', *args], cwd=cwd, input=data, capture_output=True, check=True, timeout=10).stdout
            git(repo, 'init', '--bare', '--template=')
            blob = git(repo, 'hash-object', '-w', '--stdin', data=raw).decode().strip()
            git(repo, 'update-ref', 'refs/feedback-fixture/state', blob, '0'*40)
            # An independent Git reader restores the pinned bytes, not a local spool.
            remote = git(root, '--git-dir='+str(repo), 'cat-file', 'blob', blob)
            rows = self.owner.restore_feedback_state(remote, digest, self.source)
            self.assertEqual(rows, (self.review(),))
            self.assertEqual(self.select(reviews=rows).pending, (11,))


class FeedbackCheckpointTests(unittest.TestCase):
    def setUp(self):
        import hashlib
        from harness import ownership as owner
        from types import ModuleType
        self.owner = owner
        self.source = (11, 22)
        self.sha = 'a'*40
        self.commit = 'b'*40
        self.canonical_base = 'd'*40
        self.main = self.canonical_base
        self.scope = Scope('review', 'Example_Core', self.sha, ('src/review.py',))
        self.base = Work(Scope('base', 'Example_Core', self.sha, ('src/base.py',)), requires=('windows',))
        self.fix = Work(Scope('fix', 'Example_Core', self.sha, ('src/fix.py',)), requires=('git_read',))
        self.work = (self.base, self.fix)
        self.ledger = Ledger(0)
        self.rows = [dict(id=10, body='reviewed feedback')]
        rev = hashlib.sha256(self.rows[0]['body'].encode()).hexdigest()
        self.reviews = (owner.FeedbackReview(10, rev, 'REWORK', self.sha, 'fix', 'git:review'),)
        self.raw = owner.feedback_checkpoint_bytes(self.source, self.scope, self.canonical_base, self.reviews, self.work, ())
        self.digest = hashlib.sha256(self.raw).hexdigest()

    def test_checkpoint_roundtrip_rejects_old_lease_and_eligibility(self):
        import hashlib
        import json
        from dataclasses import asdict
        state = self.owner.restore_feedback_checkpoint(self.raw, self.digest, self.source)
        self.assertEqual((state.work, state.reviews, state.review_scope), (self.work, self.reviews, self.scope))
        with self.assertRaises(ValueError):
            self.owner.restore_feedback_checkpoint(self.raw, self.digest, (11, 23))
        for field, value in (('untouched', ['fix']), ('ownership', asdict(Ledger(1, (Claim(self.fix.scope, 'x', 'y', 1),))))):
            invalid = json.loads(self.raw)
            invalid['plan'][field] = value
            encoded = self.owner._canonical_bytes(invalid)
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.owner.restore_feedback_checkpoint(encoded, hashlib.sha256(encoded).hexdigest(), self.source)
        with self.assertRaises(ValueError):
            self.owner.restore_feedback_checkpoint(self.raw+b' ', self.digest, self.source)

    def test_verified_old_reviews_compact_without_dropping_unknown_or_claimed(self):
        old = tuple(Work(Scope('feedback-review-old-'+str(i), 'Example_Core', self.sha, ('src/old.py',)),
                         requires=('git_read',)) for i in range(63))
        outcomes = tuple(Disposition(item.scope, 'VERIFIED', 'git:review') for item in old)
        opts = dict(source=self.source, current=((10, 'c'*64),), reviews=(), review_scope=self.scope,
                    capabilities=('git_read',), untouched=('base',))
        step = self.owner.plan_feedback((self.base,)+old, outcomes, self.ledger, identity(self.ledger), **opts)
        self.assertEqual(len(step.work), 2)
        self.assertEqual(step.continuation.task_id, step.review_task)
        active = Ledger(1, (Claim(old[0].scope, 'other', 'attempt', 1),))
        # A claim overlaps these old scopes; never compact them simply for capacity.
        held = self.owner.plan_feedback((self.base,)+old, outcomes[:-1], active, identity(active), **opts)
        self.assertEqual(len(held.work), 64)
        self.assertIn(old[-1], held.work)
        self.assertIsNone(held.continuation.task_id)
        dependent = replace(self.base, depends_on=(old[0].scope.task_id,))
        linked = self.owner.plan_feedback((dependent, old[0]), outcomes[:1], self.ledger, identity(self.ledger), **opts)
        self.assertIn(old[0], linked.work)

    def test_empty_feedback_checkpoint_is_idle_not_verified(self):
        raw = self.owner.feedback_checkpoint_bytes(self.source, self.scope, self.canonical_base, (), (), ())
        import hashlib
        restored = self.owner.restore_feedback_checkpoint(raw, hashlib.sha256(raw).hexdigest(), self.source)
        self.assertEqual(restored.work, ())
        opts = dict(source=self.source, reviews=(), review_scope=self.scope)
        idle = self.owner.plan_feedback((), (), self.ledger, identity(self.ledger), current=(), **opts)
        self.assertEqual(idle.continuation.reason, 'REVIEW_IDLE')
        offline = self.owner.plan_feedback((), (), self.ledger, identity(self.ledger), current=None, **opts)
        self.assertEqual(offline.continuation.reason, 'BLOCKED_REMAINDER')
        self.assertFalse(offline.review_current)


class FeedbackBoundaryTests(unittest.TestCase):
    def setUp(self):
        from harness import ownership as owner
        self.owner = owner
        self.source = (11, 22)
        self.sha = 'a'*40
        self.scope = Scope('review', 'Example_Core', self.sha, ('src/review.py',))
        self.fix = Work(Scope('fix', 'Example_Core', self.sha, ('src/fix.py',)))
        self.other = Work(Scope('other', 'Example_Core', self.sha, ('src/other.py',)))
        self.empty = Ledger(0)
        self.active = Ledger(1, (Claim(self.fix.scope, 'executor', 'attempt', 1),))
        self.review = owner.FeedbackReview(10, 'b'*64, 'REWORK', self.sha, 'fix', 'git:review')

    def select(self, work=(), outcomes=(), ledger=None, **changes):
        ledger = self.empty if ledger is None else ledger
        opts = dict(source=self.source, current=(), reviews=(), review_scope=self.scope,
                    capabilities=('git_read',), untouched=())
        opts.update(changes)
        return self.owner.plan_feedback(work, outcomes, ledger, identity(ledger), **opts)

    def test_empty_plan_preserves_relevant_claim_and_stop(self):
        result = self.select(ledger=self.active)
        self.assertEqual(result.continuation.reason, 'OWNERSHIP_RECONCILIATION_REQUIRED')
        self.assertIsNone(result.continuation.task_id)
        self.assertEqual(self.active.claims[0].scope, self.fix.scope)
        self.assertEqual(self.select(ledger=self.active, stop=True).continuation.reason, 'GLOBAL_STOP')
        unrelated = Ledger(1, (replace(self.active.claims[0], scope=replace(self.fix.scope, target='Other_Core')),))
        self.assertEqual(self.select(ledger=unrelated).continuation.reason, 'REVIEW_IDLE')
        self.assertEqual(self.select().continuation.reason, 'REVIEW_IDLE')

    def test_completed_plan_with_unrepresented_claim_is_not_complete(self):
        done = Disposition(self.other.scope, 'VERIFIED', 'git:done')
        self.assertEqual(self.select((self.other,), (done,), self.active).continuation.reason,
                         'OWNERSHIP_RECONCILIATION_REQUIRED')
        self.assertEqual(self.select((self.other,), (), self.active, untouched=('other',)).continuation.task_id, 'other')
        self.assertEqual(self.select((self.other,), (done,)).continuation.reason, 'ALL_VERIFIED')

    def test_empty_plan_validates_fresh_capabilities_and_stop(self):
        for changes in (dict(capabilities=None), dict(capabilities=['git_read']),
                        dict(capabilities=('git_read', 'git_read')), dict(capabilities=('bad/name',)),
                        dict(stop=1), dict(stop='false')):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                self.select(**changes)

    def test_feedback_task_case_alias_cannot_bypass_revalidation(self):
        alias = replace(self.fix, scope=replace(self.fix.scope, task_id='FIX'))
        for current in (None, ((10, 'b'*64),), ((10, 'c'*64),)):
            with self.subTest(current=current), self.assertRaises(ValueError):
                self.select((alias,), current=current, reviews=(self.review,), untouched=('FIX',))
        conflicting = replace(self.review, comment_id=11, task_id='FIX')
        with self.assertRaises(ValueError):
            self.select((self.fix,), current=((10, 'b'*64), (11, 'b'*64)), reviews=(self.review, conflicting))
        result = self.select((self.fix,), current=((10, 'c'*64),), reviews=(self.review,), untouched=('fix',))
        self.assertEqual(result.stale_tasks, ('fix',))
        self.assertNotEqual(result.continuation.task_id, 'fix')

    def test_missing_accepted_work_schedules_review_not_implementation(self):
        opts = dict(current=((10, 'b'*64),), reviews=(self.review,))
        result = self.select(**opts)
        self.assertEqual(result.stale_tasks, ('fix',))
        self.assertFalse(result.review_current)
        self.assertIsNotNone(result.review_task)
        self.assertEqual(result.continuation.task_id, result.review_task)
        self.assertNotIn(self.fix, result.work)
        repeated = self.select(result.work, untouched=(result.review_task,), **opts)
        self.assertEqual(repeated.review_task, result.review_task)
        self.assertEqual(repeated.work, result.work)
        restored = self.select(proposals=(self.fix,), **opts)
        self.assertTrue(restored.review_current)
        self.assertEqual(dict(restored.continuation.states)['fix'], 'UNVERIFIED')
        self.assertIsNone(restored.continuation.task_id)
        self.assertEqual(self.select(proposals=(self.fix,), untouched=('fix',), **opts).continuation.task_id, 'fix')


class RemoteFeedbackTests(unittest.TestCase):
    def setUp(self):
        import hashlib
        from harness import ownership as owner
        self.owner = owner
        self.source = (11, 22)
        self.sha = 'a'*40
        self.commit = 'b'*40
        self.base_sha = 'd'*40
        self.scope = Scope('review', 'Example_Core', self.sha, ('src/review.py',))
        self.independent = Work(Scope('independent', 'Example_Core', self.sha, ('src/local.py',)))
        self.fix = Work(Scope('fix', 'Example_Core', self.sha, ('src/fix.py',)), requires=('git_read',))
        self.ledger = Ledger(0)
        self.rows = [dict(id=10, body='reviewed feedback')]
        rev = hashlib.sha256(self.rows[0]['body'].encode()).hexdigest()
        self.reviews = (owner.FeedbackReview(10, rev, 'REWORK', self.sha, 'fix', 'git:review'),)
        self.raw = owner.feedback_checkpoint_bytes(self.source, self.scope, self.base_sha, self.reviews,
                                                   (self.fix, self.independent), ())
        self.digest = hashlib.sha256(self.raw).hexdigest()
        self.state = {'main': self.raw, self.commit: self.raw}
        self.head = self.sha
        self.main = self.base_sha
        self.private = True
        self.permission = True
        self.calls = []
        self.params = dict(repository='example/Private', repository_id=11, issue_number=1, issue_id=22,
                           target_repository='example/Example_Core', target_repository_id=33,
                           target_branch='maintenance/core', state_commit=self.commit, state_sha256=self.digest,
                           capabilities=('git_read',), untouched=('fix','independent'))

    def get(self, endpoint):
        import base64, hashlib
        self.calls.append(endpoint)
        if endpoint == 'repos/example/Private':
            return dict(id=11, full_name='example/Private', default_branch='main', private=self.private,
                        permissions={'pull': self.permission})
        if endpoint == 'repos/example/Example_Core':
            return dict(id=33, full_name='example/Example_Core', default_branch='main', permissions={'pull':True})
        if endpoint.startswith('repos/example/Private/contents/records/33/feedback-checkpoint.json?ref='):
            data = self.state[endpoint.split('?ref=')[1]]
            return dict(type='file', path='records/33/feedback-checkpoint.json', encoding='base64', size=len(data),
                        content=base64.encodebytes(data).decode(), sha=hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest())
        if endpoint == 'repos/example/Example_Core/git/ref/heads/maintenance/core':
            return dict(ref='refs/heads/maintenance/core', object=dict(type='commit', sha=self.head))
        if endpoint == 'repos/example/Example_Core/git/ref/heads/main':
            return dict(ref='refs/heads/main', object=dict(type='commit', sha=self.main))
        if endpoint == 'repos/example/Private/issues/1':
            return dict(id=22, number=1, state='open', comments=len(self.rows))
        if endpoint.startswith('repos/example/Private/issues/1/comments?'):
            return self.rows
        raise AssertionError(endpoint)

    def resume(self, get=None, **changes):
        ledger = changes.pop('ledger', self.ledger)
        expected = changes.pop('expected', identity(ledger))
        return self.owner.resume_feedback_checkpoint(self.get if get is None else get, ledger, expected,
                                                     **dict(self.params, **changes))

    def test_remote_checkpoint_selects_only_with_fresh_observations(self):
        self.assertEqual(self.resume().continuation.task_id, 'fix')
        self.assertEqual(self.resume(capabilities=()).continuation.task_id, 'independent')
        self.assertEqual(self.resume(untouched=()).continuation.reason, 'BLOCKED_REMAINDER')
        self.assertEqual(self.resume(stop=True).continuation.reason, 'GLOBAL_STOP')
        held = Ledger(1,(Claim(self.fix.scope,'worker','attempt',1),))
        self.assertEqual(self.resume(ledger=held).continuation.task_id, 'independent')
        with self.assertRaises(ValueError):
            self.resume(ledger=held, expected=identity(self.ledger))

    def test_live_edit_and_offline_preserve_independent_work(self):
        self.rows[0]['body'] = 'changed'
        result = self.resume()
        self.assertEqual(result.pending,(10,))
        self.assertEqual(result.stale_tasks,('fix',))
        self.assertNotEqual(result.continuation.task_id,'fix')
        def offline(endpoint):
            if '/issues/' in endpoint: raise OSError('unavailable')
            return self.get(endpoint)
        result = self.resume(offline)
        self.assertFalse(result.intake_current)
        self.assertEqual(result.continuation.task_id,'independent')

    def test_stale_checkpoint_and_target_drift_fail_closed(self):
        self.state['main'] = b'different'
        with self.assertRaises(ValueError): self.resume()
        self.state['main'] = self.raw
        self.head = 'f'*40
        with self.assertRaises(ValueError): self.resume()
        self.head = self.sha; self.main = 'f'*40
        with self.assertRaises(ValueError): self.resume()
        self.main = self.base_sha
        with self.assertRaises(ValueError): self.resume(state_sha256='f'*64)
        with self.assertRaises(ValueError): self.resume(target_repository_id=34)

    def test_checkpoint_and_target_rechecked_after_intake(self):
        def moved(endpoint):
            value = self.get(endpoint)
            if '/issues/1/comments?' in endpoint:
                self.state['main'] = b'changed'
            return value
        with self.assertRaises(ValueError): self.resume(moved)
        self.state['main'] = self.raw
        def drift(endpoint):
            value = self.get(endpoint)
            if '/issues/1/comments?' in endpoint:
                self.head = 'f'*40
            return value
        with self.assertRaises(ValueError): self.resume(drift)

    def test_private_identity_permission_and_content_binding(self):
        self.private = False
        with self.assertRaises(ValueError): self.resume()
        self.private = True; self.permission = False
        with self.assertRaises(ValueError): self.resume()
        self.permission = True
        for change in ({'sha':'f'*40},{'path':'other'}, {'size':1},{'encoding':'none'}, {'content':'@@@'}):
            def invalid(endpoint):
                value = self.get(endpoint)
                return dict(value,**change) if '/contents/' in endpoint else value
            with self.subTest(change=change), self.assertRaises(ValueError): self.resume(invalid)

    def test_remote_reader_uses_only_declared_read_endpoints(self):
        result = self.resume()
        self.assertEqual(result.continuation.task_id,'fix')
        self.assertEqual(self.calls.count('repos/example/Private/contents/records/33/feedback-checkpoint.json?ref=main'),2)
        self.assertEqual(self.calls.count('repos/example/Example_Core/git/ref/heads/main'),2)
        self.assertEqual(self.calls.count('repos/example/Private/issues/1/comments?per_page=10&page=1'),2)
        self.assertTrue(all(s.startswith(('repos/example/Private','repos/example/Example_Core')) for s in self.calls))
        self.assertFalse(hasattr(result,'authority'))


