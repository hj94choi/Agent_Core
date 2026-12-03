import json
import os
from pathlib import Path
import subprocess
import sys
import time
import unittest
from dataclasses import asdict, replace
from unittest.mock import patch

from coordination import _identity, inspect
from git_context import ReadBlocked
from host_entry import Host, digest
from harness.context import select
import test_regression


class HostEntryTests(unittest.TestCase):
    def setUp(self):
        self.fixture = test_regression.RegressionTests('test_exact_committed_snapshot_and_terminal_receipt')
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.setUp()
        self.fixture.command('remote', 'set-url', 'origin', 'https://github.com/Example/Demo.git')
        self.policy = '**Version:** 1.0.0\n' + ''.join(f'### {cat}-010 — Fixture\nRule.\n' for cat in ('CAN','GOV','MEM','CTX','RSP','VER','RSK','FIN','AUT','COD','FBK'))
        (self.fixture.root / 'SPECIFICATION.md').write_bytes(self.policy.encode('utf-8'))
        for name in ('README.md', 'DEVELOPMENT.md'):
            (self.fixture.root / name).write_bytes(b'fixture\n')
        self.fixture.command('add', 'SPECIFICATION.md', 'README.md', 'DEVELOPMENT.md')
        self.fixture.command('commit', '-qm', 'policy fixture')
        revision = self.fixture.command('rev-parse', 'HEAD').decode().strip()
        self.plan = replace(self.fixture.plan, source=replace(self.fixture.plan.source, origin='https://github.com/Example/Demo.git', revision=revision))
        self.directory = self.fixture.base / 'host'
        self.directory.mkdir()
        self.config = dict(host_id='host', git=self.fixture.git, gh=self.fixture.git, journal=str(self.fixture.journal),
                           canonical={k: v for k, v in asdict(self.plan.source).items() if k != 'revision'})
        self.config['canonical']['path'] = 'SPECIFICATION.md'
        self.write('host.json', self.config)
        self.host = Host(self.directory)
        self.bind_policy(self.plan.source)
        self.read_request = dict(profile=dict(canonical=['Demo', 'SPECIFICATION.md'], standards_repo='Demo', standards_prefix='', projects=[], private_context=None),
                                 kind='explain', task_id='read-task', bindings=[asdict(self.plan.source)],
                                 allowed_sources=[['Demo', 'SPECIFICATION.md']], target=None, user_context=False)
        self.calls = []
        self.remote_sha = self.plan.source.revision
        self.remote_permission = True
        self.host.remote.get = self.remote_get

    def bind_policy(self, binding):
        import hashlib
        data = self.policy.encode('utf-8')
        blob = hashlib.sha1(b'blob ' + str(len(data)).encode() + b'\0' + data).hexdigest()
        context = select(self.policy, blob, 'code')
        self.policy_receipt = dict(binding=asdict(binding), path='SPECIFICATION.md', blob=blob,
                                   version=context.version, rule_ids=[rule_id for rule_id, _ in context.sections],
                                   sections_sha256=digest(context.sections))
        self.plan = replace(self.plan, policy_sha256=digest(self.policy_receipt))
        self.raw = dict(plan=asdict(self.plan), policy=self.policy_receipt)

    def write(self, name, value):
        (self.directory / name).write_text(json.dumps(value), encoding='utf-8')

    def grant(self, operation, request, **overrides):
        record = dict(grant_id='grant', host_id='host', action=operation, request_sha256=digest(request),
                      active=True, expires_at=int(time.time()) + 600)
        record.update(overrides)
        self.write('grant.json', record)
        return record

    def remote_get(self, endpoint):
        self.calls.append(endpoint)
        if endpoint == 'repos/Example/Demo':
            return dict(full_name='Example/Demo', permissions=dict(pull=self.remote_permission))
        if endpoint == 'repos/Example/Demo/git/ref/heads/main':
            return dict(ref='refs/heads/main', object=dict(type='commit', sha=self.remote_sha))
        self.fail('unexpected endpoint: ' + endpoint)

    def test_real_git_read_with_separate_grant_and_live_observation_contract(self):
        self.grant('read', self.read_request)
        docs, policy = self.host.read_documents(self.read_request)
        self.assertEqual(docs[0].content, self.policy)
        self.assertEqual(policy.version, '1.0.0')
        self.assertEqual(len(self.calls), 4)
        report = self.host.read(self.read_request)
        self.assertEqual(report['status'], 'PASS')
        self.assertNotIn('Rule.', json.dumps(report))
        self.assertEqual(report['policy_version'], '1.0.0')
        self.assertEqual(report['rule_ids'], ['CAN-010', 'GOV-010', 'MEM-010', 'CTX-010',
                                              'RSP-010', 'VER-010', 'RSK-010', 'FIN-010',
                                              'AUT-010', 'FBK-010'])

    def test_no_grant_no_remote_or_git_read(self):
        with self.assertRaises(OSError):
            self.host.read(self.read_request)
        self.assertEqual(self.calls, [])

    def test_grant_expiry_revocation_wrong_scope_and_action(self):
        for overrides in (dict(expires_at=1), dict(active=False), dict(host_id='other'),
                          dict(request_sha256='a'*64), dict(action='run')):
            with self.subTest(overrides=overrides):
                self.grant('read', self.read_request, **overrides)
                with self.assertRaisesRegex(ReadBlocked, 'HOST_GRANT_DENIED'):
                    self.host.read(self.read_request)
        self.assertEqual(self.calls, [])

    def test_modified_host_configuration_blocks(self):
        self.grant('read', self.read_request)
        self.write('host.json', dict(self.config, host_id='other'))
        with self.assertRaisesRegex(ReadBlocked, 'HOST_CONFIG_CHANGED'):
            self.host.read(self.read_request)
        self.assertEqual(self.calls, [])

    def test_remote_permission_denied_before_read(self):
        self.grant('read', self.read_request)
        self.remote_permission = False
        with self.assertRaisesRegex(ReadBlocked, 'REMOTE_REPOSITORY_OR_PERMISSION_MISMATCH'):
            self.host.read(self.read_request)
        self.assertEqual(len(self.calls), 1)

    def test_remote_ref_drift_before_or_after_read(self):
        self.grant('read', self.read_request)
        self.remote_sha = 'a'*40
        with self.assertRaisesRegex(ReadBlocked, 'REMOTE_REF_CHANGED'):
            self.host.read(self.read_request)
        self.remote_sha = self.plan.source.revision
        original = self.remote_get
        calls = 0
        def remote(endpoint):
            nonlocal calls
            calls += 1
            if calls == 4:
                self.remote_sha = 'a'*40
            return original(endpoint)
        self.host.remote.get = remote
        with self.assertRaisesRegex(ReadBlocked, 'REMOTE_REF_CHANGED'):
            self.host.read(self.read_request)

    def test_revocation_after_remote_observation_blocks(self):
        self.grant('read', self.read_request)
        original = self.remote_get
        def remote(endpoint):
            result = original(endpoint)
            self.grant('read', self.read_request, active=False)
            return result
        self.host.remote.get = remote
        with self.assertRaisesRegex(ReadBlocked, 'AUTHORITY_UNAVAILABLE'):
            self.host.read(self.read_request)

    def test_non_github_origin_refused_before_remote(self):
        self.read_request['bindings'][0]['origin'] = 'https://example.invalid/Demo.git'
        self.grant('read', self.read_request)
        with self.assertRaisesRegex(ReadBlocked, 'CANONICAL_SOURCE_MISMATCH'):
            self.host.read(self.read_request)
        self.assertEqual(self.calls, [])

    def test_cli_transport_uses_fixed_get_no_token_environment(self):
        completed = subprocess.CompletedProcess([], 0, stdout=b'{"ok":true}')
        with patch.dict(os.environ, {'GH_TOKEN':'test-secret', 'GITHUB_TOKEN':'test-secret', 'GH_HOST':'example.invalid'}), patch('host_entry.subprocess.run', return_value=completed) as run:
            self.assertEqual(self.host.remote.__class__(self.fixture.git, self.directory).get('repos/Example/Demo'), {'ok':True})
        args, kwargs = run.call_args
        self.assertEqual(args[0][1:], ['api','--hostname','github.com','--method','GET','repos/Example/Demo'])
        self.assertNotIn('GH_TOKEN', kwargs['env'])
        self.assertNotIn('GITHUB_TOKEN', kwargs['env'])
        self.assertEqual(kwargs['env']['GH_HOST'], 'github.com')

    def test_run_completed_but_unsettled_retains_claim(self):
        self.grant('run', self.raw)
        report = self.host.run(self.raw)
        self.assertEqual((report['status'], report['coordination']), ('UNVERIFIED', 'RETAINED'))
        self.assertEqual(report['stage']['status'], 'PASS')
        self.assertEqual(inspect(self.plan, journal=self.fixture.journal), 'COMPLETED_EVIDENCE_MATCHES')
        self.assertEqual(len(self.calls), 18)

    def test_remote_drift_at_dispatch_prevents_execution(self):
        self.grant('run', self.raw)
        original = self.remote_get
        def remote(endpoint):
            if len(self.calls) >= 6:
                self.remote_sha = 'a'*40
            return original(endpoint)
        self.host.remote.get = remote
        report = self.host.run(self.raw)
        self.assertEqual(report['execution'], 'NOT_RUN')
        self.assertFalse((self.fixture.journal / 'attempt/dispatch.json').exists())

    def test_recover_needs_separate_exact_settlement_record(self):
        self.grant('run', self.raw)
        self.host.run(self.raw)
        journal = self.fixture.journal
        claim = json.loads((journal / '.active-regression/claim.json').read_text())
        import hashlib
        terminal = hashlib.sha256((journal / 'attempt/terminal.json').read_bytes()).hexdigest()
        observation = dict(claim_id=claim['claim_id'], plan_sha256=_identity(self.plan), terminal_sha256=terminal,
                           state='COMPLETED_EVIDENCE_MATCHES', host_id='host')
        request = dict(plan=self.raw['plan'], observation=observation)
        self.grant('recover', request)
        with self.assertRaisesRegex(ReadBlocked, 'RECOVERY_OBSERVATION_UNAVAILABLE'):
            self.host.recover(request)
        self.write('settlement.json', dict(observation=observation, settled=True, grant_id='other'))
        with self.assertRaisesRegex(ReadBlocked, 'RECOVERY_OBSERVATION_UNAVAILABLE'):
            self.host.recover(request)
        self.write('settlement.json', dict(observation=observation, settled=True, grant_id='grant'))
        self.fixture.command('commit', '--allow-empty', '-qm', 'advance after execution')
        self.remote_sha = self.fixture.command('rev-parse', 'HEAD').decode().strip()
        self.remote_permission = False
        with self.assertRaisesRegex(ReadBlocked, 'REMOTE_REPOSITORY_OR_PERMISSION_MISMATCH'):
            self.host.recover(request)
        self.remote_permission = True
        result = self.host.recover(request)
        self.assertEqual((result['coordination'], result['original_status'], result['replay']), ('RELEASED','PASS','NOT_RUN'))

    def test_recover_rechecks_settlement_after_receipts(self):
        import hashlib
        import coordination
        self.grant('run', self.raw)
        self.host.run(self.raw)
        journal = self.fixture.journal
        active = journal / '.active-regression'
        claim = json.loads((active / 'claim.json').read_text())
        observation = dict(claim_id=claim['claim_id'], plan_sha256=_identity(self.plan),
                           terminal_sha256=hashlib.sha256((journal / 'attempt/terminal.json').read_bytes()).hexdigest(),
                           state='COMPLETED_EVIDENCE_MATCHES', host_id='host')
        request = dict(plan=self.raw['plan'], observation=observation)
        self.grant('recover', request)
        self.write('settlement.json', dict(observation=observation, settled=True, grant_id='grant'))
        original = coordination._write_once
        def write(path, value):
            original(path, value)
            if path == active / 'release.json':
                self.write('settlement.json', dict(observation=observation, settled=False, grant_id='grant'))
        with patch('coordination._write_once', side_effect=write):
            with self.assertRaisesRegex(ReadBlocked, 'RECOVERY_OBSERVATION_UNAVAILABLE'):
                self.host.recover(request)
        self.assertTrue(active.is_dir())

    def test_recover_holds_authority_lock_through_archive(self):
        import hashlib
        import coordination
        self.grant('run', self.raw)
        self.host.run(self.raw)
        journal = self.fixture.journal
        active = journal / '.active-regression'
        claim = json.loads((active / 'claim.json').read_text())
        observation = dict(claim_id=claim['claim_id'], plan_sha256=_identity(self.plan),
                           terminal_sha256=hashlib.sha256((journal / 'attempt/terminal.json').read_bytes()).hexdigest(),
                           state='COMPLETED_EVIDENCE_MATCHES', host_id='host')
        request = dict(plan=self.raw['plan'], observation=observation)
        self.grant('recover', request)
        self.write('settlement.json', dict(observation=observation, settled=True, grant_id='grant'))
        rename = Path.rename
        def checked(path, destination):
            with self.assertRaisesRegex(ReadBlocked, 'ACTIVE_CLAIM_RECONCILE'):
                with coordination._controller(self.directory):
                    self.fail('authority writer acquired the lock during archive')
            return rename(path, destination)
        with patch('pathlib.Path.rename', new=checked):
            result = self.host.recover(request)
        self.assertEqual(result['coordination'], 'RELEASED')

    def test_duplicate_json_grant_rejected(self):
        self.grant('read', self.read_request)
        p = self.directory / 'grant.json'
        p.write_text(p.read_text()[:-1] + ',"active":true}', encoding='utf-8')
        with self.assertRaises(ValueError):
            self.host.read(self.read_request)

    def test_invalid_scope_no_remote(self):
        self.read_request['bindings'].append(self.read_request['bindings'][0])
        self.grant('read', self.read_request)
        with self.assertRaisesRegex(ReadBlocked, 'BINDING_SCOPE_MISMATCH'):
            self.host.read(self.read_request)
        self.assertEqual(self.calls, [])

    def test_cli_missing_grant_returns_redacted_block(self):
        request = self.directory / 'request.json'
        self.write('request.json', self.read_request)
        result = subprocess.run([sys.executable, '-B', 'host_entry.py', 'read', '--host',
                                 str(self.directory), '--request', str(request)],
                                cwd=Path(__file__).parent,
                                capture_output=True, text=True, timeout=20)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(json.loads(result.stdout), dict(status='BLOCKED', reason='HOST_REQUEST_BLOCKED'))
        self.assertEqual(result.stderr, '')

    def test_invalid_canonical_rules_cannot_return_pass(self):
        self.read_request['profile']['canonical'] = ['Demo', 'app.py']
        self.read_request['allowed_sources'] = [['Demo', 'app.py']]
        self.grant('read', self.read_request)
        with self.assertRaisesRegex(ReadBlocked, 'CANONICAL_SOURCE_MISMATCH'):
            self.host.read(self.read_request)

    def test_local_ref_drift_at_dispatch_prevents_execution(self):
        self.grant('run', self.raw)
        original = self.remote_get
        def remote(endpoint):
            if len(self.calls) == 7:
                self.fixture.command('commit', '--allow-empty', '-qm', 'advance locally')
            return original(endpoint)
        self.host.remote.get = remote
        result = self.host.run(self.raw)
        self.assertEqual(result['execution'], 'NOT_RUN')
        self.assertFalse((self.fixture.journal / 'attempt/dispatch.json').exists())

    def test_legacy_run_without_policy_is_rejected_before_dispatch(self):
        raw = self.raw['plan']
        self.grant('run', raw)
        with self.assertRaises(ReadBlocked):
            self.host.run(raw)
        self.assertEqual(self.calls, [])
        self.assertFalse((self.fixture.journal / 'attempt').exists())

    def test_policy_receipt_must_match_plan_and_actual_rule_selection(self):
        from copy import deepcopy
        for field, value in (('version', '9.0.0'), ('blob', 'a'*40), ('rule_ids', []),
                             ('sections_sha256', 'a'*64)):
            with self.subTest(field=field):
                raw = deepcopy(self.raw)
                raw['policy'][field] = value
                self.grant('run', raw)
                with self.assertRaisesRegex(ReadBlocked, 'POLICY_PLAN_MISMATCH'):
                    self.host.run(raw)
                raw['plan']['policy_sha256'] = digest(raw['policy'])
                self.grant('run', raw)
                with self.assertRaisesRegex(ReadBlocked, 'POLICY_EVIDENCE_MISMATCH'):
                    self.host.run(raw)
                self.assertFalse((self.fixture.journal / 'attempt').exists())

    def test_grant_cannot_substitute_designated_canonical_source(self):
        from copy import deepcopy
        raw = deepcopy(self.raw)
        raw['policy']['path'] = 'app.py'
        raw['plan']['policy_sha256'] = digest(raw['policy'])
        self.grant('run', raw)
        with self.assertRaisesRegex(ReadBlocked, 'CANONICAL_SOURCE_MISMATCH'):
            self.host.run(raw)
        self.assertEqual(self.calls, [])

    def test_journal_binds_policy_digest(self):
        self.grant('run', self.raw)
        report = self.host.run(self.raw)
        self.assertEqual(report['plan_sha256'], _identity(self.plan))
        self.assertEqual(inspect(replace(self.plan, policy_sha256='a'*64), journal=self.fixture.journal), 'CLAIM_MISMATCH')

    def test_separate_canonical_remote_drift_blocks_dispatch(self):
        root = self.fixture.base / 'rules'
        subprocess.run([self.fixture.git, 'clone', '-q', '--no-hardlinks', str(self.fixture.root), str(root)], check=True)
        subprocess.run([self.fixture.git, '-C', str(root), 'remote', 'set-url', 'origin', 'https://github.com/Example/Rules.git'], check=True)
        binding = replace(self.plan.source, alias='Rules', root=str(root), origin='https://github.com/Example/Rules.git')
        self.config['canonical'] = {k: v for k, v in asdict(binding).items() if k != 'revision'}
        self.config['canonical']['path'] = 'SPECIFICATION.md'
        self.write('host.json', self.config)
        self.host = Host(self.directory)
        self.bind_policy(binding)
        self.grant('run', self.raw)
        observations = 0
        def remote(endpoint):
            nonlocal observations
            if endpoint == 'repos/Example/Rules':
                return dict(full_name='Example/Rules', permissions=dict(pull=True))
            if endpoint == 'repos/Example/Rules/git/ref/heads/main':
                observations += 1
                return dict(ref='refs/heads/main', object=dict(type='commit', sha=binding.revision if observations < 3 else 'a'*40))
            return self.remote_get(endpoint)
        self.host.remote.get = remote
        result = self.host.run(self.raw)
        self.assertEqual(result['execution'], 'NOT_RUN')
        self.assertFalse((self.fixture.journal / 'attempt/dispatch.json').exists())

    def test_missing_policy_categories_never_dispatches(self):
        from copy import deepcopy
        self.policy = self.policy.replace('### COD-010 — Fixture\nRule.\n', '')
        (self.fixture.root / 'SPECIFICATION.md').write_bytes(self.policy.encode())
        self.fixture.command('add', 'SPECIFICATION.md')
        self.fixture.command('commit', '-qm', 'incomplete policy')
        revision = self.fixture.command('rev-parse', 'HEAD').decode().strip()
        self.remote_sha = revision
        raw = deepcopy(self.raw)
        raw['policy']['binding']['revision'] = revision
        raw['plan']['source']['revision'] = revision
        raw['plan']['policy_sha256'] = digest(raw['policy'])
        self.grant('run', raw)
        with self.assertRaises(ValueError):
            self.host.run(raw)
        self.assertFalse((self.fixture.journal / 'attempt').exists())

    def test_code_read_produces_exact_unprivileged_policy_receipt(self):
        request = self.read_request
        request['kind'] = 'code'
        request['target'] = 'Demo'
        request['profile']['projects'] = [['Demo', ['app.py']]]
        request['allowed_sources'] += [['Demo', 'README.md'], ['Demo', 'DEVELOPMENT.md'], ['Demo', 'app.py']]
        self.grant('read', request)
        result = self.host.read(request)
        self.assertEqual(result['policy_receipt'], self.raw['policy'])
        self.assertEqual(result['policy_sha256'], self.plan.policy_sha256)
        with self.assertRaisesRegex(ReadBlocked, 'HOST_GRANT_DENIED'):
            self.host.run(self.raw)
        self.assertFalse((self.fixture.journal / 'attempt').exists())

    def test_unbound_primitive_identity_is_unchanged(self):
        import hashlib
        plan = replace(self.plan, policy_sha256=None)
        previous = asdict(plan)
        del previous['policy_sha256']
        expected = hashlib.sha256(json.dumps(previous, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
        self.assertEqual(_identity(plan), expected)
