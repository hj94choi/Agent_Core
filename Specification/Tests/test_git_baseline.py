"""Local Git regression fixtures; no remote host, service or user repository."""
import contextlib
import io
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "Tools"))
from validate_specification import main, resolve_baseline

SPEC = """# Agent Operations Specification
**Version:** 0.5.1

## Contents

1. [Canonical (CAN)](#1-canonical-can)

## 1. Canonical [CAN]

### CAN-010 — Rule

Original rule.
"""


class GitBaselineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "repo"
        self.root.mkdir()
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "Fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        self.git("config", "core.autocrlf", "false")
        (self.root / "SPECIFICATION.md").write_bytes(SPEC.encode("utf-8"))
        (self.root / "RETIRED_IDS.txt").write_bytes(b"# Fixture\nRETIRED_ID=CAN-099\n")
        self.git("add", ".")
        self.git("commit", "-qm", "Root")
        self.base = self.git("rev-parse", "HEAD").strip()

    def git(self, *args, cwd=None):
        result = subprocess.run(["git", *args], cwd=cwd or self.root,
                                capture_output=True, text=True, errors="replace")
        if result.returncode:
            self.fail(f"git {args[0]} exited with {result.returncode}\n{result.stderr.rstrip()}")
        return result.stdout

    def commit(self, message):
        self.git("add", ".")
        self.git("commit", "-qm", message)

    def run_validator(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(["--root", str(self.root), *args])
        return code, out.getvalue() + err.getvalue()

    def test_true_root_and_structure_only(self):
        self.assertIsNone(resolve_baseline(self.root, None, integration=True))
        self.assertIn("verified initial root", self.run_validator("--integration")[1])
        self.assertEqual(self.run_validator("--integration")[0], 0)
        self.assertIn("NOT_RUN (structure only)", self.run_validator()[1])

    def test_nonroot_needs_explicit_prior_baseline(self):
        self.git("commit", "--allow-empty", "-qm", "No change")
        self.assertEqual(self.run_validator("--integration")[0], 1)
        self.assertEqual(self.run_validator("--integration", "--base-ref", "HEAD")[0], 1)
        self.assertEqual(self.run_validator("--integration", "--base-ref", self.base)[0], 0)
        self.assertEqual(self.run_validator("--base-ref", "HEAD")[0], 0)

    def test_unknown_empty_and_unrelated_ref(self):
        self.git("checkout", "-qb", "other")
        self.git("commit", "--allow-empty", "-qm", "Unrelated branch tip")
        other = self.git("rev-parse", "HEAD").strip()
        self.git("checkout", "-q", "main")
        for ref in ("", "no-such-ref", other):
            self.assertEqual(self.run_validator("--integration", "--base-ref", ref)[0], 1)

    def test_shallow_nonroot_is_not_root(self):
        self.git("commit", "--allow-empty", "-qm", "Non-root")
        clone = Path(self.temp.name) / "shallow"
        self.git("clone", "-q", "--depth", "1", self.root.as_uri(), str(clone))
        with self.assertRaisesRegex(RuntimeError, "explicit --base-ref"):
            resolve_baseline(clone, None, integration=True)
        with self.assertRaises(RuntimeError):
            resolve_baseline(clone, self.base, integration=True)

    def test_multicommit_baseline_catches_hidden_change_and_retirement(self):
        (self.root / "SPECIFICATION.md").write_bytes(SPEC.replace("Original rule.", "Changed rule.").encode("utf-8"))
        (self.root / "RETIRED_IDS.txt").write_bytes(b"# Fixture\n")
        self.commit("Unversioned specification change")
        self.git("commit", "--allow-empty", "-qm", "Later unrelated commit")
        self.assertEqual(self.run_validator("--integration", "--base-ref", "HEAD^")[0], 0)
        code, output = self.run_validator("--integration", "--base-ref", self.base)
        self.assertEqual(code, 1)
        self.assertIn("changed specification requires a higher VERSION", output)
        self.assertIn("removed retired ID", output)

    def test_worktree_baseline_still_checks_uncommitted_changes(self):
        (self.root / "SPECIFICATION.md").write_bytes(SPEC.replace("Original rule.", "Changed rule.").encode("utf-8"))
        self.assertEqual(self.run_validator("--base-ref", "HEAD")[0], 1)


    def test_component_baseline_detects_unversioned_change(self):
        component = self.root / "Specification"
        component.mkdir()
        for name in ("SPECIFICATION.md", "RETIRED_IDS.txt"):
            self.git("mv", name, f"Specification/{name}")
        self.commit("Move into Core component")
        baseline = self.git("rev-parse", "HEAD").strip()
        self.git("commit", "--allow-empty", "-qm", "Later Core commit")
        self.root = component
        self.assertEqual(self.run_validator("--integration", "--base-ref", baseline)[0], 0)
        (component / "SPECIFICATION.md").write_bytes(
            SPEC.replace("Original rule.", "Changed rule.").encode("utf-8"))
        code, output = self.run_validator("--integration", "--base-ref", baseline)
        self.assertEqual(code, 1)
        self.assertIn("integration inputs differ from HEAD", output)
        self.assertEqual(self.run_validator("--integration", "--base-ref", self.base)[0], 1)

    def test_integration_rejects_dirty_root_inputs_and_reports_head(self):
        code, output = self.run_validator("--integration")
        self.assertEqual(code, 0)
        self.assertIn("Validated HEAD: " + self.base, output)
        for name in ("SPECIFICATION.md", "RETIRED_IDS.txt"):
            with self.subTest(name=name):
                path = self.root / name
                original = path.read_bytes()
                path.write_bytes(original + b"\n")
                try:
                    code, output = self.run_validator("--integration")
                    self.assertEqual(code, 1)
                    self.assertIn("integration inputs differ from HEAD", output)
                finally:
                    path.write_bytes(original)

    def test_clean_worktree_cannot_hide_invalid_committed_change(self):
        path = self.root / "SPECIFICATION.md"
        changed = SPEC.replace("Original rule.", "Unversioned committed edit.")
        path.write_bytes(changed.encode("utf-8"))
        self.commit("Invalid change")
        path.write_bytes(SPEC.encode("utf-8"))
        code, output = self.run_validator("--integration", "--base-ref", self.base)
        self.assertEqual(code, 1)
        self.assertIn("integration inputs differ from HEAD", output)
        self.assertEqual(self.run_validator("--base-ref", self.base)[0], 0)

    def test_autocrlf_checkout_preserves_integration_inputs(self):
        component = self.root / "Specification"
        component.mkdir()
        for name in ("SPECIFICATION.md", "RETIRED_IDS.txt"):
            self.git("mv", name, f"Specification/{name}")
        attributes = Path(__file__).resolve().parents[1] / ".gitattributes"
        (component / ".gitattributes").write_bytes(attributes.read_bytes())
        self.commit("Component with tracked attributes")
        clone = Path(self.temp.name) / "autocrlf"
        self.git("clone", "-q", "--no-local", "--no-checkout", str(self.root), str(clone))
        self.git("config", "core.autocrlf", "true", cwd=clone)
        self.git("checkout", "-q", "main", cwd=clone)
        self.assertEqual(self.git("status", "--porcelain", cwd=clone), "")
        for name in ("SPECIFICATION.md", "RETIRED_IDS.txt"):
            self.assertEqual((clone / "Specification" / name).read_bytes(),
                             (component / name).read_bytes())
        self.root = clone / "Specification"
        code, output = self.run_validator("--integration", "--base-ref", "HEAD^")
        # The parent of the component move has no component-relative inputs.
        self.assertEqual(code, 1)
        self.git("config", "user.name", "Fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        self.git("commit", "--allow-empty", "-qm", "Unchanged component")
        code, output = self.run_validator("--integration", "--base-ref", "HEAD^")
        self.assertEqual(code, 0, output)
        register = self.root / "RETIRED_IDS.txt"
        register.write_bytes(register.read_bytes() + b"RETIRED_ID=CAN-098\n")
        code, output = self.run_validator("--integration", "--base-ref", "HEAD^")
        self.assertEqual(code, 1)
        self.assertIn("integration inputs differ from HEAD", output)

    def test_unrelated_nested_root_rejected(self):
        nested = self.root / "Other"
        nested.mkdir()
        (nested / "SPECIFICATION.md").write_bytes(SPEC.encode("utf-8"))
        (nested / "RETIRED_IDS.txt").write_bytes(b"# Fixture\nRETIRED_ID=CAN-099\n")
        with self.assertRaisesRegex(RuntimeError, "validation root"):
            resolve_baseline(nested, self.base)


if __name__ == "__main__":
    unittest.main()
