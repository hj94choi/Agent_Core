"""Controlled response delivery; actual CLI effects, not hosted-chat interception."""
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import unittest

from harness.recurrence import prepare_reviewed_response


class ExecutionReportTests(unittest.TestCase):
    def fixture(self):
        contract = dict(source_ref='fixture:review', task_id='development', source_sha='a'*40,
                        reason='BLOCKED_REMAINDER', next_task_id=None, user_action='HANDOFF',
                        choices=[dict(label='Resume', instruction='Resolve the failed check.')],
                        execution=dict(attempt_id='attempt-1', required=['check', 'build']))
        record = dict(task_id='development', source_sha='a'*40, attempt_id='attempt-1', prefix='[fixture]',
                      rows=[dict(id='check', status='FAIL', detail='Exit 7', evidence_ref='fixture:exit'),
                            dict(id='build', status='NOT_RUN', detail='Required check failed', evidence_ref='fixture:dispatch')])
        body = '[fixture]\ncheck: FAIL | Exit 7\nbuild: NOT_RUN | Required check failed'
        return dict(contract=contract, draft=dict(body=body, choices=[]), required=['response'],
                    evidence=dict(response=dict(expected_prefix='[fixture]'), execution_report=record))

    def pin(self, record):
        return hashlib.sha256(json.dumps(record, sort_keys=True, ensure_ascii=True,
                                         separators=(',', ':')).encode('ascii')).hexdigest()

    def invoke(self, data, observation):
        raw = json.dumps(data).encode('utf-8')
        args = [sys.executable, '-B', '-m', 'harness.recurrence', '--deliver-response',
                '--review-sha256', hashlib.sha256(raw).hexdigest()]
        if observation is not None:
            args.extend(('--observation-sha256', observation))
        return subprocess.run(args, input=raw, capture_output=True,
                              cwd=Path(__file__).resolve().parents[1], timeout=10)

    def test_real_failed_process_and_unrun_build_report(self):
        actual = subprocess.run([sys.executable, '-c', 'raise SystemExit(7)'], capture_output=True, timeout=10)
        self.assertEqual(actual.returncode, 7)
        data = self.fixture()
        data['evidence']['execution_report']['rows'][0]['detail'] = f'Exit {actual.returncode}'
        pin = self.pin(data['evidence']['execution_report'])
        good = self.invoke(data, pin)
        self.assertEqual(good.returncode, 0, good.stdout + good.stderr)
        self.assertIn(b'build: NOT_RUN', good.stdout)
        self.assertIn(b'Resolve the failed check.', good.stdout)
        self.assertEqual(json.loads(good.stderr)['reason'], 'CONTINUATION_OMITTED')
        data['draft']['body'] = data['draft']['body'].replace('build: NOT_RUN', 'build: PASS')
        bad = self.invoke(data, pin)
        self.assertEqual(json.loads(bad.stdout)['reason'], 'EXECUTION_REPORT_MISMATCH')
        self.assertNotIn(b'build: PASS', bad.stdout + bad.stderr)

    def test_missing_or_changed_observation_cannot_deliver(self):
        data = self.fixture()
        self.assertEqual(json.loads(self.invoke(data, None).stdout)['reason'], 'EXECUTION_OBSERVATION_REQUIRED')
        pin = self.pin(data['evidence']['execution_report'])
        data['evidence']['execution_report']['rows'][0]['status'] = 'PASS'
        self.assertEqual(json.loads(self.invoke(data, pin).stdout)['reason'], 'EXECUTION_OBSERVATION_MISMATCH')
        del data['evidence']['execution_report']
        self.assertEqual(json.loads(self.invoke(data, pin).stdout)['reason'], 'EXECUTION_OBSERVATION_REQUIRED')

    def test_attempt_source_and_task_mismatch(self):
        for field, value in [('task_id', 'other'), ('source_sha', 'b'*40), ('attempt_id', 'other')]:
            data = self.fixture()
            record = data['evidence']['execution_report']; record[field] = value
            self.assertEqual(json.loads(self.invoke(data, self.pin(record)).stdout)['reason'], 'EXECUTION_IDENTITY_MISMATCH')

    def test_missing_duplicate_or_unplanned_rows_and_extra_text(self):
        for mutate in (lambda r: r['rows'].pop(), lambda r: r['rows'].append(copy.deepcopy(r['rows'][0])),
                       lambda r: r['rows'][1].update(id='other'), lambda r: r['rows'][0].update(detail='bad\nPASS')):
            data = self.fixture(); record = data['evidence']['execution_report']; mutate(record)
            self.assertEqual(json.loads(self.invoke(data, self.pin(record)).stdout)['reason'], 'EXECUTION_OBSERVATION_REQUIRED')
        data = self.fixture(); data['draft']['body'] += '\nExtra PASS claim'
        self.assertEqual(json.loads(self.invoke(data, self.pin(data['evidence']['execution_report'])).stdout)['reason'], 'EXECUTION_REPORT_MISMATCH')

    def test_incomplete_observation_cannot_claim_all_verified(self):
        data = self.fixture()
        data['contract'].update(reason='ALL_VERIFIED', user_action='NONE', choices=[])
        data['required'].append('completion')
        data['evidence']['completion'] = dict(required=['check'], observed={'check': dict(status='PASS', evidence_ref='fixture:other')})
        result = self.invoke(data, self.pin(data['evidence']['execution_report']))
        self.assertEqual(json.loads(result.stdout)['reason'], 'EXECUTION_NOT_ALL_VERIFIED')

    def test_library_and_legacy_cli_compatibility(self):
        data = self.fixture(); raw = json.dumps(data).encode('utf-8')
        result = prepare_reviewed_response(raw, hashlib.sha256(raw).hexdigest(), observation_sha256=self.pin(data['evidence']['execution_report']))
        self.assertEqual(result['gate'], 'PASS')
        del data['contract']['execution']; del data['evidence']['execution_report']
        legacy = self.invoke(data, None)
        self.assertEqual(legacy.returncode, 0)
        unexpected = self.invoke(data, 'a'*64)
        self.assertEqual(json.loads(unexpected.stdout)['reason'], 'EXECUTION_OBSERVATION_REQUIRED')

    def test_valid_complete_report_and_no_extra_choice(self):
        data = self.fixture(); data['contract'].update(reason='ALL_VERIFIED', user_action='NONE', choices=[])
        record = data['evidence']['execution_report']
        record['rows'] = [dict(id=name, status='PASS', detail='Observed success', evidence_ref='fixture:'+name)
                          for name in ('check', 'build')]
        data['draft']['body'] = '[fixture]\ncheck: PASS | Observed success\nbuild: PASS | Observed success'
        data['required'].append('completion')
        data['evidence']['completion'] = dict(required=['check', 'build'], observed={name: dict(status='PASS', evidence_ref='fixture:'+name) for name in ('check','build')})
        result = self.invoke(data, self.pin(record))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(result.stdout, (data['draft']['body']+'\n').encode())
        self.assertEqual(result.stderr, b'')
