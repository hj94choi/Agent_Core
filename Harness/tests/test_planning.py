import copy
import hashlib
import json
import unittest
from dataclasses import replace
from harness.validation import assess, Gate, verification_identity
from harness.context import select, _COMMON
from harness.workflow import Task, advance
from harness.policy import Decision, Request
from harness.feedback import propose
from harness.routing import choose

SHA = 'a' * 40
OTHER = 'b' * 40
REF = 'fixture:test'


class ValidationTests(unittest.TestCase):
    def setUp(self):
        self.args = dict(repository='Example', snapshot=SHA, standards={'AOS': OTHER}, required={('EVIDENCE_IDENTITY', 'tests'): (REF,)})
        self.report = dict(schema_version=1, repository='Example', snapshot={'id': SHA, 'dirty': False}, standards={'AOS': OTHER}, results=[dict(check_id='EVIDENCE_IDENTITY', subject='tests', status='PASS', applicability='APPLICABLE', requirement='REQUIRED', evidence=[REF], reason_code='FIXTURE', message='Synthetic fixture', exception_ref=None)])

    def test_matching(self):
        evidence, standards = verification_identity(self.args['standards'], self.args['required'])
        self.assertEqual(assess(self.report, **self.args), Gate('PASS', 'SUPPLIED_REQUIRED_EVIDENCE_MATCHES', None, evidence, standards))

    def test_missing_repository_or_unnamed_standard(self):
        for repository in (None, '', ' '):
            report = dict(self.report)
            if repository is None:
                del report['repository']
            else:
                report['repository'] = repository
            with self.subTest(repository=repository):
                self.assertEqual(assess(report, **dict(self.args, repository=repository)).status, 'BLOCKED')
        standards = {' ': OTHER}
        self.assertEqual(assess(dict(self.report, standards=standards), **dict(self.args, standards=standards)).status, 'BLOCKED')

    def test_blank_evidence_cannot_satisfy_a_gate(self):
        report = copy.deepcopy(self.report)
        report['results'][0]['evidence'] = [' ']
        required = {('EVIDENCE_IDENTITY', 'tests'): (' ',)}
        self.assertEqual(assess(report, **dict(self.args, required=required)).status, 'BLOCKED')

    def test_missing_and_failed_required(self):
        for status in ('FAIL', 'UNVERIFIED', 'NOT_RUN', 'INFRA_ERROR', 'CONFIG_ERROR', 'BLOCKED'):
            report = copy.deepcopy(self.report)
            report['results'][0]['status'] = status
            self.assertEqual(assess(report, **self.args).status, 'BLOCKED')
        self.assertEqual(assess(dict(self.report, results=[]), **self.args).status, 'BLOCKED')

    def test_dirty_stale_duplicate(self):
        for report in (dict(self.report, snapshot={'id': SHA, 'dirty': True}), dict(self.report, snapshot={'id': OTHER, 'dirty': False}), dict(self.report, results=self.report['results'] * 2)):
            self.assertEqual(assess(report, **self.args).status, 'BLOCKED')

    def test_required_not_advisory_or_excluded(self):
        for patch in (dict(requirement='ADVISORY'), dict(applicability='EXCLUDED', status='NOT_RUN'), dict(evidence=[]), dict(exception_ref='fixture:exception')):
            report = copy.deepcopy(self.report)
            report['results'][0].update(patch)
            self.assertEqual(assess(report, **self.args).status, 'BLOCKED')

    def test_extra_required_blocks(self):
        report = copy.deepcopy(self.report)
        report['results'].append(dict(report['results'][0], subject='other'))
        self.assertEqual(assess(report, **self.args).reason, 'UNDECLARED_REQUIREMENT')

    def test_contract_fields_are_required(self):
        for name in ('reason_code', 'message', 'exception_ref'):
            report = copy.deepcopy(self.report)
            del report['results'][0][name]
            self.assertEqual(assess(report, **self.args).status, 'BLOCKED')
        for name in ('reason_code', 'message', 'exception_ref'):
            report = copy.deepcopy(self.report)
            report['results'][0][name] = ' '
            self.assertEqual(assess(report, **self.args).status, 'BLOCKED')
        report = copy.deepcopy(self.report)
        report['results'].append(dict(report['results'][0], requirement='ADVISORY', subject='other', evidence=[]))
        self.assertEqual(assess(report, **self.args).status, 'BLOCKED')

    def test_gate_request_must_match_snapshot_and_repository(self):
        req = Request('fixture', 'Example', SHA, 'inspect_metadata', ('README.md',))
        self.assertEqual(assess(self.report, **self.args, request=req).request, req)
        for other in (replace(req, target='Other'), replace(req, source_sha=OTHER), replace(req, action='edit')):
            self.assertEqual(assess(self.report, **self.args, request=other).status, 'BLOCKED')


