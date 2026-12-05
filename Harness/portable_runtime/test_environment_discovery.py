from pathlib import Path
import tempfile
import os
import stat
from types import SimpleNamespace
import subprocess
import sys
import venv
import unittest
from unittest.mock import patch
from environment_discovery import DiscoveryBlocked, discover_prepared


class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()

    def slot(self, name, windows=True, complete=True):
        folder = self.root / name
        exe = folder / ('Scripts/python.exe' if windows else 'bin/python')
        exe.parent.mkdir(parents=True)
        (folder / 'pyvenv.cfg').write_text('home = fixture\n')
        if complete:
            exe.write_bytes(b'not executable; discovery must not run it')
        return exe

    def find(self, **kwargs):
        options = dict(fixed=('.build_venv',), versioned='_project/build/.envs', windows=True)
        options.update(kwargs)
        result = discover_prepared(self.root, **options)
        self.assertEqual(result.execution, 'NOT_RUN')
        return result

    def test_changed_python_version_and_alternate_root(self):
        old = self.slot('_project/build/.envs/cpython-3.14.9-manual')
        new = self.slot('_project/build/.envs/cpython-3.15.12-manual')
        self.assertEqual(self.find().candidates, (new, old))
        with tempfile.TemporaryDirectory() as other:
            root = Path(other).resolve()
            exe = root / 'local' / 'bin' / 'python'
            exe.parent.mkdir(parents=True)
            exe.touch()
            (root / 'local' / 'pyvenv.cfg').touch()
            result = discover_prepared(root, fixed=('local',), windows=False)
            self.assertEqual(result.candidates, (exe,))

    def test_numeric_version_sort_is_only_discovery_order(self):
        older = self.slot('_project/build/.envs/cpython-3.15.2-manual')
        newer = self.slot('_project/build/.envs/cpython-3.15.10-manual')
        self.assertEqual(self.find().candidates, (newer, older))

    def test_preserves_fixed_slot_and_other_candidates(self):
        fixed = self.slot('.build_venv')
        other = self.slot('_project/build/.envs/cpython-3.15.0-next')
        before = fixed.read_bytes()
        self.assertEqual(self.find().candidates, (fixed, other))
        self.assertEqual(fixed.read_bytes(), before)

    def test_missing_and_incomplete_not_accepted(self):
        self.assertEqual(self.find().candidates, ())
        missing = self.slot('.build_venv', complete=False)
        valid = self.slot('_project/build/.envs/cpython-3.14.0-ready')
        result = self.find()
        self.assertEqual((result.candidates, result.incomplete), ((valid,), 1))
        self.assertFalse(missing.exists())

    def test_duplicate_slot_removed(self):
        exe = self.slot('.build_venv')
        self.assertEqual(self.find(fixed=('.build_venv', '.build_venv')).candidates, (exe,))

    def test_oversized_directory_blocks_not_truncates(self):
        group = self.root / '_project/build/.envs'
        group.mkdir(parents=True)
        for i in range(3):
            (group / str(i)).touch()
        with self.assertRaisesRegex(DiscoveryBlocked, 'INVENTORY_LIMIT'):
            self.find(limit=2)

    def test_total_slot_limit(self):
        self.slot('.build_venv')
        self.slot('_project/build/.envs/cpython-3.14.0-ready')
        with self.assertRaisesRegex(DiscoveryBlocked, 'INVENTORY_LIMIT'):
            self.find(limit=1)

    def test_traversal_and_absolute_contract_rejected(self):
        for bad in ('../elsewhere', '/outside', 'C:/outside', 'a\\b', 'a//b', 'a/./b', 'a.', 'NUL', 'a/COM1.txt'):
            with self.subTest(bad=bad), self.assertRaisesRegex(DiscoveryBlocked, 'INVALID_RELATIVE_PATH'):
                self.find(fixed=(bad,))

    def test_symlink_folder_and_launcher_block(self):
        if os.name == 'nt':
            from environment_discovery import _plain
            with patch.object(Path, 'lstat', return_value=SimpleNamespace(st_mode=stat.S_IFDIR, st_file_attributes=1024)):
                with self.assertRaisesRegex(DiscoveryBlocked, 'UNSAFE_ENVIRONMENT_PATH'):
                    _plain(self.root, True)
            with patch.object(Path, 'lstat', return_value=SimpleNamespace(st_mode=stat.S_IFREG, st_file_attributes=1024)):
                with self.assertRaisesRegex(DiscoveryBlocked, 'UNSAFE_ENVIRONMENT_PATH'):
                    _plain(self.root, False)
            return
        real = self.slot('actual')
        alias = self.root / '.build_venv'
        alias.symlink_to(real.parent.parent, target_is_directory=True)
        with self.assertRaisesRegex(DiscoveryBlocked, 'UNSAFE_ENVIRONMENT_PATH'):
            self.find()
        alias.unlink()
        candidate = self.slot('.build_venv')
        candidate.unlink()
        candidate.symlink_to(real)
        with self.assertRaisesRegex(DiscoveryBlocked, 'UNSAFE_ENVIRONMENT_PATH'):
            self.find()

    def test_non_directory_and_unreadable_inventory_block(self):
        (self.root / '.build_venv').touch()
        with self.assertRaisesRegex(DiscoveryBlocked, 'UNEXPECTED_PATH_TYPE'):
            self.find()
        (self.root / '.build_venv').unlink()
        (self.root / '_project/build/.envs').mkdir(parents=True)
        with patch.object(Path, 'iterdir', side_effect=PermissionError):
            with self.assertRaisesRegex(DiscoveryBlocked, 'DISCOVERY_UNVERIFIED'):
                self.find()

    def test_real_existing_venv_without_install(self):
        folder = self.root / 'portable-env'
        venv.EnvBuilder(with_pip=False, symlinks=False).create(folder)
        windows = sys.platform == 'win32'
        result = self.find(fixed=('portable-env',), versioned=None, windows=windows)
        self.assertEqual(result.candidates, (folder / ('Scripts/python.exe' if windows else 'bin/python'),))
        # Only execute the interpreter created in this trusted temporary fixture.
        probe = subprocess.run([str(result.candidates[0]), '-I', '-B', '-c',
                                'import sys; print(sys.prefix != sys.base_prefix); print(sys.version.split()[0])'],
                               capture_output=True, text=True, check=True, timeout=10)
        self.assertEqual(probe.stdout.splitlines(), ['True', sys.version.split()[0]])

    def test_read_only_no_subprocess(self):
        self.slot('.build_venv')
        before = {p.relative_to(self.root): p.read_bytes() for p in self.root.rglob('*') if p.is_file()}
        with patch('subprocess.Popen', side_effect=AssertionError('unexpected execution')):
            self.find()
        after = {p.relative_to(self.root): p.read_bytes() for p in self.root.rglob('*') if p.is_file()}
        self.assertEqual(before, after)


if __name__ == '__main__':
    unittest.main()
