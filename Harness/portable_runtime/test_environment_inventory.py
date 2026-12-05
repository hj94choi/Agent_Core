import hashlib
import os
import stat
from types import SimpleNamespace
from unittest.mock import patch
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import venv
from environment_inventory import (InventoryBlocked, compare_pins, installed_pins, verify_artifact, verify_offline_artifacts)


class InventoryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()

    def package(self, folder, name, version):
        path = self.root / (folder + '.dist-info')
        path.mkdir()
        (path / 'METADATA').write_text(f'Metadata-Version: 2.1\nName: {name}\nVersion: {version}\n\n')
        return path

    def test_actual_metadata_exact_normalized_pins(self):
        self.package('example_a-1', 'Example_A', '1')
        self.package('example_b-2', 'example-b', '2')
        rows = installed_pins([self.root])
        self.assertEqual(rows, (('example-a', '1'), ('example-b', '2')))
        self.assertEqual(compare_pins([('example-b', '2'), ('example.a', '1')], rows), compare_pins(rows, rows))

    def test_missing_extra_or_wrong_version(self):
        self.package('a-1', 'a', '1')
        rows = installed_pins([self.root])
        for wanted in ([], [('a','2')], [('a','1'), ('b','1')]):
            with self.subTest(wanted=wanted), self.assertRaisesRegex(InventoryBlocked, 'INVENTORY_MISMATCH'):
                compare_pins(wanted, rows)

    def test_duplicate_normalized_distribution(self):
        self.package('a_b-1', 'a_b', '1')
        self.package('a.b-1', 'a.b', '1')
        with self.assertRaisesRegex(InventoryBlocked, 'DUPLICATE'):
            installed_pins([self.root])

    def test_duplicate_expected_pin(self):
        with self.assertRaisesRegex(InventoryBlocked, 'DUPLICATE'):
            compare_pins([('a_b','1'), ('a-b','1')], [])

    def test_invalid_pin_shape(self):
        for rows in (None, ['ab'], [('a',)], [('a','1')]*4097):
            with self.subTest(kind=type(rows)), self.assertRaisesRegex(InventoryBlocked, 'INVALID_INVENTORY_ROWS'):
                compare_pins(rows, [])

    def test_bad_metadata_and_legacy(self):
        path = self.package('bad-1', 'bad', '1')
        (path/'METADATA').write_text('Name: bad\n')
        with self.assertRaisesRegex(InventoryBlocked, 'INVALID_PACKAGE_METADATA'):
            installed_pins([self.root])
        (path/'METADATA').write_text('Name: bad\nVersion: 1\n')
        (self.root/'other.egg-info').mkdir()
        with self.assertRaisesRegex(InventoryBlocked, 'LEGACY_METADATA'):
            installed_pins([self.root])

    def test_metadata_symlink_and_size(self):
        path = self.package('a-1','a','1') / 'METADATA'
        other = self.root/'other'
        if os.name == 'nt':
            from environment_inventory import _plain
            with patch.object(Path, 'lstat', return_value=SimpleNamespace(st_mode=stat.S_IFREG, st_file_attributes=1024)):
                with self.assertRaisesRegex(InventoryBlocked, 'UNSAFE_INVENTORY_PATH'):
                    _plain(path)
        else:
            path.rename(other)
            path.symlink_to(other)
            with self.assertRaisesRegex(InventoryBlocked, 'UNSAFE_INVENTORY_PATH'):
                installed_pins([self.root])
            path.unlink()
        path.write_bytes(b'x'*(1024*1024+1))
        with self.assertRaisesRegex(InventoryBlocked, 'METADATA_LIMIT'):
            installed_pins([self.root])

    def test_inventory_bound(self):
        self.package('a-1','a','1')
        self.package('b-1','b','1')
        with self.assertRaisesRegex(InventoryBlocked, 'INVENTORY_LIMIT'):
            installed_pins([self.root], limit=1)

    def test_valid_and_corrupted_artifact(self):
        path = self.root/'cached.whl'
        path.write_bytes(b'fixture')
        expected = hashlib.sha256(b'fixture').hexdigest()
        self.assertEqual(verify_artifact(self.root, path.name, expected), expected)
        path.write_bytes(b'damaged')
        with self.assertRaisesRegex(InventoryBlocked, 'HASH_MISMATCH'):
            verify_artifact(self.root, path.name, expected)
        self.assertEqual(path.read_bytes(), b'damaged')

    def test_offline_missing_traversal_and_size(self):
        expected = hashlib.sha256(b'fixture').hexdigest()
        with self.assertRaisesRegex(InventoryBlocked, 'OFFLINE_ARTIFACT_MISSING'):
            verify_artifact(self.root, 'missing.whl', expected)
        for name in ('../cached.whl', 'a/b', 'CON.whl', 'a.'):
            with self.subTest(name=name), self.assertRaisesRegex(InventoryBlocked, 'INVALID_ARTIFACT'):
                verify_artifact(self.root, name, expected)
        (self.root/'cached.whl').write_bytes(b'fixture')
        with self.assertRaisesRegex(InventoryBlocked, 'SIZE_LIMIT'):
            verify_artifact(self.root, 'cached.whl', expected, max_bytes=2)

    def test_cache_symlink(self):
        path = self.root/'actual.whl'
        path.write_bytes(b'fixture')
        if os.name == 'nt':
            from environment_inventory import _plain
            with patch.object(Path, 'lstat', return_value=SimpleNamespace(st_mode=stat.S_IFREG, st_file_attributes=1024)):
                with self.assertRaisesRegex(InventoryBlocked, 'UNSAFE_INVENTORY_PATH'):
                    _plain(path)
        else:
            (self.root/'alias.whl').symlink_to(path)
            with self.assertRaisesRegex(InventoryBlocked, 'UNSAFE_INVENTORY_PATH'):
                verify_artifact(self.root, 'alias.whl', hashlib.sha256(b'fixture').hexdigest())

    def offline_fixture(self):
        pins = [('Example_A', '1'), ('example-b', '2')]
        records = []
        for name, version in pins:
            filename = f'{name}-{version}-py3-none-any.whl'
            data = (name + version).encode('ascii')
            (self.root / filename).write_bytes(data)
            records.append((name, version, filename, hashlib.sha256(data).hexdigest(), len(data)))
        return pins, records

    def test_offline_complete_two_roots_same_plan(self):
        pins, records = self.offline_fixture()
        opts = dict(compatible=lambda name, version, filename: filename.endswith('-py3-none-any.whl'))
        first = verify_offline_artifacts(self.root, pins, records, **opts)
        self.assertEqual(first['status'], 'CACHE_MATCHES_EXPECTATIONS')
        self.assertEqual(first['inventory_sha256'], compare_pins(pins, pins))
        self.assertEqual((first['execution'], first['authority']), ('NOT_RUN', 'UNVERIFIED'))
        other = self.root / 'another cache'
        other.mkdir()
        for _, _, filename, _, _ in records:
            (other / filename).write_bytes((self.root / filename).read_bytes())
        # Unlisted files are not selected by the plan.
        (other / 'unlisted.whl').write_bytes(b'other')
        self.assertEqual(first, verify_offline_artifacts(other, pins[::-1], records[::-1], **opts))

    def test_offline_missing_extra_or_duplicate_pins_block_before_read(self):
        pins, records = self.offline_fixture()
        with patch('environment_inventory.verify_artifact', side_effect=AssertionError('unexpected read')):
            for rows in (records[:1], records + [('c', '1', 'c.whl', 'a'*64, 1)],
                         [records[0], ('example.a','1','other.whl','b'*64,1)],
                         [records[0], ('example-b','3','other.whl','b'*64,1)]):
                with self.subTest(rows=rows), self.assertRaises(InventoryBlocked):
                    verify_offline_artifacts(self.root, pins, rows, compatible=lambda *args: True)

    def test_offline_native_compatibility_required_before_read(self):
        pins, records = self.offline_fixture()
        def unknown(*args):
            raise ValueError('native evaluator unavailable')
        with patch('environment_inventory.verify_artifact', side_effect=AssertionError('unexpected read')):
            for evaluator, reason in ((lambda *args: False, 'WHEEL_INCOMPATIBLE'),
                                      (lambda *args: None, 'WHEEL_COMPATIBILITY_UNVERIFIED'),
                                      (unknown, 'WHEEL_COMPATIBILITY_UNVERIFIED')):
                with self.subTest(reason=reason), self.assertRaisesRegex(InventoryBlocked, reason):
                    verify_offline_artifacts(self.root, pins, records, compatible=evaluator)

    def test_offline_missing_and_corrupt_cache_do_not_change_files(self):
        pins, records = self.offline_fixture()
        path = self.root / records[1][2]
        path.unlink()
        with self.assertRaisesRegex(InventoryBlocked, 'OFFLINE_ARTIFACT_MISSING'):
            verify_offline_artifacts(self.root, pins, records, compatible=lambda *args: True)
        self.assertFalse(path.exists())
        path.write_bytes(b'x'*records[1][4])
        before = path.read_bytes()
        with self.assertRaisesRegex(InventoryBlocked, 'HASH_MISMATCH'):
            verify_offline_artifacts(self.root, pins, records, compatible=lambda *args: True)
        self.assertEqual(path.read_bytes(), before)

    def test_offline_invalid_filenames_hashes_and_limits(self):
        pins, records = self.offline_fixture()
        name, version, filename, digest, maximum = records[0]
        invalid = [(name,version,f,digest,maximum) for f in ('../a.whl','CON.whl','a.zip',records[1][2].upper())]
        invalid += [(name,version,filename,'bad',maximum), (name,version,filename,digest,True),
                    (name,version,filename,digest,0), (name,version,filename,digest,256*1024*1024+1)]
        with patch('environment_inventory.verify_artifact', side_effect=AssertionError('unexpected read')):
            for row in invalid:
                with self.subTest(row=row), self.assertRaisesRegex(InventoryBlocked, 'INVALID_OFFLINE_ARTIFACT'):
                    verify_offline_artifacts(self.root, pins, [row, records[1]], compatible=lambda *args: True)
            with self.assertRaisesRegex(InventoryBlocked, 'INVALID_OFFLINE_CONTRACT'):
                verify_offline_artifacts(self.root, pins, records*65, compatible=lambda *args: True)
            many = [(f'p{i}', '1', f'p{i}.whl', 'a'*64, 256*1024*1024) for i in range(9)]
            with self.assertRaisesRegex(InventoryBlocked, 'OFFLINE_ARTIFACT_BUDGET'):
                verify_offline_artifacts(self.root, [(r[0],r[1]) for r in many], many, compatible=lambda *args: True)

    def test_offline_empty_exact_inventory(self):
        result = verify_offline_artifacts(self.root, [], [], compatible=lambda *args: False)
        self.assertEqual(result['artifacts'], ())
        self.assertEqual(result['inventory_sha256'], compare_pins([], []))
        self.assertEqual(result['authority'], 'UNVERIFIED')

    def test_two_actual_venvs_without_install(self):
        module = Path(__file__).with_name('environment_inventory.py').resolve()
        script = ('import runpy; m=runpy.run_path(' + repr(str(module)) + '); '
                  'print(m["current_venv_pins"]())')
        for folder in ('first env', 'second env'):
            root = self.root/folder
            venv.EnvBuilder(with_pip=False, symlinks=False).create(root)
            exe = root/('Scripts/python.exe' if sys.platform == 'win32' else 'bin/python')
            result = subprocess.run([str(exe), '-I', '-B', '-c', script], capture_output=True, text=True, timeout=10, check=True)
            self.assertEqual(result.stdout.strip(), '()')
            cfg = root/'pyvenv.cfg'
            cfg.write_text(cfg.read_text().replace('include-system-site-packages = false', 'include-system-site-packages = true'))
            result = subprocess.run([str(exe), '-I', '-B', '-c', script], capture_output=True, text=True, timeout=10)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('SYSTEM_SITE_PACKAGES_NOT_EXCLUDED', result.stderr)


if __name__ == '__main__':
    unittest.main()
