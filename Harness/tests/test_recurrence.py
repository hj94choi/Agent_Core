import hashlib
import json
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

class CommandDeliveryTests(unittest.TestCase):
    """Synthetic delivery fixtures; no PowerShell execution or hosted interception."""

    def fixture(self, command='Get-Date', required=None):
        contract = {'context_line': 'Host: fixture | Shell: PowerShell 5.1/7 | Privilege: NORMAL',
                    'language': 'powershell', 'source_ref': 'fixture:approved-policy',
                    'required': required or {'shell': 'fixture:compatibility', 'privilege': 'fixture:review'}}
        draft = f"{contract['context_line']}\n```{contract['language']}\n{command}\n```\n"
        identity = hashlib.sha256(draft.encode()).hexdigest()
        contract_identity = hashlib.sha256(json.dumps(contract, ensure_ascii=True, sort_keys=True,
                                                       separators=(',', ':')).encode('ascii')).hexdigest()
        return {'draft': draft, 'command': command, 'contract': contract,
                'observed': {key: {'status': 'PASS', 'evidence_ref': value, 'artifact_sha256': identity,
                                   'contract_sha256': contract_identity}
                             for key, value in contract['required'].items()}}

    def check(self, data, expected):
        self.assertEqual(evaluate(['command_delivery'], {'command_delivery': data})[0].status, expected)

    def test_metadata_must_be_immediately_before_exact_command(self):
        data = self.fixture()
        self.check(data, 'PASS')
        for draft in ('```powershell\nGet-Date\n```\n', data['draft'].replace(' | Privilege: NORMAL', ''),
                      data['draft'].replace('PowerShell 5.1/7', 'PowerShell'),
                      data['draft'].replace('\n```powershell', '\n\n```powershell'),
                      data['draft'] + '```powershell\nGet-Date\n```\n'):
            with self.subTest(draft=draft):
                self.check(dict(data, draft=draft), 'FAIL')

    def test_long_command_requires_behavior_evidence_not_keyword(self):
        required = {key: 'fixture:' + key for key in ('shell', 'privilege', 'live_refresh', 'counts',
                    'elapsed_eta', 'terminal_cleanup', 'independent_log', 'exit_status')}
        # This is a synthetic analogue of the reported omissions, not the original command.
        data = self.fixture('Write-Progress -Activity "Start"\n& child.exe', required)
        for key in ('live_refresh', 'counts', 'elapsed_eta', 'terminal_cleanup', 'independent_log', 'exit_status'):
            with self.subTest(check=key):
                missing = dict(data['observed']); missing.pop(key)
                self.check(dict(data, observed=missing), 'UNVERIFIED')
                failed = dict(data['observed']); failed[key] = dict(failed[key], status='FAIL')
                self.check(dict(data, observed=failed), 'FAIL')
        # A reviewer-provided PASS for a known-bad command is not proof of behavior.
        # The gate can verify binding/completeness only, not authenticate a reviewer.

    def test_changed_artifact_cannot_reuse_old_observations(self):
        old = self.fixture()
        new = self.fixture('Get-Location')
        self.check(dict(new, observed=old['observed']), 'UNVERIFIED')
        self.check(dict(old, command='Get-Location'), 'FAIL')
        observed = dict(old['observed']); observed['shell'] = dict(observed['shell'], evidence_ref='fixture:other')
        self.check(dict(old, observed=observed), 'UNVERIFIED')
        self.check(dict(old, contract=dict(old['contract'], source_ref='fixture:new-policy')), 'UNVERIFIED')
        self.check(dict(old, contract=dict(old['contract'], required={'shell': 'fixture:compatibility'}),
                        observed={'shell': old['observed']['shell']}), 'UNVERIFIED')

    def test_known_failure_not_hidden_by_missing_check(self):
        data = self.fixture()
        observed = {'privilege': dict(data['observed']['privilege'], status='FAIL')}
        self.check(dict(data, observed=observed), 'FAIL')

    def test_malformed_or_incomplete_contract_cannot_pass(self):
        data = self.fixture()
        for contract in ({}, dict(data['contract'], required={}), dict(data['contract'], context_line=''),
                         dict(data['contract'], source_ref=''), dict(data['contract'], language='powershell\n```')):
            with self.subTest(contract=contract):
                self.check(dict(data, contract=contract), 'UNVERIFIED')
        for command in ('', 'Get-Date\n```\n```powershell\nGet-Location', '\x00', 'Get-Date\r\n'):
            with self.subTest(command=command):
                self.check(dict(data, command=command), 'UNVERIFIED')
        observed = dict(data['observed'], undeclared=data['observed']['shell'])
        self.check(dict(data, observed=observed), 'UNVERIFIED')

    def test_controlled_cli_delivers_only_reviewed_exact_artifact(self):
        import subprocess
        import sys
        from pathlib import Path
        root = Path(__file__).resolve().parents[1]
        data = self.fixture()
        envelope = {'required': ['command_delivery'], 'evidence': {'command_delivery': data}}
        def encode(value):
            return json.dumps(value).encode('utf-8')

        def invoke(raw, *args):
            return subprocess.run([sys.executable, '-B', '-m', 'harness.recurrence', *args], cwd=root,
                                  input=raw, capture_output=True, timeout=10)

        def deliver(value, pinned=None):
            raw = encode(value)
            return invoke(raw, '--deliver-reviewed', '--review-sha256',
                          pinned if pinned is not None else hashlib.sha256(raw).hexdigest())

        raw = encode(envelope)
        reviewed = hashlib.sha256(raw).hexdigest()
        # Independent process re-entry must emit the same exact reviewed action.
        for _ in range(2):
            ok = deliver(envelope, reviewed)
            self.assertEqual(ok.returncode, 0, ok.stderr)
            self.assertEqual(ok.stdout, data['draft'].encode())
        default = invoke(raw)
        self.assertEqual(default.returncode, 0)
        self.assertEqual(json.loads(default.stdout)['gate'], 'PASS')
        self.assertNotIn(b'Get-Date', default.stdout)
        unpinned = invoke(raw, '--deliver-reviewed')
        self.assertEqual(unpinned.returncode, 2)
        self.assertEqual(json.loads(unpinned.stdout)['reason'], 'REVIEW_IDENTITY_REQUIRED')
        self.assertNotIn(b'Get-Date', unpinned.stdout)
        # A new self-consistent command and review cannot replace the pinned
        # decision on a follow-up without an independently approved new digest.
        revised = dict(envelope, evidence={'command_delivery': self.fixture('Get-Location')})
        altered = deliver(revised, reviewed)
        self.assertEqual(altered.returncode, 1)
        self.assertEqual(json.loads(altered.stdout)['reason'], 'REVIEW_IDENTITY_MISMATCH')
        self.assertNotIn(b'Get-Location', altered.stdout)
        # Exact bytes, not a parse/re-serialization, define the independent review.
        changed = invoke(raw + b' ', '--deliver-reviewed', '--review-sha256', reviewed)
        self.assertEqual(changed.returncode, 1)
        self.assertEqual(json.loads(changed.stdout)['reason'], 'REVIEW_IDENTITY_MISMATCH')
        duplicate = b'{"required":[],"required":["command_delivery"],"evidence":' + encode(envelope['evidence']) + b'}'
        invalid = invoke(duplicate, '--deliver-reviewed', '--review-sha256', hashlib.sha256(duplicate).hexdigest())
        self.assertEqual(invalid.returncode, 2)
        self.assertEqual(json.loads(invalid.stdout)['reason'], 'INVALID_INPUT')
        bad = dict(data, observed={})
        blocked = deliver(dict(envelope, evidence={'command_delivery': bad}))
        self.assertEqual(blocked.returncode, 1)
        self.assertEqual(json.loads(blocked.stdout)['gate'], 'BLOCKED')
        self.assertNotIn(b'Get-Date', blocked.stdout)
        missing = deliver({'required': ['response'], 'evidence': {'response': {'expected_prefix': 'x', 'actual_prefix': 'x'}}})
        self.assertNotEqual(missing.returncode, 0)
        self.assertEqual(json.loads(missing.stdout)['gate'], 'BLOCKED')
        other_failure = deliver({'required': ['command_delivery', 'response'], 'evidence': {
            'command_delivery': data, 'response': {'expected_prefix': 'x', 'actual_prefix': 'y'}}})
        self.assertEqual(other_failure.returncode, 1)
        self.assertNotIn(b'Get-Date', other_failure.stdout)


