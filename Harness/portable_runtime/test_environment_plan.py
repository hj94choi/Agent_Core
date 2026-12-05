import sys
import unittest
from unittest.mock import patch
from dataclasses import replace
from environment_plan import Candidate, Runtime, current_runtime, plan

P, L, I, J = (c * 64 for c in 'abcd')
R = Runtime('cpython', (3, 14, 2), 'cp314-win_amd64', 'win-amd64', 64)
S = Runtime('cpython', (3, 15, 0), 'cp315-win_amd64', 'win-amd64', 64)
V = Candidate('prepared', 'host-a', R, P, L, I, 'PREPARED')
B = Candidate('base', 'host-a', S, state='BASE')


class EnvironmentPlanTests(unittest.TestCase):
    def decide(self, *candidates, **overrides):
        args = dict(host='host-a', project_sha256=P, inputs_sha256=L,
                    expected_inventory={R: I, S: J}, candidates=candidates,
                    compatible=lambda r: r.implementation == 'cpython' and r.version[:2] in ((3, 14), (3, 15)))
        args.update(overrides)
        result = plan(**args)
        self.assertEqual((result.execution, result.authority), ('NOT_RUN', 'UNVERIFIED'))
        return result

    def test_reuse_preferred_to_restore(self):
        self.assertEqual(self.decide(B, V).slot, V.slot)
        self.assertEqual(self.decide(B, V).status, 'REUSE_CANDIDATE')

    def test_explicit_incompatible_no_fallback(self):
        self.assertEqual(self.decide(B, V, explicit='base', compatible=lambda r: r == R).reason,
                         'EXPLICIT_RUNTIME_INCOMPATIBLE')

    def test_explicit_missing_no_fallback(self):
        self.assertEqual(self.decide(V, explicit='missing').reason, 'EXPLICIT_SLOT_MISSING')

    def test_lock_or_project_or_inventory_drift(self):
        for change in ({'inputs_sha256': J}, {'project_sha256': J}, {'inventory_sha256': J}):
            with self.subTest(change=change):
                self.assertEqual(self.decide(replace(V, **change), explicit=V.slot).reason,
                                 'EXPLICIT_ENVIRONMENT_MISMATCH')

    def test_abi_platform_arch_and_patch_change(self):
        for change in ({'abi': 'other'}, {'platform': 'win-arm64'}, {'bits': 32}, {'version': (3, 14, 3)}):
            with self.subTest(change=change):
                altered = replace(V, runtime=replace(R, **change))
                self.assertEqual(self.decide(altered, explicit=V.slot).reason, 'EXPECTED_INVENTORY_MISSING')

    def test_other_host_not_reused(self):
        self.assertEqual(self.decide(replace(V, host='host-b'), B).reason, 'OBSERVATION_HOST_MISMATCH')

    def test_unknown_observation_fails_closed(self):
        self.assertEqual(self.decide(replace(V, state='UNKNOWN'), B).reason, 'OBSERVATION_UNVERIFIED')

    def test_unverified_later_observation_not_hidden_by_reuse(self):
        self.assertEqual(self.decide(V, replace(B, state='UNKNOWN')).reason, 'OBSERVATION_UNVERIFIED')
        self.assertEqual(self.decide(V, replace(B, host='host-b')).reason, 'OBSERVATION_HOST_MISMATCH')

    def test_invalid_explicit_no_fallback(self):
        self.assertEqual(self.decide(replace(V, state='INVALID'), B, explicit=V.slot).reason,
                         'EXPLICIT_ENVIRONMENT_INVALID')

    def test_restore_only_on_distinct_base(self):
        result = self.decide(replace(V, inputs_sha256=J), B)
        self.assertEqual((result.status, result.slot), ('RESTORE_PLAN_ONLY', B.slot))
        self.assertEqual(self.decide(replace(V, inputs_sha256=J)).status, 'BLOCKED')

    def test_no_runtime_or_expected_inventory(self):
        self.assertEqual(self.decide().reason, 'NO_RUNTIME_OBSERVED')
        self.assertEqual(self.decide(B, expected_inventory={}).status, 'BLOCKED')

    def test_duplicate_and_oversized_observation(self):
        self.assertEqual(self.decide(V, V).reason, 'AMBIGUOUS_SLOT')
        self.assertEqual(self.decide(*[V] * 65).reason, 'INVALID_PLAN_INPUT')

    def test_native_constraint_unknown(self):
        self.assertEqual(self.decide(V, compatible=lambda r: None).reason, 'COMPATIBILITY_UNVERIFIED')
        def fail(r):
            raise ValueError('bad constraint')
        self.assertEqual(self.decide(V, compatible=fail).reason, 'COMPATIBILITY_UNVERIFIED')

    def test_windows_qualified_extension_abi_fallback(self):
        with patch('environment_plan.sys.platform', 'win32'), patch('environment_plan.sysconfig.get_config_var', return_value=None), patch('environment_plan.sysconfig.get_platform', return_value='win-amd64'), patch('environment_plan.EXTENSION_SUFFIXES', ['.cp315-win_amd64.pyd', '.pyd']):
            self.assertEqual(current_runtime().abi, 'cp315-win_amd64')
        with patch('environment_plan.sys.platform', 'win32'), patch('environment_plan.sysconfig.get_config_var', return_value=None), patch('environment_plan.EXTENSION_SUFFIXES', ['.pyd']):
            with self.assertRaisesRegex(ValueError, 'RUNTIME_ABI_UNVERIFIED'):
                current_runtime()

    def test_actual_running_interpreter_observation(self):
        observed = current_runtime()
        self.assertTrue(observed.valid())
        self.assertEqual(observed.version, tuple(sys.version_info[:3]))
        self.assertEqual(observed.implementation, sys.implementation.name)
        result = self.decide(Candidate('current', 'host-a', observed, state='BASE'),
                             compatible=lambda r: r == observed, expected_inventory={observed: I})
        self.assertEqual(result.status, 'RESTORE_PLAN_ONLY')


if __name__ == '__main__':
    unittest.main()
