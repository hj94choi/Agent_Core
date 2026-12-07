"""Conservative opt-in check partitioning; no authority or evidence reuse proof."""
import unittest
from harness.policy import Request, Scope
from harness.workflow import DevelopmentPlan, prepare_development


class DevelopmentImpactTests(unittest.TestCase):
    # Paths and source identity from an earlier public integration. The labels
    # model the proposed check partition, not historical execution evidence.
    def plan(self, inputs=None, risk='routine', paths=None):
        source = 'cb5290f0325fda6e14fb126dd9ddbda45063d6a9'
        paths = paths or ('CHANGELOG.md', 'Harness/ARCHITECTURE.md', 'Harness/README.md',
                          'Harness/harness/recurrence.py', 'Harness/tests/test_execution_report.py', 'README.md')
        key = lambda name: ('VERIFICATION_STATE', name)
        mandatory = {key('publication'): ('required-publication',)}
        affected = {key('new-report'): ('new-tests',)}
        remaining = {key(name): (name,) for name in ('recurrence', 'prefix', 'dynamic')}
        constraints = {'mandatory': 'preserve'}
        return prepare_development(
            Scope('impact', 'Agent_Core', source, paths),
            Request('impact', 'Agent_Core', source, 'inspect_metadata', paths),
            host_id='local', attempt_id='impact-review', approved=constraints, proposed=constraints,
            standards={'AOS': '89b3057b0adb66ed0a1e0fb0a99a9bea3cf556ac'}, mandatory=mandatory,
            affected=affected, remaining=remaining, risk=risk, remaining_inputs=inputs)

    def input_paths(self):
        return {('VERIFICATION_STATE', 'recurrence'): ('Harness/harness/recurrence.py',),
                ('VERIFICATION_STATE', 'prefix'): ('Harness/tests/test_response_prefix.py',
                    'Harness/harness/response_prefix.py', 'Harness/harness/context.py',
                    'Harness/harness/policy.py', 'Harness/harness/__init__.py')}

    def selected(self, plan):
        self.assertIsInstance(plan, DevelopmentPlan)
        return {subject for _, subject, _ in plan.verification[0]}

    def test_actual_change_path_partition(self):
        self.assertEqual(self.selected(self.plan(self.input_paths())),
                         {'publication', 'new-report', 'recurrence', 'dynamic'})

    def test_unknown_and_invalid_inputs_are_affected(self):
        for unknown in (None, (), ['Harness/harness/context.py'], ('../escape.py',)):
            with self.subTest(unknown=unknown):
                inputs = self.input_paths()
                inputs['VERIFICATION_STATE', 'prefix'] = unknown
                self.assertEqual(len(self.selected(self.plan(inputs))), 5)
        self.assertEqual(len(self.selected(self.plan({}))), 5)

    def test_case_insensitive_change_overlap(self):
        self.assertIn('prefix', self.selected(self.plan(self.input_paths(),
                            paths=('Harness/Harness/Context.py',))))

    def test_elevated_keeps_all_checks_and_legacy_unchanged(self):
        self.assertEqual(len(self.selected(self.plan(self.input_paths(), risk='elevated'))), 5)
        self.assertEqual(self.selected(self.plan()), {'publication', 'new-report'})

    def test_unexpected_key_blocks(self):
        self.assertEqual(self.plan({('VERIFICATION_STATE', 'unexpected'): ('README.md',)}).status, 'BLOCKED')
