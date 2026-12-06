import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from dataclasses import replace
from unittest.mock import patch

from context_plan import Profile, discover
from git_context import Approval, Binding, ReadBlocked, ReadRequest, read_context


class GitContextTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.git = str(Path(shutil.which('git')).absolute())
        self.root = Path(self.temp.name)
        self.core = self.repo('core', {'Specification/SPECIFICATION.md': b'canonical\n',
                                      'Standards/README.md': b'standards\n',
                                      'Standards/DEVELOPMENT.md': b'development\n'})
        self.demo = self.repo('demo', {'AGENTS.md': b'instructions\n', 'README.md': b'entry\n'})
        self.profile = Profile(('Core', 'Specification/SPECIFICATION.md'), 'Core', 'Standards',
                               (('Demo', ('AGENTS.md', 'README.md')),), ('PersonalProfile', 'PROFILE.md'))
        self.scope = (self.profile.canonical, ('Core', 'Standards/README.md'),
                      ('Core', 'Standards/DEVELOPMENT.md'), ('Demo', 'AGENTS.md'), ('Demo', 'README.md'))
        self.bindings = (self.binding('Core', self.core), self.binding('Demo', self.demo))
        self.expected = ReadRequest('task-1', 'code', 'Demo', discover(self.profile, 'code', target='Demo',
                                    allowed_sources=self.scope), self.bindings, False)
        self.grant = Approval(self.expected, 'grant-1', True)

    def command(self, root, *args):
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith('GIT_')}
        env.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull)
        return subprocess.run([self.git, '-C', str(root), *args], env=env, check=True,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout

    def repo(self, name, files):
        root = self.root / name
        root.mkdir()
        self.command(root, 'init', '-q', '-b', 'main', '--object-format=sha1')
        self.command(root, 'config', 'user.name', 'Fixture')
        self.command(root, 'config', 'user.email', 'fixture@example.invalid')
        self.command(root, 'config', 'core.autocrlf', 'false')
        self.command(root, 'remote', 'add', 'origin', 'https://example.invalid/' + name + '.git')
        for name, data in files.items():
            p = root / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)
        self.command(root, 'add', '.')
        self.command(root, 'commit', '-qm', 'fixture')
        return root

    def binding(self, alias, root):
        return Binding(alias, str(root), 'https://example.invalid/' + root.name + '.git',
                       'refs/heads/main', self.command(root, 'rev-parse', 'HEAD').decode().strip())

    def permit(self, request):
        return self.grant

    def read(self, **overrides):
        args = dict(task_id='task-1', bindings=self.bindings, allowed_sources=self.scope,
                    authorize=self.permit, git=self.git, target='Demo')
        args.update(overrides)
        return read_context(self.profile, 'code', **args)

    def rebind(self, bindings):
        self.bindings = bindings
        self.expected = replace(self.expected, bindings=bindings)
        self.grant = replace(self.grant, request=self.expected)

    def test_reads_exact_committed_bytes_not_worktree(self):
        (self.core / 'Specification/SPECIFICATION.md').write_text('uncommitted', encoding='utf-8')
        before = self.command(self.core, 'status', '--porcelain')
        docs = self.read()
        self.assertEqual(len(docs), 5)
        self.assertEqual(docs[0].content, 'canonical\n')
        self.assertEqual(docs[0].sha256, hashlib.sha256(b'canonical\n').hexdigest())
        self.assertEqual(docs[0].blob, self.command(self.core, 'rev-parse', 'HEAD:Specification/SPECIFICATION.md').decode().strip())
        self.assertEqual(self.command(self.core, 'status', '--porcelain'), before)
        self.assertNotIn('canonical\\n', repr(docs[0]))

    def test_blob_size_and_path_share_one_tree_read(self):
        from git_context import _Git
        real_run = _Git.run
        calls = []
        def observe(reader, root, *args, **kwargs):
            calls.append(args)
            return real_run(reader, root, *args, **kwargs)
        with patch.object(_Git, 'run', observe):
            docs = self.read()
        self.assertEqual(sum(args[:2] == ('ls-tree', '-lz') for args in calls), len(docs))
        self.assertFalse(any(args[:2] == ('cat-file', '-s') for args in calls))
        self.assertEqual(sum(args[:2] == ('cat-file', 'blob') for args in calls), len(docs))

    def test_empty_and_maximum_size_documents(self):
        for data in (b'', b'x' * 200000):
            with self.subTest(size=len(data)):
                self.change_document(data)
                self.assertEqual(self.read()[-1].content.encode('utf-8'), data)

    def test_size_observation_must_match_actual_blob(self):
        from git_context import _Git
        real_run = _Git.run
        def wrong_size(reader, root, *args, **kwargs):
            result = real_run(reader, root, *args, **kwargs)
            if args[:2] == ('ls-tree', '-lz') and args[-1] == 'README.md':
                import re
                return re.sub(rb'(blob [a-f0-9]{40} +)[0-9]+\t', rb'\g<1>1\t', result)
            return result
        with patch.object(_Git, 'run', wrong_size), self.assertRaisesRegex(ReadBlocked, 'DOCUMENT_IDENTITY_MISMATCH'):
            self.read()

    def test_missing_scope_blocks_before_git(self):
        with patch('git_context._Git') as reader, self.assertRaises(ValueError):
            self.read(allowed_sources=self.scope[:-1])
        reader.assert_not_called()

    def test_wrong_grant_and_inactive_block_before_git(self):
        for grant in (replace(self.grant, active=False), replace(self.grant, request=replace(self.expected, task_id='other')), None):
            with self.subTest(grant=grant), patch('git_context._Git') as reader, self.assertRaises(ReadBlocked):
                self.read(authorize=lambda _: grant)
            reader.assert_not_called()

    def test_authority_failure_is_redacted(self):
        def unavailable(_):
            raise OSError('private detail')
        with self.assertRaisesRegex(ReadBlocked, '^AUTHORITY_UNAVAILABLE$'):
            self.read(authorize=unavailable)

    def test_revoked_or_changed_grant_during_read(self):
        for grant in (replace(self.grant, active=False), replace(self.grant, grant_id='grant-2')):
            with self.subTest(grant=grant):
                calls = iter((self.grant, self.grant, grant))
                with self.assertRaisesRegex(ReadBlocked, 'AUTHORITY_CHANGED_OR_DENIED'):
                    self.read(authorize=lambda _: next(calls))

    def test_unapproved_extra_or_missing_alias(self):
        for bindings in (self.bindings[:1], self.bindings + (replace(self.bindings[1], alias='Other'),), self.bindings + self.bindings[:1]):
            with self.subTest(bindings=bindings), self.assertRaisesRegex(ReadBlocked, 'BINDING_SCOPE_MISMATCH'):
                self.read(bindings=bindings)

    def test_wrong_origin_blocks(self):
        self.command(self.core, 'remote', 'set-url', 'origin', 'https://example.invalid/other.git')
        with self.assertRaisesRegex(ReadBlocked, 'ORIGIN_MISMATCH'):
            self.read()

    def test_duplicate_origin_blocks(self):
        self.command(self.core, 'config', '--add', 'remote.origin.url', self.bindings[0].origin)
        with self.assertRaisesRegex(ReadBlocked, 'ORIGIN_MISMATCH'):
            self.read()

    def test_ref_change_blocks(self):
        self.command(self.core, 'commit', '--allow-empty', '-qm', 'advance')
        with self.assertRaisesRegex(ReadBlocked, 'LOCAL_REF_CHANGED'):
            self.read()

    def test_ref_change_after_last_document_blocks(self):
        calls = 0
        def permit(_):
            nonlocal calls
            calls += 1
            if calls == 7:
                self.command(self.demo, 'commit', '--allow-empty', '-qm', 'advance')
            return self.grant
        with self.assertRaisesRegex(ReadBlocked, 'LOCAL_REF_CHANGED'):
            self.read(authorize=permit)

    def test_wrong_root_blocks(self):
        self.rebind((replace(self.bindings[0], root=str(self.core / 'Specification')), self.bindings[1]))
        with self.assertRaisesRegex(ReadBlocked, 'REPOSITORY_ROOT_MISMATCH'):
            self.read()

    def test_same_repository_alias_collision(self):
        self.rebind((self.bindings[0], replace(self.bindings[0], alias='Demo')))
        with self.assertRaisesRegex(ReadBlocked, 'REPOSITORY_ALIAS_COLLISION'):
            self.read()

    def test_linked_worktree_alias_collision(self):
        linked = self.root / 'linked'
        self.command(self.core, 'worktree', 'add', '-q', '--detach', str(linked), 'HEAD')
        self.rebind((self.bindings[0], replace(self.bindings[0], alias='Demo', root=str(linked))))
        with self.assertRaisesRegex(ReadBlocked, 'REPOSITORY_ALIAS_COLLISION'):
            self.read()

    def change_document(self, data):
        (self.demo / 'README.md').write_bytes(data)
        self.command(self.demo, 'add', 'README.md')
        self.command(self.demo, 'commit', '-qm', 'change')
        self.rebind((self.bindings[0], self.binding('Demo', self.demo)))

    def test_missing_tracked_document_blocks(self):
        self.command(self.demo, 'rm', 'README.md')
        (self.demo / 'README.md').write_bytes(b'not tracked')
        self.command(self.demo, 'commit', '-qm', 'remove')
        self.rebind((self.bindings[0], self.binding('Demo', self.demo)))
        with self.assertRaisesRegex(ReadBlocked, 'NOT_A_REGULAR_TRACKED_DOCUMENT'):
            self.read()

    def test_symlink_git_mode_blocks_without_os_symlink(self):
        sha = self.command(self.demo, 'rev-parse', 'HEAD:README.md').decode().strip()
        self.command(self.demo, 'update-index', '--cacheinfo', '120000,' + sha + ',README.md')
        self.command(self.demo, 'commit', '-qm', 'symlink mode')
        self.rebind((self.bindings[0], self.binding('Demo', self.demo)))
        with self.assertRaisesRegex(ReadBlocked, 'NOT_A_REGULAR_TRACKED_DOCUMENT'):
            self.read()

    def test_oversize_and_binary_documents_block(self):
        for data, reason in ((b'x' * 200001, 'DOCUMENT_SIZE_LIMIT'), (b'\xff', 'DOCUMENT_NOT_UTF8'), (b'a\x00b', 'DOCUMENT_IDENTITY_MISMATCH')):
            with self.subTest(reason=reason):
                self.change_document(data)
                with self.assertRaisesRegex(ReadBlocked, reason):
                    self.read()

    def test_invalid_ref_and_executable_block(self):
        for ref in ('HEAD', 'refs/heads/main~1', 'refs/heads/main//x'):
            with self.subTest(ref=ref), self.assertRaisesRegex(ReadBlocked, 'INVALID_READ_BINDINGS'):
                self.read(bindings=(replace(self.bindings[0], ref=ref), self.bindings[1]))
        with self.assertRaisesRegex(ReadBlocked, 'GIT_UNAVAILABLE'):
            self.read(git='git')

    def test_environment_git_override_ignored(self):
        with patch.dict(os.environ, {'GIT_DIR': str(self.demo / '.git'), 'GIT_WORK_TREE': str(self.demo),
                                    'GIT_CONFIG_COUNT': '1', 'GIT_CONFIG_KEY_0': 'remote.origin.url',
                                    'GIT_CONFIG_VALUE_0': 'https://example.invalid/wrong.git'}):
            self.assertEqual(self.read()[0].content, 'canonical\n')

    def test_remote_tracking_ref_is_local_snapshot(self):
        b = self.bindings[0]
        ref = 'refs/remotes/origin/main'
        self.command(self.core, 'update-ref', ref, b.revision)
        self.rebind((replace(b, ref=ref), self.bindings[1]))
        self.assertEqual(self.read()[0].ref, ref)

    def test_private_context_requires_separate_approved_binding(self):
        private = self.repo('personal', {'PROFILE.md': b'personal fixture\n'})
        scope = self.scope + (self.profile.private_context,)
        bindings = self.bindings + (self.binding('PersonalProfile', private),)
        request = replace(self.expected, sources=discover(self.profile, 'code', target='Demo', allowed_sources=scope,
                          user_context=True), bindings=bindings, private_context=True)
        grant = replace(self.grant, request=request)
        docs = self.read(allowed_sources=scope, bindings=bindings, user_context=True, authorize=lambda _: grant)
        self.assertEqual(docs[-1].content, 'personal fixture\n')
        with self.assertRaisesRegex(ReadBlocked, 'AUTHORITY_CHANGED_OR_DENIED'):
            self.read(allowed_sources=scope, bindings=bindings, user_context=True)


if __name__ == '__main__':
    unittest.main()