class ResponseDeliveryTests(unittest.TestCase):
    """Observe the actual CLI output, not only the recurrence helper's status."""

    def envelope(self, *, complete=False, user_action='USER_TURN'):
        from harness.orchestration import Work, Disposition, continue_work
        from harness.policy import Scope
        work = (Work(Scope('prepare', 'Example_App', 'a'*40, ('README.md',))),
                Work(Scope('check', 'Example_App', 'a'*40, ('README.md',)), ('prepare',)))
        observed = tuple(Disposition(w.scope, 'VERIFIED', 'fixture:' + w.scope.task_id)
                         for w in (work if complete else work[:1]))
        next_work = continue_work(work, observed, untouched=() if complete else ('check',))
        choices = [] if user_action == 'NONE' else [dict(label='계속 진행',
            instruction='검증된 기준을 유지하여 남은 검사만 진행해. 추가 비용이나 권한 확대 금지.')]
        contract = dict(source_ref='fixture:reviewed-plan', task_id='response', source_sha='a'*40,
                        reason=next_work.reason, next_task_id=next_work.task_id,
                        user_action=user_action, choices=choices)
        body = '[fixture]\n' + ('검증 완료.' if complete else '남은 검사: check.')
        required = ['response']
        evidence = {'response': {'expected_prefix': '[fixture]', 'actual_prefix': '[fixture]'}}
        if complete:
            required.append('completion')
            evidence['completion'] = {'required': ['check'], 'observed': {'check':
                {'status': 'PASS', 'evidence_ref': 'fixture:check'}}}
        return dict(contract=contract, draft=dict(body=body, choices=[]), required=required, evidence=evidence)

    def invoke(self, data, *, pinned=None, mode='--deliver-response'):
        import subprocess
        import sys
        from pathlib import Path
        raw = json.dumps(data, ensure_ascii=False).encode('utf-8')
        if pinned is None:
            pinned = hashlib.sha256(raw).hexdigest()
        return subprocess.run([sys.executable, '-B', '-m', 'harness.recurrence', mode,
                               '--review-sha256', pinned], cwd=Path(__file__).resolve().parents[1],
                              input=raw, capture_output=True, timeout=10)

    def test_omitted_choice_is_repaired_and_feedback_precedes_delivery(self):
        data = self.envelope()
        expected = (data['draft']['body'] + '\n\n' + data['contract']['choices'][0]['label'] + '\n' +
                    data['contract']['choices'][0]['instruction'] + '\n').encode()
        for draft in (data['draft'], {'body': data['draft']['body']}):
            result = self.invoke(dict(data, draft=draft))
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(result.stdout, expected)
            event = json.loads(result.stderr)
            self.assertEqual(event['reason'], 'CONTINUATION_OMITTED')
            self.assertEqual(event['next_step'], 'REGRESSION_TEST')
            self.assertIs(event['corrected'], True)
            self.assertNotEqual(event['evidence_sha256'], event['corrected_sha256'])
            self.assertNotIn(data['contract']['choices'][0]['instruction'].encode(), result.stderr)

    def test_existing_choice_does_not_create_feedback_or_duplicate_output(self):
        data = self.envelope()
        data['draft']['choices'] = data['contract']['choices']
        result = self.invoke(data)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.count(data['contract']['choices'][0]['instruction'].encode()), 1)
        self.assertEqual(result.stderr, b'')

    def test_complete_has_no_unnecessary_prompt(self):
        data = self.envelope(complete=True, user_action='NONE')
        result = self.invoke(data)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, (data['draft']['body'] + '\n').encode())
        self.assertEqual(result.stderr, b'')
        data['required'] = ['response']
        result = self.invoke(data)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(json.loads(result.stdout)['reason'], 'COMPLETION_CHECK_REQUIRED')
        self.assertEqual(json.loads(result.stderr)['next_step'], 'COLLECT_EVIDENCE')

    def test_false_prefix_and_missing_evidence_block_actual_output(self):
        data = self.envelope()
        data['draft']['body'] = 'wrong\nThis must not be delivered.'
        result = self.invoke(data)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(json.loads(result.stdout)['reason'], 'PREFIX_MISMATCH')
        self.assertEqual(json.loads(result.stderr)['next_step'], 'REGRESSION_TEST')
        self.assertNotIn(b'This must not be delivered.', result.stdout + result.stderr)
        data = self.envelope()
        data['evidence'] = {}
        result = self.invoke(data)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(json.loads(result.stdout)['reason'], 'CHECK_EVIDENCE_MISSING')
        self.assertEqual(json.loads(result.stderr)['next_step'], 'COLLECT_EVIDENCE')

    def test_wrong_or_unnecessary_choice_is_not_silently_replaced(self):
        for data in (self.envelope(), self.envelope(complete=True, user_action='NONE')):
            data['draft']['choices'] = [dict(label='Other', instruction='Unreviewed action')]
            result = self.invoke(data)
            self.assertEqual(result.returncode, 1)
            self.assertEqual(json.loads(result.stdout)['reason'], 'CONTINUATION_CHOICES_MISMATCH')
            self.assertIs(json.loads(result.stderr)['corrected'], False)
            self.assertNotIn(b'Unreviewed action', result.stdout + result.stderr)

    def test_eligible_independent_work_blocks_terminal_delivery(self):
        data = self.envelope(user_action='NONE')
        result = self.invoke(data)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(json.loads(result.stdout)['reason'], 'INDEPENDENT_WORK_REMAINS')
        self.assertIs(json.loads(result.stderr)['corrected'], False)

    def test_fresh_process_and_no_new_evidence_challenge(self):
        data = self.envelope()
        raw = json.dumps(data, ensure_ascii=False).encode('utf-8')
        pinned = hashlib.sha256(raw).hexdigest()
        first = self.invoke(data, pinned=pinned)
        again = self.invoke(data, pinned=pinned)
        self.assertEqual(first.returncode, 0)
        self.assertEqual((first.stdout, first.stderr), (again.stdout, again.stderr))
        data['contract']['choices'][0]['instruction'] = 'Changed scope'
        result = self.invoke(data, pinned=pinned)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(json.loads(result.stdout)['reason'], 'REVIEW_IDENTITY_MISMATCH')
        self.assertNotIn(b'Changed scope', result.stdout + result.stderr)

    def test_invalid_contract_and_unsafe_text_block(self):
        for patch in ({'reason': 'ALL_VERIFIED'}, {'user_action': 'OWNER_DECISION'},
                      {'choices': [{'label': 'bad\nlabel', 'instruction': 'a'}]},
                      {'choices': []}, {'source_sha': 'unknown'}):
            data = self.envelope()
            data['contract'].update(patch)
            result = self.invoke(data)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(json.loads(result.stdout)['reason'], 'INVALID_INPUT')
        data = self.envelope()
        data['draft']['body'] += '\x1b[2J'
        self.assertEqual(self.invoke(data).returncode, 2)

    def test_reserved_decision_and_global_stop_are_distinct(self):
        from harness.orchestration import Work, Disposition, continue_work
        from harness.policy import Scope
        data = self.envelope()
        task = Work(Scope('check', 'Example_App', 'a'*40, ('README.md',)))
        state = continue_work((task,), (Disposition(task.scope, 'OWNER_WAIT', 'fixture:reserved'),))
        data['contract'].update(reason=state.reason, next_task_id=state.task_id, user_action='OWNER_DECISION')
        data['contract']['choices'] = [dict(label='결정', instruction='승인된 범위의 선택만 제출해.')]
        result = self.invoke(data)
        self.assertEqual(result.returncode, 0)
        self.assertIn(data['contract']['choices'][0]['instruction'].encode(), result.stdout)
        state = continue_work((task,), stop=True)
        data['contract'].update(reason=state.reason, next_task_id=state.task_id, user_action='NONE', choices=[])
        self.assertEqual(self.invoke(data).stdout, (data['draft']['body'] + '\n').encode())


if __name__ == '__main__':
    unittest.main()
