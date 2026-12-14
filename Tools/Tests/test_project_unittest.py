"""Real Git and child-process checks for source-bound unit verification."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from Agent_Harness.git_source import SourceError
from Agent_Harness.verification import verify_project_unittest


class ProjectUnitVerificationTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.git('init', '-q')
        self.git('config', 'user.name', 'Fixture')
        self.git('config', 'user.email', 'fixture@example.invalid')
        self.git('config', 'commit.gpgsign', 'false')
        self.git('config', 'core.autocrlf', 'false')

    def git(self, *args):
        return subprocess.check_output(['git', '-C', str(self.root), *args], text=True).strip()

    def commit(self, body):
        (self.root / 'fixture_test.py').write_text('import unittest\n' + body, encoding='utf-8')
        self.git('add', 'fixture_test.py')
        self.git('commit', '-qm', 'fixture')
        return self.git('rev-parse', 'HEAD')

    def verify(self, commit, expected=1):
        return verify_project_unittest(self.root, commit, ['fixture_test.Test'], expected)

    def test_observed_pass_is_bound_to_commit(self):
        commit = self.commit('class Test(unittest.TestCase):\n    def test_ok(self): self.assertEqual(1, 1)\n')
        result, code = self.verify(commit)
        self.assertEqual((code, result['status'], result['commit'], result['tests'], result['exit']),
                         (0, 'PASS', commit, 1, 0))

    def test_failure_skip_expected_failure_and_wrong_count(self):
        cases = [('    def test_bad(self): self.fail()\n', 1, 'failures'),
                 ('    @unittest.skip("fixture")\n    def test_skip(self): pass\n', 1, 'skips'),
                 ('    @unittest.expectedFailure\n    def test_expected(self): self.fail()\n', 1, 'expected_failures'),
                 ('    def test_ok(self): pass\n', 2, None)]
        for body, expected, key in cases:
            with self.subTest(key=key):
                commit = self.commit('class Test(unittest.TestCase):\n' + body)
                result, code = self.verify(commit, expected)
                self.assertEqual((code, result['status']), (1, 'FAIL'))
                if key:
                    self.assertEqual(result[key], 1)
                else:
                    self.assertNotEqual(result['tests'], result['expected_tests'])

    def test_zero_exit_without_receipt_is_unverified(self):
        commit = self.commit('import os\nclass Test(unittest.TestCase):\n    def test_exit(self): os._exit(0)\n')
        result, code = self.verify(commit)
        self.assertEqual((code, result['status'], result['exit']), (2, 'UNVERIFIED', 0))

    def test_dirty_or_wrong_ref_prevents_execution(self):
        commit = self.commit('class Test(unittest.TestCase):\n    def test_ok(self): pass\n')
        with self.assertRaises(SourceError):
            self.verify('HEAD')
        (self.root / 'fixture_test.py').write_text('raise AssertionError("must not run")\n')
        with self.assertRaises(SourceError):
            self.verify(commit)

    def test_source_mutation_after_test_prevents_pass(self):
        commit = self.commit('from pathlib import Path\nclass Test(unittest.TestCase):\n'
                             '    def test_mutate(self): Path(__file__).write_text("changed\\n")\n')
        with self.assertRaises(SourceError):
            self.verify(commit)

    def test_invalid_selectors_and_counts_refused(self):
        commit = self.commit('class Test(unittest.TestCase):\n    def test_ok(self): pass\n')
        for selectors, count in (([], 1), (['-h'], 1), (['fixture_test.Test'], 0),
                                 (['fixture_test.Test'], True)):
            with self.subTest(selectors=selectors, count=count), self.assertRaises(SourceError):
                verify_project_unittest(self.root, commit, selectors, count)

    def test_overlapping_selectors_do_not_run_twice(self):
        commit = self.commit('from pathlib import Path\nclass Test(unittest.TestCase):\n'
                             '    def test_ok(self): Path("executed").touch()\n')
        receipt, code = verify_project_unittest(
            self.root, commit, ['fixture_test.Test', 'fixture_test.Test.test_ok'], 2)
        self.assertEqual((code, receipt['status']), (2, 'UNVERIFIED'))
        self.assertFalse((self.root / 'executed').exists())

    def test_distinct_ids_in_receipt(self):
        commit = self.commit('class Test(unittest.TestCase):\n'
                             '    def test_a(self): pass\n    def test_b(self): pass\n')
        receipt, code = self.verify(commit, 2)
        self.assertEqual(code, 0)
        self.assertEqual(receipt['test_ids'], ['fixture_test.Test.test_a', 'fixture_test.Test.test_b'])

    def test_cli_scope_and_execution(self):
        base = self.commit('class Test(unittest.TestCase):\n    def test_ok(self): pass\n')
        head = self.commit('class Test(unittest.TestCase):\n    def test_ok(self): self.assertTrue(True)\n')
        cli = Path(__file__).resolve().parents[1] / 'core.py'
        args = [sys.executable, '-B', str(cli), 'audit', '--repo', str(self.root),
                '--base-ref', base, '--ref', head]
        tests = ['--unit-test', 'fixture_test.Test', '--expected-tests']
        cases = ((['--allow-path', 'fixture_test.py'] + tests + ['1'], 0, 'PASS'),
                 (['--allow-path', 'fixture_test.py'] + tests + ['2'], 1, 'FAIL'),
                 (['--allow-path', 'other.py'] + tests + ['1'], 1, None),
                 (tests + ['1'], 2, None))
        for extra, code, status in cases:
            with self.subTest(extra=extra):
                child = subprocess.run(args + extra, capture_output=True, text=True)
                self.assertEqual(child.returncode, code, child.stdout + child.stderr)
                if status:
                    receipt = json.loads(child.stdout.splitlines()[-1])
                    self.assertEqual((receipt['status'], receipt['commit']), (status, head))
                    self.assertEqual(receipt['base'],base)
                    self.assertEqual(receipt['changed_paths'],['fixture_test.py'])
                    self.assertEqual(receipt['completion'],'NOT_RUN')
                else:
                    self.assertNotIn('"expected_tests"', child.stdout)