class ContextTests(unittest.TestCase):
    def text(self):
        return '**Version:** 0.5.1\n' + ''.join(f'### {k}-010 — Example\nbody\n' for k in sorted(_COMMON | {'COD', 'AUT', 'FBK', 'NUM'}))

    def digest(self, s):
        b = s.encode(); return hashlib.sha1(b'blob ' + str(len(b)).encode() + b'\0' + b).hexdigest()

    def test_selection(self):
        s = self.text()
        c = select(s, self.digest(s), 'code')
        self.assertEqual(c.version, '0.5.1')
        self.assertIn('COD-010', dict(c.sections))
        self.assertNotIn('NUM-010', dict(c.sections))

    def test_selection_stops_at_section_heading(self):
        for newline in ('\n', '\r\n'):
            with self.subTest(newline=newline):
                text = self.text().replace('body\n', 'body\ninline ## text\n'
                                           '#### nested\n## Section\nignored\n')
                text = text.replace('\n', newline)
                # The version parser intentionally requires its original LF form.
                text = text.replace('**Version:** 0.5.1\r\n', '**Version:** 0.5.1\n')
                # Rule headings retain their CRLF bytes; trimming strips the trailing CR.
                result = select(text, self.digest(text), 'code')
                expected = newline.join(('### COD-010 — Example', 'body',
                                         'inline ## text', '#### nested'))
                self.assertEqual(dict(result.sections)['COD-010'], expected)
                self.assertTrue(all('ignored' not in body for _, body in result.sections))

    def test_mismatch_and_missing(self):
        s = self.text()
        with self.assertRaises(ValueError): select(s, SHA, 'code')
        s = s.replace('### COD-010', '### XXX-010')
        with self.assertRaises(ValueError): select(s, self.digest(s), 'code')

    def test_engineering_hook_kinds_select_code_rules(self):
        text = self.text()
        blob = self.digest(text)
        expected = select(text, blob, 'code')
        for kind in ('ui', 'build', 'performance'):
            with self.subTest(kind=kind):
                self.assertEqual(select(text, blob, kind), expected)

    def test_duplicate(self):
        s = self.text() + '### GOV-010 — Duplicate\n'
        with self.assertRaises(ValueError): select(s, self.digest(s), 'explain')

    def test_common_rules_across_non_development_tasks(self):
        text = '**Version:** 0.9.0\n' + ''.join(
            f'### {cat}-010 — Fixture\nRule.\n' for cat in
            ('CAN', 'GOV', 'MEM', 'CTX', 'RSP', 'VER', 'AUT', 'RSK', 'FIN', 'FBK',
             'COD', 'DIA', 'VIS', 'NUM', 'USR'))
        required = {'MEM-010', 'AUT-010', 'FBK-010'}
        for kind, specialist in (('explain', None), ('diagnose', 'DIA-010'),
                                 ('image', 'VIS-010'), ('numeric', 'NUM-010')):
            with self.subTest(kind=kind):
                rules = dict(select(text, self.digest(text), kind).sections)
                self.assertTrue(required <= rules.keys())
                self.assertNotIn('USR-010', rules)
                self.assertNotIn('COD-010', rules)
                if specialist:
                    self.assertIn(specialist, rules)
        for category in ('MEM', 'AUT', 'FBK'):
            missing = text.replace(f'### {category}-010 — Fixture\nRule.\n', '')
            with self.subTest(missing=category), self.assertRaises(ValueError):
                select(missing, self.digest(missing), 'explain')

    def test_private_context_selects_privacy_rules(self):
        text = self.text() + '### USR-010 — Context\nbody\n'
        self.assertNotIn('USR-010', dict(select(text, self.digest(text), 'explain').sections))
        self.assertIn('USR-010', dict(select(text, self.digest(text), 'explain', user_context=True).sections))


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.req = Request('fixture', 'Example', SHA, 'inspect_metadata', ('README.md',))
        self.identity = verification_identity({'AOS': OTHER}, {('EVIDENCE_IDENTITY', 'tests'): (REF,)})
        self.decision = Decision(True, 'METADATA_ONLY', self.req)
        self.gate = Gate('PASS', 'SUPPLIED_REQUIRED_EVIDENCE_MATCHES', self.req, *self.identity)

    def test_metadata_decision_requires_boolean(self):
        for value in (1, 1.0, 'true'):
            with self.subTest(value=value):
                task = advance(self.run_to_preflight(), 'metadata_decision', source_sha=SHA,
                               decision=Decision(value, 'METADATA_ONLY', self.req))
                self.assertEqual(task.state, 'BLOCKED')

    def run_to_preflight(self):
        t = Task('fixture', SHA, request=self.req, verification=self.identity)
        for event in ('plan', 'preflight'):
            t = advance(t, event, source_sha=SHA)
        return t

    def test_flow(self):
        t = advance(self.run_to_preflight(), 'metadata_decision', source_sha=SHA, decision=self.decision)
        t = advance(t, 'verified', source_sha=SHA, gate=self.gate)
        self.assertEqual(advance(t, 'finish_report', source_sha=SHA).state, 'FINALIZE')

    def test_invalid_skip_stale_and_denied(self):
        t = self.run_to_preflight()
        with self.assertRaises(ValueError): advance(t, 'finish_report', source_sha=SHA)
        self.assertEqual(advance(t, 'metadata_decision', source_sha=OTHER).state, 'BLOCKED')
        self.assertEqual(advance(t, 'metadata_decision', source_sha=SHA, decision=Decision(False, 'MUTATION_DISABLED')).state, 'BLOCKED')

    def test_failed_gate_cancel_terminal(self):
        t = advance(self.run_to_preflight(), 'metadata_decision', source_sha=SHA, decision=self.decision)
        t = advance(t, 'verified', source_sha=SHA, gate=Gate('BLOCKED', 'MISSING_EVIDENCE'))
        self.assertEqual(t.state, 'BLOCKED')
        with self.assertRaises(ValueError): advance(t, 'plan', source_sha=SHA)
        self.assertEqual(advance(self.run_to_preflight(), 'cancel', source_sha=SHA).state, 'CANCELLED')

    def test_wrong_task_or_evidence_cannot_advance(self):
        t = self.run_to_preflight()
        for req in (None, replace(self.req, task_id='other'), replace(self.req, source_sha=OTHER), replace(self.req, paths=('other.py',)), replace(self.req, target='Other'), replace(self.req, action='edit')):
            self.assertEqual(advance(t, 'metadata_decision', source_sha=SHA, decision=replace(self.decision, request=req)).state, 'BLOCKED')
        v = advance(t, 'metadata_decision', source_sha=SHA, decision=self.decision)
        for gate in (replace(self.gate, request=None), replace(self.gate, request=replace(self.req, task_id='other')), replace(self.gate, evidence=(('EVIDENCE_IDENTITY', 'tests', ('other',)),)), replace(self.gate, standards=(('AOS', SHA),))):
            self.assertEqual(advance(v, 'verified', source_sha=SHA, gate=gate).state, 'BLOCKED')

    def test_malformed_or_unbound_verification(self):
        for identity in (None, ([], []), ((('EVIDENCE_IDENTITY', 'tests', 'abc'),), (('AOS', OTHER),))):
            with self.assertRaises(ValueError):
                Task('fixture', SHA, request=self.req, verification=identity)
        t = advance(advance(Task('fixture', SHA, request=self.req), 'plan', source_sha=SHA), 'preflight', source_sha=SHA)
        self.assertEqual(advance(t, 'metadata_decision', source_sha=SHA, decision=self.decision).state, 'BLOCKED')

    def test_bound_checkpoint_roundtrip(self):
        from harness.workflow import checkpoint, restore
        t = advance(self.run_to_preflight(), 'metadata_decision', source_sha=SHA, decision=self.decision)
        self.assertEqual(restore(json.loads(json.dumps(checkpoint(t))), source_sha=SHA), t)
        with self.assertRaises(ValueError):
            restore(dict(checkpoint(Task('fixture', SHA)), state='REVIEW'), source_sha=SHA)


