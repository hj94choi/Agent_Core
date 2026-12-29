"""Exercise the offline refresh in temporary homes with a real bare mirror."""

from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
from shutil import copytree
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from Tools import sync_desktop as sync


def git(mirror, *args, data=b""):
    return subprocess.run(["git", "--git-dir", str(mirror), "-c", "core.ignorecase=false",
                           "-c", "user.name=Fixture", "-c", "user.email=test@example.org", *args],
                          input=data, capture_output=True, check=True).stdout.decode().strip()


class DesktopRefresh(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Construct Git blobs without checking out case collisions, executable code or links.
        tmp = TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.seed = mirror = Path(tmp.name) / "repository.git"
        subprocess.run(["git", "init", "--bare", str(mirror)], check=True, capture_output=True)

        def put(name, data, mode="100644"):
            oid = git(mirror, "hash-object", "-w", "--stdin", data=data)
            git(mirror, "update-index", "--add", "--cacheinfo", mode, oid, name)

        def commit(label, parent=None):
            tree = git(mirror, "write-tree")
            parents = ["-p", parent] if parent else []
            return git(mirror, "commit-tree", tree, *parents, "-m", label)

        put("Tools/other.py", b"excluded\n")
        cls.incomplete = commit("Incomplete")
        cls.installed = Path(tmp.name) / "original"
        hashes = {}
        for name in ("Tools/core.py", "Engineering_Standards/Design_Tokens.json", "LICENSE",
                     "NOTICE", "Agent_Harness/__init__.py", "Agent_Harness/desktop.py",
                     "Agent_Harness/desktop_interactions.py"):
            data = b"raise RuntimeError('never import installed code')\n"
            put(name, data)
            path = cls.installed / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            hashes[name] = hashlib.sha256(data).hexdigest()
        cls.old = commit("Old")
        record = dict(commit=cls.old, tree=git(mirror, "rev-parse", cls.old + "^{tree}"), sha256=hashes)
        (cls.installed / "Revision.json").write_text(json.dumps(record), encoding="utf-8")
        put("Agent_Harness/data/test.bin", b"one\n\0two\r\n")
        cls.new = commit("New", cls.old)
        cls.other = commit("Other")
        put("Agent_Harness/DESKTOP.py", b"colliding\n")
        cls.collision = commit("Collision", cls.new)
        put("Agent_Harness/00link", b"../NOTICE", "120000")
        cls.link = commit("Link", cls.collision)
        git(mirror, "update-ref", sync.REF, cls.new)

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.root = self.home / ".codex" / "agent-core"
        self.current = self.root / "desktop-current"
        self.mirror = copytree(self.seed, self.root / "repository.git")
        home = patch.object(Path, "home", return_value=self.home)
        home.start()
        self.addCleanup(home.stop)

    def previous(self):
        copytree(self.installed, self.current)

    def test_cli_defaults_to_preview_and_installs_exact_bytes_once(self):
        output = io.StringIO()
        with redirect_stdout(output), redirect_stderr(output):
            if sys.version_info < (3, 12):
                self.assertEqual(sync.main(["--commit", self.new, "--apply"]), 1)
                self.assertFalse(self.current.exists())
                return
            self.assertEqual(sync.main(["--commit", self.new]), 0)
            self.assertIn("WOULD_INSTALL", output.getvalue())
            self.assertEqual(list(self.root.iterdir()), [self.mirror])
            self.assertEqual(sync.main(["--commit", self.new, "--apply"]), 0)
            self.assertIn("INSTALLED", output.getvalue())
            self.assertEqual(sync.main(["--commit", self.old, "--apply"]), 1)
            with self.assertRaises(SystemExit):
                sync.main(["--commit", self.new, "--target", str(self.home)])
        path = self.current / "Agent_Harness/data/test.bin"
        self.assertEqual(path.read_bytes(), b"one\n\0two\r\n")
        self.assertFalse((self.current / "Tools/other.py").exists())
        manifest = json.loads((self.current / "Revision.json").read_bytes())
        self.assertEqual(manifest["commit"], self.new)
        self.assertEqual(manifest["tree"], git(self.mirror, "rev-parse", self.new + "^{tree}"))
        self.assertEqual(manifest["sha256"]["Agent_Harness/data/test.bin"],
                         hashlib.sha256(path.read_bytes()).hexdigest())
        before = path.stat().st_mtime_ns
        self.assertEqual(sync.refresh(self.new, True), f"CURRENT {self.new}")
        self.assertEqual(path.stat().st_mtime_ns, before)
        self.assertEqual(set(self.root.iterdir()), {self.current, self.mirror})

    def test_preserves_previous_and_blocks_downgrade_or_unrelated_commit(self):
        self.previous()
        self.assertIn("WOULD_UPDATE", sync.refresh(self.new))
        self.assertEqual(set(self.root.iterdir()), {self.current, self.mirror})
        result = sync.refresh(self.new, True)
        backup, = self.root.glob("desktop-previous-*")
        self.assertIn(backup.name, result)
        self.assertEqual(sync.inspect_copy(backup, self.mirror)[0]["commit"], self.old)
        for revision in (self.old, self.other):
            git(self.mirror, "update-ref", sync.REF, revision)
            with self.assertRaisesRegex(ValueError, "merge-base"):
                sync.refresh(revision, True)
        self.assertEqual(sync.inspect_copy(self.current, self.mirror)[0]["commit"], self.new)

    def test_rejects_unverified_incomplete_or_unsafe_source(self):
        for value in (self.old, self.new[:8], "HEAD", None):
            with self.assertRaises(ValueError):
                sync.refresh(value, True)
        for revision, reason in ((self.link, "Unsafe Git mode"), (self.collision, "Path collision"),
                                 (self.incomplete, "Incomplete")):
            git(self.mirror, "update-ref", sync.REF, revision)
            with self.assertRaisesRegex(ValueError, reason):
                sync.refresh(revision, True)
        git(self.mirror, "update-ref", "-d", sync.REF)
        with self.assertRaises(ValueError):
            sync.refresh(self.new, True)
        self.assertFalse(self.current.exists())

    def test_detects_modified_bytes_even_with_rewritten_hashes(self):
        self.previous()
        path = self.current / "Tools/core.py"
        path.write_bytes(b"changed\n")
        with self.assertRaisesRegex(ValueError, "Modified"):
            sync.refresh(self.new, True)
        revision = self.current / "Revision.json"
        record = json.loads(revision.read_bytes())
        record["sha256"]["Tools/core.py"] = hashlib.sha256(path.read_bytes()).hexdigest()
        revision.write_text(json.dumps(record), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "original Git"):
            sync.refresh(self.new, True)
        self.assertEqual(path.read_bytes(), b"changed\n")
        self.assertEqual(set(self.root.iterdir()), {self.mirror, self.current})

    def test_rejects_extra_missing_and_linked_files(self):
        self.previous()
        original = sync.snapshot(self.mirror, self.old)
        extra = self.current / "extra"
        extra.mkdir()
        with self.assertRaisesRegex(ValueError, "extra"):
            sync.inspect_copy(self.current, self.mirror, original)
        extra.rmdir()
        extra.touch()
        with self.assertRaisesRegex(ValueError, "extra"):
            sync.inspect_copy(self.current, self.mirror, original)
        extra.unlink()
        path = self.current / "NOTICE"
        alias = self.home / "alias"
        os.link(path, alias)
        with self.assertRaisesRegex(ValueError, "Unsafe file"):
            sync.refresh(self.new, True)
        alias.unlink()
        with patch.object(Path, "lstat", return_value=SimpleNamespace(
                st_mode=stat.S_IFDIR, st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT)):
            with self.assertRaisesRegex(ValueError, "reparse"):
                sync.directory(self.current)
        path.unlink()
        with self.assertRaisesRegex(ValueError, "Missing"):
            sync.inspect_copy(self.current, self.mirror, original)

    def test_lock_and_interrupted_swap_leave_original_intact(self):
        self.previous()
        lock = self.root / ".desktop-refresh.lock"
        lock.mkdir()
        with self.assertRaises(FileExistsError):
            sync.refresh(self.new, True)
        lock.rmdir()
        rename = Path.rename

        def interrupted(path, target):
            if path.name == "verifier":
                raise OSError("simulated interruption")
            return rename(path, target)

        with patch.object(Path, "rename", interrupted):
            with self.assertRaisesRegex(OSError, "simulated interruption"):
                sync.refresh(self.new, True)
        self.assertEqual(sync.inspect_copy(self.current, self.mirror)[0]["commit"], self.old)
        self.assertEqual(set(self.root.iterdir()), {self.current, self.mirror})

    def test_verified_ref_moving_after_swap_restores_previous_copy(self):
        self.previous()
        check = sync.check_ref

        def race(mirror, commit):
            if (self.current / "Agent_Harness/data/test.bin").exists():
                git(mirror, "update-ref", sync.REF, self.other)
            check(mirror, commit)

        with patch.object(sync, "check_ref", race):
            with self.assertRaisesRegex(ValueError, "does not match"):
                sync.refresh(self.new, True)
        self.assertEqual(sync.inspect_copy(self.current, self.mirror)[0]["commit"], self.old)
        self.assertEqual(set(self.root.iterdir()), {self.current, self.mirror})
