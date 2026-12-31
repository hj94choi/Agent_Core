"""Check isolated Unicode staging without loading a binary from a test fixture."""

from hashlib import sha256
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from Agent_Harness.feedback_runtime import stage_unicode_extension
from Agent_Harness.unittest_runner import only_when


class UnicodeStaging(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.runner = self.root / "runner"
        self.runner.mkdir()
        exe = self.root / "host" / "python.exe"
        self.source = exe.parent / "DLLs" / "unicodedata.pyd"
        self.source.parent.mkdir(parents=True)
        exe.touch()
        self.body = b"reviewed extension fixture"
        self.source.write_bytes(self.body)
        self.pin = sha256(self.body).hexdigest()
        interpreter = patch.object(sys, "executable", str(exe))
        interpreter.start()
        self.addCleanup(interpreter.stop)

    def stage(self):
        return stage_unicode_extension(self.runner, expected_sha256=self.pin)

    def test_copies_only_the_reviewed_extension(self):
        self.source.with_name("unrelated.pyd").write_bytes(b"other")
        (self.root / "unicodedata.pyd").write_bytes(b"project copy")
        out = self.stage()
        self.assertEqual(list(self.runner.iterdir()), [out])
        self.assertEqual(out.name, "unicodedata.pyd")
        self.assertEqual(out.read_bytes(), self.body)
        self.assertFalse(out.samefile(self.source))

    def test_wrong_digest_or_missing_source_leaves_no_extension(self):
        self.source.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            self.stage()
        self.source.unlink()
        with self.assertRaises(OSError):
            self.stage()
        self.assertEqual(list(self.runner.iterdir()), [])

    def test_existing_destination_is_not_replaced(self):
        target = self.runner / self.source.name
        target.write_bytes(b"occupied")
        with self.assertRaises(FileExistsError):
            self.stage()
        self.assertEqual(target.read_bytes(), b"occupied")

    def test_rejects_linked_source_even_with_matching_contents(self):
        alias = self.source.with_name("alias.pyd")
        alias.hardlink_to(self.source)
        with self.assertRaises(ValueError):
            self.stage()
        self.assertEqual(list(self.runner.iterdir()), [])

    def test_requires_a_resolved_runner(self):
        with self.assertRaises(ValueError):
            stage_unicode_extension(self.runner / "..", expected_sha256=self.pin)
        self.assertFalse((self.root / self.source.name).exists())


@only_when(sys.platform == "win32" and sys.version_info[:2] == (3, 12)
           and (Path(sys.executable).resolve().parent / "DLLs" / "unicodedata.pyd").is_file(),
           "Standard Windows CPython 3.12 layout")
class WindowsUnicode(unittest.TestCase):
    def test_installed_extension_matches_active_interpreter(self):
        import unicodedata

        module = Path(unicodedata.__file__).resolve()
        source = Path(sys.executable).resolve().parent / "DLLs" / "unicodedata.pyd"
        self.assertTrue(source.samefile(module))
        with tempfile.TemporaryDirectory() as tmp:
            pin = sha256(module.read_bytes()).hexdigest()
            path = stage_unicode_extension(Path(tmp).resolve(), expected_sha256=pin)
            self.assertEqual(sha256(path.read_bytes()).hexdigest(), pin)
