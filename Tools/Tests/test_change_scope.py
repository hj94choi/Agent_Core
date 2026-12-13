"""Regression checks for exact committed change boundaries using real Git trees."""

from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

from Agent_Harness.git_source import SourceError, check_change_scope


class ChangeScopeTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.git('init', '-q')
        self.git('config', 'user.name', 'Scope fixture')
        self.git('config', 'user.email', 'scope@example.invalid')
        self.git('config', 'commit.gpgsign', 'false')
        self.git('config', 'core.autocrlf', 'false')
        self.write('project_window.py', 'requested\n')
        self.write('chat_window.py', 'accepted\n')
        self.base = self.commit()

    def git(self, *args):
        return subprocess.check_output(['git', '-C', str(self.root), *args], text=True).strip()

    def write(self, path, content):
        (self.root / path).write_text(content, encoding='utf-8')

    def commit(self):
        self.git('add', '-A')
        self.git('commit', '-qm', 'fixture')
        return self.git('rev-parse', 'HEAD')

    def test_wrong_window_rejected_and_requested_window_accepted(self):
        self.write('chat_window.py', 'unrequested\n')
        wrong = self.commit()
        self.assertEqual(check_change_scope(self.root, self.base, wrong, ['project_window.py']),
                         (('chat_window.py',), ('chat_window.py',)))
        self.write('chat_window.py', 'accepted\n')
        self.write('project_window.py', 'fixed\n')
        fixed = self.commit()
        self.assertEqual(check_change_scope(self.root, self.base, fixed, ['project_window.py']),
                         (('project_window.py',), ()))

    def test_rename_checks_both_paths(self):
        self.git('mv', 'chat_window.py', 'renamed.py')
        head = self.commit()
        self.assertEqual(check_change_scope(self.root, self.base, head, ['renamed.py'])[1],
                         ('chat_window.py',))

    def test_nonpython_deletion_and_mode_change_are_visible(self):
        self.write('settings.json', '{}')
        baseline = self.commit()
        (self.root / 'settings.json').unlink()
        self.git('update-index', '--chmod=+x', 'chat_window.py')
        self.git('add', '-u', '--', 'settings.json')
        self.git('commit', '-qm', 'mode and deletion')
        head = self.git('rev-parse', 'HEAD')
        self.assertEqual(check_change_scope(self.root, baseline, head, ['project_window.py'])[1],
                         ('chat_window.py', 'settings.json'))

    def test_exact_case_and_no_glob(self):
        self.write('chat_window.py', 'changed\n')
        head = self.commit()
        for allowed in (['CHAT_WINDOW.py'], ['*.py']):
            self.assertEqual(check_change_scope(self.root, self.base, head, allowed)[1],
                             ('chat_window.py',))

    def test_moving_refs_and_invalid_paths_rejected(self):
        for base, allowed in [('HEAD', ['chat_window.py']), (self.base, []),
                              (self.base, ['../chat_window.py']), (self.base, ['/chat_window.py']),
                              (self.base, ['a//b']), (self.base, ['a\\b'])]:
            with self.subTest(base=base, allowed=allowed), self.assertRaises(SourceError):
                check_change_scope(self.root, base, self.base, allowed)

    def test_only_committed_scope_and_no_checkout_mutation(self):
        self.write('project_window.py', 'changed\n')
        head = self.commit()
        self.write('chat_window.py', 'dirty\n')
        before = self.git('status', '--porcelain')
        self.assertEqual(check_change_scope(self.root, self.base, head, ['project_window.py'])[1], ())
        self.assertEqual(self.git('status', '--porcelain'), before)
        self.assertEqual((self.root / 'chat_window.py').read_text(), 'dirty\n')

    def test_no_change_is_only_empty_scope(self):
        self.assertEqual(check_change_scope(self.root, self.base, self.base, ['project_window.py']), ((), ()))


if __name__ == '__main__':
    unittest.main()
