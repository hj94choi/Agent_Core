import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from dataclasses import replace
from unittest.mock import patch

from git_context import Binding, ReadBlocked
from regression import File, Plan, Permit, run


class RegressionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.root = self.base / 'repo'
        self.root.mkdir()
        self.journal = self.base / 'journal'
        self.journal.mkdir()
        self.git = str(Path(shutil.which('git')).absolute())
        self.command('init', '-q', '-b', 'main', '--object-format=sha1')
        self.command('config', 'user.name', 'Fixture')
        self.command('config', 'user.email', 'fixture@example.invalid')
        self.command('config', 'core.autocrlf', 'false')
        self.command('remote', 'add', 'origin', 'https://example.invalid/demo.git')
        (self.root / 'tests').mkdir()
        (self.root / 'app.py').write_bytes(b'VALUE = 7\n')
        self.prepare('self.assertEqual(app.VALUE, 7)')

    def command(self, *args):
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith('GIT_')}
        env.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull)
        return subprocess.run([self.git, '-C', str(self.root), *args], env=env, check=True,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout

    def prepare(self, body):
        p = self.root / 'tests/test_app.py'
        p.write_bytes(('import unittest, app, os\nfrom pathlib import Path\nclass TestApp(unittest.TestCase):\n'
                       '    def test_value(self):\n        ' + body + '\n').encode())
        self.command('add', '.')
        self.command('commit', '-qm', 'fixture')
        sha = self.command('rev-parse', 'HEAD').decode().strip()
        b = Binding('Demo', str(self.root), 'https://example.invalid/demo.git', 'refs/heads/main', sha)
        files = tuple(File(name, self.command('rev-parse', 'HEAD:' + name).decode().strip(),
                           (self.root / name).stat().st_size) for name in ('app.py', 'tests/test_app.py'))
        self.plan = Plan('task', 'attempt', 'host', b, files, ('test_app.TestApp.test_value',), sys.executable)
        self.permit = Permit(self.plan, 'grant', True)

    def execute(self, **kwargs):
        args = dict(authorize=lambda _: self.permit, git=self.git, journal=self.journal)
        args.update(kwargs)
        return run(self.plan, **args)

    def test_exact_committed_snapshot_and_terminal_receipt(self):
        (self.root / 'app.py').write_bytes(b'VALUE = 9\n')
        before = self.command('status', '--porcelain')
        result = self.execute()
        self.assertEqual(result['status'], 'PASS')
        self.assertEqual(result['execution'], 'COMPLETED')
        self.assertEqual(self.command('status', '--porcelain'), before)
        attempt = self.journal / 'attempt'
        self.assertEqual(json.loads((attempt / 'terminal.json').read_text()), result)
        self.assertTrue((attempt / 'dispatch.json').is_file())
        self.assertEqual((attempt / 'snapshot/app.py').read_bytes(), b'VALUE = 7\n')

    def test_wrong_interpreter_rejected_before_dispatch(self):
        from regression import _valid
        self.assertTrue(_valid(self.plan))
        self.plan = replace(self.plan, python=sys.executable + '-other')
        self.permit = replace(self.permit, plan=self.plan)
        with self.assertRaisesRegex(ReadBlocked, 'INVALID_REGRESSION_PLAN'):
            self.execute()
        self.assertEqual(list(self.journal.iterdir()), [])

    def test_total_manifest_size_boundary_before_dispatch(self):
        from regression import _valid
        files = tuple(File(f'file{i}.py', 'a'*40, 200_000) for i in range(40))
        boundary = replace(self.plan, files=files)
        self.assertTrue(_valid(boundary))
        self.plan = replace(boundary, files=files + (File('extra.py', 'b'*40, 1),))
        self.permit = replace(self.permit, plan=self.plan)
        with self.assertRaisesRegex(ReadBlocked, 'INVALID_REGRESSION_PLAN'):
            self.execute()
        self.assertEqual(list(self.journal.iterdir()), [])

    def test_explicit_git_control_files_in_committed_manifest(self):
        for name in ('.gitignore', '.gitattributes'):
            (self.root / name).write_bytes(b'# fixture\n')
        self.prepare('self.assertEqual(Path(".gitignore").read_bytes(), b"# fixture\\n"); '
                     'self.assertEqual(Path(".gitattributes").read_bytes(), b"# fixture\\n")')
        entries = tuple(File(name, self.command('rev-parse', 'HEAD:' + name).decode().strip(),
                             (self.root / name).stat().st_size) for name in ('.gitignore', '.gitattributes'))
        self.plan = replace(self.plan, files=self.plan.files + entries)
        self.permit = replace(self.permit, plan=self.plan)
        before = self.command('status', '--porcelain')
        result = self.execute()
        self.assertEqual((result['status'], result['execution']), ('PASS', 'COMPLETED'), result)
        for entry in entries:
            self.assertEqual((self.journal / 'attempt/snapshot' / entry.path).read_bytes(), b'# fixture\n')
        self.assertEqual(self.command('status', '--porcelain'), before)

    def test_duplicate_attempt_blocks(self):
        self.assertEqual(self.execute()['status'], 'PASS')
        with self.assertRaisesRegex(ReadBlocked, 'ATTEMPT_EXISTS_RECONCILE'):
            self.execute()

    def test_unfinished_attempt_blocks(self):
        (self.journal / 'attempt').mkdir()
        with self.assertRaisesRegex(ReadBlocked, 'ATTEMPT_EXISTS_RECONCILE'):
            self.execute()

    def test_denied_authority_before_journal(self):
        with self.assertRaisesRegex(ReadBlocked, 'AUTHORITY_CHANGED_OR_DENIED'):
            self.execute(authorize=lambda _: replace(self.permit, active=False))
        self.assertEqual(list(self.journal.iterdir()), [])

    def test_changed_manifest_blocks_before_dispatch(self):
        self.plan = replace(self.plan, files=(replace(self.plan.files[0], blob='a'*40), self.plan.files[1]))
        self.permit = replace(self.permit, plan=self.plan)
        result = self.execute()
        self.assertEqual((result['status'], result['execution']), ('BLOCKED', 'NOT_RUN'))
        self.assertFalse((self.journal / 'attempt/dispatch.json').exists())

    def test_wrong_test_id_blocks_before_dispatch(self):
        self.plan = replace(self.plan, tests=('test_app.TestApp.test_other',))
        self.permit = replace(self.permit, plan=self.plan)
        result = self.execute()
        self.assertEqual((result['status'], result['execution']), ('BLOCKED', 'NOT_RUN'))

    def test_failure_is_not_pass(self):
        self.prepare('self.fail("fixture")')
        self.assertEqual(self.execute()['status'], 'FAIL')

    def test_skip_is_not_pass(self):
        self.prepare('self.skipTest("fixture")')
        self.assertEqual(self.execute()['status'], 'UNVERIFIED')

    def test_early_zero_exit_is_not_pass(self):
        self.prepare('os._exit(0)')
        result = self.execute()
        self.assertEqual(result['stage']['exit_code'], 0)
        self.assertEqual(result['status'], 'UNVERIFIED')

    def test_early_nonzero_exit_is_not_completed_failure(self):
        self.prepare('os._exit(1)')
        result = self.execute()
        self.assertEqual((result['status'], result['execution']), ('UNVERIFIED', 'DISPATCHED'))

    def test_snapshot_change_is_not_pass(self):
        self.prepare('Path("app.py").write_text("changed")')
        self.assertEqual(self.execute()['status'], 'UNVERIFIED')

    def test_revoked_after_execution_is_not_pass(self):
        calls = 0
        def authorize(_):
            nonlocal calls
            calls += 1
            return self.permit if calls < 5 else replace(self.permit, active=False)
        result = self.execute(authorize=authorize)
        self.assertEqual((result['status'], result['execution']), ('UNVERIFIED', 'DISPATCHED'))

    def test_large_test_inventory_passes_over_stdin(self):
        from runtime_evidence import run_suite
        folder = self.base / 'large'
        (folder / 'tests').mkdir(parents=True)
        names = ['test_' + ('x' * 100) + str(i).zfill(3) for i in range(512)]
        source = 'import unittest\nclass TestLarge(unittest.TestCase):\n' + ''.join(
            '    def ' + name + '(self): pass\n' for name in names)
        (folder / 'tests/test_large.py').write_text(source, encoding='utf-8')
        expected = sorted('test_large.TestLarge.' + name for name in names)
        self.assertGreater(len(json.dumps(expected)), 32767)
        report = run_suite(folder, expected, self.journal / 'large.log')
        self.assertEqual(report['status'], 'PASS')
        self.assertEqual(report['expected_tests'], 512)

    def test_command_length_preflight_blocks_before_dispatch(self):
        with patch('regression.check_command_length', side_effect=ValueError('WINDOWS_COMMAND_LINE_LIMIT')):
            result = self.execute()
        self.assertEqual(result['execution'], 'NOT_RUN')
        self.assertFalse((self.journal / 'attempt/dispatch.json').exists())

    def test_interrupted_dispatch_retains_attempt(self):
        with patch('regression.run_suite', side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.execute()
        attempt = self.journal / 'attempt'
        self.assertTrue((attempt / 'dispatch.json').exists())
        self.assertFalse((attempt / 'terminal.json').exists())
        with self.assertRaisesRegex(ReadBlocked, 'ATTEMPT_EXISTS_RECONCILE'):
            self.execute()

    def test_journal_inside_checkout_blocks(self):
        with self.assertRaisesRegex(ReadBlocked, 'UNSAFE_JOURNAL_ROOT'):
            self.execute(journal=self.root)

    def test_source_ref_drift_blocks_before_attempt(self):
        self.command('commit', '--allow-empty', '-qm', 'advance')
        with self.assertRaisesRegex(ReadBlocked, 'LOCAL_REF_CHANGED'):
            self.execute()
        self.assertEqual(list(self.journal.iterdir()), [])


if __name__ == '__main__':
    unittest.main()
