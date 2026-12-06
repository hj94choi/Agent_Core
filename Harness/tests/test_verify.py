"""Focused tests of the optional local verification entry point."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import verify


CASE = '''import unittest
class Fixture(unittest.TestCase):
    def test_one(self):
        self.assertTrue(True)
'''
SPEC = '''# Agent Operations Specification
**Version:** 1.0.0

## Contents

1. [Canonical (CAN)](#1-canonical-can)

## 1. Canonical [CAN]

### CAN-010 — Source

Confirm source.
'''


class VerificationRunnerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='core-verify-fixture-')
        self.addCleanup(self.temp.cleanup)
        self.work = Path(self.temp.name)
        self.repo = self.work / 'repo'
        self.repo.mkdir()
        self.out = self.work / 'evidence'
        self.env = verify.environment()
        # Local fixtures have no external Git hooks or login requirements.
        self.env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM='1')

    def write(self, name, data):
        target = self.repo / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data.encode('utf-8') if isinstance(data, str) else data)

    def git(self, *args):
        return subprocess.check_output(['git', '--no-replace-objects', *args], cwd=self.repo,
                                       env=self.env, stderr=subprocess.STDOUT).decode().strip()

    def fixture(self, runtime=CASE):
        self.write('verify.py', (ROOT / 'verify.py').read_bytes())
        self.write('Specification/tools/validate_protocol.py',
                   (ROOT / 'Specification/tools/validate_protocol.py').read_bytes())
        self.write('Specification/SPECIFICATION.md', SPEC)
        self.write('Specification/RETIRED_IDS.txt', '# Synthetic fixture.\n')
        self.write('.gitattributes', '* text eol=lf\n')
        self.write('Specification/tests/test_fixture.py', CASE)
        self.write('Harness/tests/test_fixture.py', CASE)
        self.write('Harness/portable_runtime/test_fixture.py', runtime)
        self.git('init', '-q')
        self.git('config', 'user.name', 'Fixture')
        self.git('config', 'user.email', 'fixture@example.invalid')
        self.git('config', 'core.hooksPath', str(self.work / 'no-hooks'))
        self.git('add', '.')
        self.git('commit', '-qm', 'fixture')
        return self.git('rev-parse', 'HEAD')

    def launch(self, *args, output=None):
        dest = self.out if output is None else output
        result = subprocess.run([sys.executable, '-I', '-B', str(self.repo / 'verify.py'),
                                 '--output', str(dest), *args], cwd=self.repo, env=self.env,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False)
        receipt = dest / 'receipt.json'
        return result, json.loads(receipt.read_bytes()) if receipt.is_file() else None

    def test_static_inventory_independent_of_import(self):
        name = 'Harness/tests/test_fixture.py'
        self.write(name, 'raise RuntimeError("not imported")\n' + CASE)
        self.assertEqual(verify.expected_ids(self.repo, {name: None}, 'library'),
                         ['test_fixture.Fixture.test_one'])

    def test_unsupported_or_duplicate_declarations_rejected(self):
        name = 'Harness/tests/test_fixture.py'
        variants = (CASE + '\ndef load_tests(loader, tests, pattern):\n    return tests\n',
                    CASE + '\nclass Derived(Fixture):\n    def test_two(self): pass\n',
                    CASE + '    def test_one(self): pass\n',
                    CASE + '\nif False:\n    def test_hidden(): pass\n')
        for source in variants:
            with self.subTest(source=source):
                self.write(name, source)
                with self.assertRaises(ValueError):
                    verify.expected_ids(self.repo, {name: None}, 'library')

    def test_missing_duplicate_extra_and_bad_status_rejected(self):
        expected = ['a', 'b']
        problems = dict.fromkeys(('failures', 'errors', 'skipped', 'expectedFailures', 'unexpectedSuccesses'), 0)
        good = dict(status='PASS', loader_errors=0, tests_run=2, problems=problems,
                    discovered=expected, started=expected, successes=expected)
        self.assertTrue(verify.valid_result(good, expected))
        for field in ('discovered', 'started', 'successes'):
            for bad in (['a'], ['a', 'a'], ['a', 'b', 'c']):
                with self.subTest(field=field, bad=bad):
                    self.assertFalse(verify.valid_result(dict(good, **{field: bad}), expected))
        for key in problems:
            self.assertFalse(verify.valid_result(dict(good, problems=dict(problems, **{key: 1})), expected))
        self.assertFalse(verify.valid_result(dict(good, tests_run=1), expected))
        self.assertFalse(verify.valid_result(dict(good, loader_errors=1), expected))

    def test_exact_snapshot_and_actual_baseline(self):
        base = self.fixture()
        self.write('README.md', 'Second commit.\n')
        self.git('add', 'README.md')
        self.git('commit', '-qm', 'second')
        head = self.git('rev-parse', 'HEAD')
        # Dirty and untracked test code is not part of the pinned commit.
        self.write('Harness/tests/test_fixture.py', 'raise RuntimeError("dirty")\n')
        self.write('Harness/tests/test_untracked.py', 'raise RuntimeError("untracked")\n')
        before = self.git('status', '--porcelain')
        run, receipt = self.launch('--commit', head, '--base-ref', base)
        self.assertEqual(run.returncode, 0, run.stdout.decode(errors='replace'))
        self.assertEqual((receipt['status'], receipt['commit'], receipt['tree']),
                         ('PASS', head, self.git('rev-parse', 'HEAD^{tree}')))
        self.assertEqual(receipt['baseline']['status'], 'PASS')
        self.assertEqual(receipt['expected_counts'], dict(specification=1, library=1, runtime=1))
        for row in receipt['stages'].values():
            self.assertEqual(hashlib.sha256((self.out / row['log']).read_bytes()).hexdigest(), row['log_sha256'])
        self.assertEqual(self.git('status', '--porcelain'), before)
        self.assertIn(base, (self.out / 'structure.log').read_text())

    def test_failed_and_skipped_tests_report_nonzero(self):
        runtime = CASE + '''    def test_fail(self):
        self.fail("fixture failure")
    def test_skip(self):
        self.skipTest("fixture skip")
    def test_error(self):
        raise RuntimeError("fixture error")
'''
        self.fixture(runtime)
        run, receipt = self.launch()
        self.assertNotEqual(run.returncode, 0)
        self.assertEqual(receipt['status'], 'FAIL')
        self.assertEqual(receipt['baseline']['status'], 'NOT_RUN')
        self.assertEqual(receipt['stages']['runtime']['result']['problems'],
                         dict(failures=1, errors=1, skipped=1, expectedFailures=0, unexpectedSuccesses=0))

    def test_discovery_mismatch_blocks_execution(self):
        self.fixture(CASE + '\ndel Fixture.test_one\n')
        run, receipt = self.launch()
        self.assertNotEqual(run.returncode, 0)
        row = receipt['stages']['runtime']['result']
        self.assertEqual((row['status'], row['tests_run'], row['started']), ('FAIL', 0, []))

    def test_archive_omission_and_wrong_commit_block(self):
        base = self.fixture()
        self.write('.gitattributes', '* text eol=lf\nHarness/tests/test_fixture.py export-ignore\n')
        self.git('add', '.gitattributes')
        self.git('commit', '-qm', 'excluded member')
        run, receipt = self.launch('--commit', base)
        self.assertNotEqual(run.returncode, 0)
        self.assertEqual((receipt['status'], receipt['stages']), ('BLOCKED', {}))
        run, receipt = self.launch(output=self.work / 'other')
        self.assertNotEqual(run.returncode, 0)
        self.assertEqual((receipt['status'], receipt['stages']), ('BLOCKED', {}))

    def test_autocrlf_archive_preserves_exact_committed_bytes(self):
        self.fixture()
        self.write('.gitattributes', '# No root newline override.\n')
        self.write('Specification/.gitattributes', '* text eol=lf\n')
        self.git('add', '.')
        self.git('commit', '-qm', 'portable newline fixture')
        self.git('config', 'core.autocrlf', 'true')
        self.git('config', 'core.eol', 'crlf')
        # Simulate a Windows CRLF checkout of the verifier; committed blob is LF.
        runner = self.repo / 'verify.py'
        runner.write_bytes(runner.read_bytes().replace(b'\n', b'\r\n'))
        head = self.git('rev-parse', 'HEAD')
        before = self.git('status', '--porcelain')
        run, receipt = self.launch('--commit', head)
        self.assertEqual(run.returncode, 0, run.stdout.decode(errors='replace'))
        self.assertEqual(receipt['expected_counts'], dict(specification=1, library=1, runtime=1))
        self.assertEqual(self.git('config', 'core.autocrlf'), 'true')
        self.assertEqual(self.git('config', 'core.eol'), 'crlf')
        self.assertEqual(self.git('status', '--porcelain'), before)

    def test_snapshot_mutation_blocks_later_stages(self):
        self.fixture()
        self.write('Specification/tests/test_fixture.py', CASE + '\n    def test_write(self):\n        from pathlib import Path\n        Path("injected.py").write_text("unexpected")\n')
        self.git('add', 'Specification/tests/test_fixture.py')
        self.git('commit', '-qm', 'fixture mutation')
        run, receipt = self.launch()
        self.assertNotEqual(run.returncode, 0)
        self.assertEqual(receipt['status'], 'FAIL')
        self.assertNotIn('library', receipt['stages'])
        self.assertFalse((self.repo / 'Specification/injected.py').exists())

    def test_evidence_directory_not_overwritten(self):
        self.fixture()
        self.out.mkdir()
        marker = self.out / 'receipt.json'
        marker.write_bytes(b'{"prior":true}')
        run, _ = self.launch()
        self.assertNotEqual(run.returncode, 0)
        self.assertEqual(marker.read_bytes(), b'{"prior":true}')

    def test_checkout_temp_blocks_default_output_but_external_output_works(self):
        self.fixture()
        scratch = self.repo / 'scratch'
        scratch.mkdir()
        self.env.update(TMPDIR=str(scratch), TEMP=str(scratch), TMP=str(scratch))
        before = self.git('status', '--porcelain')
        run = subprocess.run([sys.executable, '-I', '-B', str(self.repo / 'verify.py')],
                             cwd=self.repo, env=self.env, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, check=False)
        self.assertNotEqual(run.returncode, 0)
        self.assertIn(b'default evidence output must be outside', run.stdout)
        self.assertEqual(list(scratch.iterdir()), [])
        run, receipt = self.launch()
        self.assertEqual(run.returncode, 0, run.stdout.decode(errors='replace'))
        self.assertTrue(all(Path(row['cwd']).is_relative_to(self.out)
                            for row in receipt['stages'].values()))
        self.assertEqual(list(scratch.iterdir()), [])
        self.assertEqual(self.git('status', '--porcelain'), before)

    def test_dirty_verifier_blocks_before_tests(self):
        self.fixture()
        self.write('verify.py', (self.repo / 'verify.py').read_bytes() + b'\n# edited\n')
        run, receipt = self.launch()
        self.assertNotEqual(run.returncode, 0)
        self.assertEqual((receipt['status'], receipt['stages']), ('BLOCKED', {}))


if __name__ == '__main__':
    unittest.main()
