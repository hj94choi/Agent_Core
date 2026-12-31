"""Check release selection, signer binding and independence from the installed DLL."""

from hashlib import sha256
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from Agent_Harness import feedback_release as release
from Agent_Harness.feedback_runtime import stage_unicode_extension
from Agent_Harness.unittest_runner import only_when


class ReleaseTests(unittest.TestCase):
    version = (3, 13, 3)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.runner = self.root / "runner"
        self.runner.mkdir()
        self.exe = self.root / "python.exe"
        self.exe.touch()
        self.dll = self.root / "DLLs" / "unicodedata.pyd"
        self.dll.parent.mkdir()
        self.dll.write_bytes(b"updated")
        self.cache = self.root / "cache"
        self.package = self.add_package("a", "3.13.3150.0")

    def add_package(self, token, version):
        guid = "{00000000-0000-0000-0000-" + token * 12 + "}"
        package = self.cache / (guid + "v" + version) / "lib.msi"
        package.parent.mkdir(parents=True)
        package.write_bytes(b"release")
        return package

    def test_requires_a_unique_matching_cache_entry(self):
        self.add_package("b", "3.12.10150.0")
        self.assertEqual(release._installer(self.cache, self.version), self.package)
        with self.assertRaises(ValueError):
            release._installer(self.cache, (3, 13, 4))
        self.add_package("c", "3.13.3150.0")
        with self.assertRaises(ValueError):
            release._installer(self.cache, self.version)

    def test_snapshot_rejects_link_empty_oversize_and_relative_cache(self):
        with self.assertRaises(ValueError):
            release._local(Path("."))
        with self.assertRaises(ValueError):
            release._regular(self.package, 2)
        with self.assertRaises(ValueError):
            release._regular(self.exe, 20)
        (self.root / "alias").hardlink_to(self.package)
        with self.assertRaises(ValueError):
            release._regular(self.package, 20)

    def extract(self, directory, package, version):
        self.assertEqual(version, "3.13.3")
        self.assertFalse(self.package.samefile(package))
        self.assertEqual(package.read_bytes(), b"release")
        pyd = directory / self.dll.name
        pyd.write_bytes(b"updated")
        return pyd

    def digest(self):
        return release._release_digest(self.runner, self.exe, self.package, self.version)

    def test_update_uses_independent_reference_and_cleans_up(self):
        with patch.object(release, "_publisher", return_value="same"), \
                patch.object(release, "_extract", self.extract), patch.object(sys, "executable", str(self.exe)):
            digest = self.digest()
            self.assertEqual(digest, sha256(b"updated").hexdigest())
            self.assertEqual(list(self.runner.iterdir()), [])
            target = stage_unicode_extension(self.runner, expected_sha256=digest)
            self.assertEqual(target.read_bytes(), b"updated")
            self.assertEqual(list(self.runner.iterdir()), [target])

    def test_local_replacement_cannot_authorize_itself(self):
        with patch.object(release, "_publisher", return_value="same"), \
                patch.object(release, "_extract", self.extract), patch.object(sys, "executable", str(self.exe)):
            self.dll.write_bytes(b"unreviewed")
            with self.assertRaisesRegex(ValueError, "Unverified"):
                stage_unicode_extension(self.runner, expected_sha256=self.digest())
        self.assertEqual(list(self.runner.iterdir()), [])

    def test_rejects_untrusted_installer_before_read_and_different_extension_signer(self):
        with patch.object(release, "_extract") as extract:
            for outcome in (["host", "other"], ["host", ValueError("unsigned")]):
                with patch.object(release, "_publisher", side_effect=outcome), self.assertRaises(ValueError):
                    self.digest()
            extract.assert_not_called()
        with patch.object(release, "_publisher", side_effect=["host", "host", "other"]), \
                patch.object(release, "_extract", self.extract), self.assertRaises(ValueError):
            self.digest()
        self.assertEqual(list(self.runner.iterdir()), [])

    def test_rejects_changed_snapshot_and_extraction_timeout(self):
        def changed(directory, package, version):
            result = self.extract(directory, package, version)
            package.write_bytes(b"changed")
            return result

        with patch.object(release, "_publisher", return_value="same"):
            with patch.object(release, "_extract", changed), self.assertRaises(ValueError):
                self.digest()
            with patch.object(release, "_extract", side_effect=subprocess.TimeoutExpired("expand", 4)), \
                    self.assertRaises(subprocess.TimeoutExpired):
                self.digest()
        self.assertEqual(list(self.runner.iterdir()), [])

    def test_publisher_name_alone_cannot_authorize_a_new_chain(self):
        for chain in ([], [("Python Software Foundation", "leaf")] + [("Test", "unknown")] * 3):
            with patch.object(release, "_signer", return_value=chain), self.assertRaises(ValueError):
                release._publisher(self.package)

    @only_when(sys.platform == "win32", "Windows trust API")
    def test_windows_rejects_unsigned_file(self):
        with self.assertRaisesRegex(ValueError, "Untrusted Windows signature"):
            release._publisher(self.package)