class FeedbackRoutingTests(unittest.TestCase):
    def test_retry_constraints(self):
        args = dict(cause='noncompliance', evidence_sha=SHA, previous_condition=SHA, current_condition=OTHER, attempts=0, limit=2)
        self.assertTrue(propose(**args).retry_allowed)
        for patch in (dict(current_condition=SHA), dict(attempts=2), dict(cause='rule_gap'), dict(evidence_sha='')):
            self.assertFalse(propose(**dict(args, **patch)).retry_allowed)

    def test_routing(self):
        args = dict(requested='auto', needs_model=True, ollama_reachable=True, ollama_suitable=True, budget_available=True, codex_approved=True, codex_reachable=True)
        self.assertEqual(choose(**args).backend, 'ollama')
        for patch in (dict(ollama_reachable=False), dict(needs_model=False), dict(budget_available=False), dict(requested='codex', codex_approved=False)):
            self.assertEqual(choose(**dict(args, **patch)).backend, 'none')
        self.assertEqual(choose(**dict(args, requested='codex')).backend, 'codex')


class CheckpointOrchestrationTests(unittest.TestCase):
    def test_checkpoint(self):
        from harness.workflow import checkpoint, restore
        t = advance(Task('fixture', SHA), 'plan', source_sha=SHA)
        self.assertEqual(restore(checkpoint(t), source_sha=SHA), t)
        with self.assertRaises(ValueError): restore(checkpoint(t), source_sha=OTHER)
        with self.assertRaises(ValueError): restore(dict(checkpoint(t), state='UNKNOWN'), source_sha=SHA)

    def test_order_and_cycle(self):
        from harness.orchestration import Work, ready
        from harness.policy import Scope
        a = Work(Scope('a', 'Example', SHA, ('README.md',)))
        b = Work(Scope('b', 'Example', SHA, ('README.md',)), ('a',))
        self.assertEqual(ready((b, a)), 'a')
        self.assertEqual(ready((b, a), ('a',)), 'b')
        self.assertIsNone(ready((b, a), ('a', 'b')))
        with self.assertRaises(ValueError): ready((b, replace(a, depends_on=('b',))))
        with self.assertRaises(ValueError): ready((b, a), ('b',))
        with self.assertRaises(ValueError): ready((b,))
