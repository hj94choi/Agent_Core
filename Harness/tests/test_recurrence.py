import hashlib
import unittest
from harness.recurrence import evaluate


class RecurrenceTests(unittest.TestCase):
    def test_confirmed_failure_precedes_missing_evidence_in_either_order(self):
        observed = {'unit': {'status': 'FAIL', 'evidence_ref': 'fixture:unit'}}
        for order in (['gui', 'unit'], ['unit', 'gui']):
            with self.subTest(order=order):
                self.check('completion', {'required': order, 'observed': observed}, 'FAIL')

    def check(self, name, data, status):
        self.assertEqual(evaluate([name], {name: data})[0].status, status)

    def test_runtime_pin(self):
        self.check('runtime', {'command': 'py -3.12 -m venv .venv'}, 'FAIL')
        data = {'command': 'py -3 -m venv .venv', 'discovery_ref': 'fixture:python', 'compatible': True}
        self.check('runtime', data, 'PASS')
        self.check('runtime', dict(data, command='python3.12 app.py'), 'FAIL')
        self.check('runtime', dict(data, command='py -V:3.12 app.py'), 'FAIL')
        self.check('runtime', dict(data, command='py -3.12 app.py', required_version=[]), 'FAIL')
        self.check('runtime', dict(data, command='py -3.12 app.py', required_version='3.12', requirement_ref='fixture:constraint'), 'PASS')
        self.check('runtime', dict(data, compatible=False), 'UNVERIFIED')

    def test_blank_runtime_command(self):
        for command in (' ', '\t\n', None, 1):
            self.check('runtime', {'command': command, 'discovery_ref': 'fixture:python', 'compatible': True}, 'UNVERIFIED')

    def test_known_mismatch_before_missing_or_invalid_evidence(self):
        for before in ({'changed': 'a'*64, 'missing': 'a'*64}, {'missing': 'a'*64, 'changed': 'a'*64}):
            for after in ({'changed': 'b'*64}, {'changed': 'b'*64, 'missing': None}):
                self.check('preservation', {'before': before, 'after': after}, 'FAIL')
        for expected in ({'changed': '#111318', 'missing': '#FFFFFF'}, {'missing': '#FFFFFF', 'changed': '#111318'}):
            for observed in ({'changed': '#FFFFFF'}, {'changed': '#FFFFFF', 'missing': None}):
                self.check('design', {'expected_tokens': expected, 'observed_tokens': observed, 'source_ref': 'fixture:ui'}, 'FAIL')

    def test_blank_subjects_and_incomplete_evidence(self):
        self.check('preservation', {'before': {' ': 'a'*64}, 'after': {' ': 'a'*64}}, 'UNVERIFIED')
        self.check('design', {'expected_tokens': {' ': '#111318'}, 'observed_tokens': {' ': '#111318'}, 'source_ref': 'fixture:ui'}, 'UNVERIFIED')
        self.check('preservation', {'before': {'a': 'a'*64}, 'after': {'a': None}}, 'UNVERIFIED')
        self.check('design', {'expected_tokens': {'a': '#111318'}, 'observed_tokens': {'a': None}, 'source_ref': 'fixture:ui'}, 'UNVERIFIED')

    def test_git_permission(self):
        data = {'tool_available': True, 'tool_ref': 'fixture:tools', 'push': True, 'permission_ref': 'fixture:repo'}
        self.check('git_permission', dict(data, claim='denied'), 'FAIL')
        self.check('git_permission', dict(data, claim='available'), 'PASS')
        self.check('git_permission', dict(data, claim='tool_unavailable', tool_available=False), 'PASS')
        self.check('git_permission', dict(data, claim='denied', push=False), 'PASS')
        self.check('git_permission', dict(data, claim='unknown', permission_ref=None), 'UNVERIFIED')

    def test_canonical(self):
        self.check('canonical', {'expected_blob': 'a'*40, 'observed_blob': 'b'*40}, 'FAIL')
        self.check('canonical', {'expected_blob': 'a'*40, 'observed_blob': 'a'*40}, 'PASS')
        self.check('canonical', {}, 'UNVERIFIED')

    def test_preservation(self):
        data = {'before': {'report': 'a'*64}, 'after': {'report': 'b'*64}}
        self.check('preservation', data, 'FAIL')
        self.check('preservation', dict(data, after={'report': 'a'*64, 'new': 'c'*64}), 'PASS')
        self.check('preservation', dict(data, after={}), 'UNVERIFIED')

    def test_design(self):
        data = {'expected_tokens': {'window': '#111318'}, 'observed_tokens': {'window': '#FFFFFF'}, 'source_ref': 'fixture:ui'}
        self.check('design', data, 'FAIL')
        self.check('design', dict(data, observed_tokens={'window': '#111318'}), 'PASS')
        self.check('design', dict(data, observed_tokens={}), 'UNVERIFIED')

    def test_response(self):
        self.check('response', {'expected_prefix': '[fixture]', 'actual_prefix': ''}, 'FAIL')
        self.check('response', {'expected_prefix': '[fixture]', 'actual_prefix': '[fixture]'}, 'PASS')

    def test_structured_response_uses_generated_expected_prefix(self):
        source = "# Specification\n**Version:** 1.2.3\n"
        raw = source.encode("utf-8")
        blob = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
        data = dict(template='{version} | {model} | {memory} | {git} | {lookup}',
                    specification_version='1.2.3', specification_commit='a'*40,
                    expected_specification_commit='a'*40, specification_blob=blob, specification_text=source,
                    model='Example-6.2', model_ref='fixture:runtime', memory='ON',
                    git='unchanged', lookup='fresh')
        actual = '1.2.3 | Example-6.2 | ON | unchanged | fresh'
        self.check('response_identity', dict(data, actual_prefix=actual), 'PASS')
        wrong = 'Example-6.2 | ON | unchanged | fresh'
        self.check('response_identity', dict(data, actual_prefix=wrong, expected_prefix=wrong), 'FAIL')

    def test_completion(self):
        self.check('completion', {'required': ['gui'], 'observed': {'gui': {'status': 'PASS'}}}, 'UNVERIFIED')
        self.check('completion', {'required': ['gui'], 'observed': {'gui': {'status': 'PASS', 'evidence_ref': 'fixture:gui'}}}, 'PASS')

        self.check('completion', {'required': ['gui'], 'observed': {'gui': {'status': 'FAIL', 'evidence_ref': 'fixture:gui'}}}, 'FAIL')

    def test_missing_and_unknown(self):
        self.assertEqual(evaluate(['runtime'], {})[0].status, 'UNVERIFIED')
        for required in ([], ['unknown'], ['runtime', 'runtime']):
            with self.assertRaises(ValueError):
                evaluate(required, {})


if __name__ == '__main__':
    unittest.main()
