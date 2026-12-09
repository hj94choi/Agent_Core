"""Exercise conversation exports without a network or a real profile."""

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core import main
from agent_harness.context import GUIDE, INSTRUCTION_LIMIT, SPECIFICATION, SPECIFICATION_URL, read_context
from agent_harness.git_source import SourceError
from agent_harness.verification import VALIDATOR, audit_python, verify_core


@unittest.skipUnless(shutil.which("git"), "local Git fixture requires Git")
class ChatContextTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.git("init", "-q")
        self.git("config", "core.autocrlf", "false")
        self.instructions = f"Use Core when needed.\n{SPECIFICATION_URL}"
        self.write(GUIDE, f"# Guide\n\n```text\n{self.instructions}\n```\n")
        self.specification = "# Specification\n**Version:** 0.10.1\n\nA committed rule.\n"
        self.write(SPECIFICATION, self.specification)
        self.write(VALIDATOR, "# validator fixture\n")
        self.write("private-example.txt", "excluded sentinel")
        self.initial = self.commit()

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.root), *args], text=True).strip()

    def write(self, relative, content):
        path = self.root / relative
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(content.encode("utf-8"))

    def commit(self):
        self.git("add", ".")
        self.git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                 "-c", "commit.gpgsign=false", "commit", "-qm", "Fixture")
        return self.git("rev-parse", "HEAD")

    def test_snapshot_has_one_commit_and_only_public_sources(self):
        self.write(GUIDE, "Dirty working tree")
        self.write(SPECIFICATION, "Also dirty")
        path = self.root / "snapshot.md"
        self.assertEqual(main(["snapshot", "--output", str(path)], root=self.root), 0)
        snapshot = path.read_text(encoding="utf-8")
        self.assertIn(self.initial, snapshot)
        self.assertIn("0.10.1", snapshot)
        self.assertIn(self.instructions, snapshot)
        self.assertTrue(snapshot.endswith(self.specification))
        self.assertNotIn("dirty", snapshot.casefold())
        self.assertNotIn("excluded sentinel", snapshot)
        text_output = self.root / "instructions.txt"
        self.assertEqual(main(["instructions", "--output", str(text_output)], root=self.root), 0)
        self.assertEqual(text_output.read_text(encoding="utf-8"), self.instructions + "\n")
        with redirect_stderr(StringIO()) as errors:
            self.assertEqual(main(["snapshot", "--output", str(path)], root=self.root), 1)
        self.assertIn("File exists", errors.getvalue())
        self.assertEqual(path.read_text(encoding="utf-8"), snapshot)

    def test_exact_ref_and_invalid_bootstrap(self):
        self.write(GUIDE, "```text\nWrong source\n```\n")
        invalid = self.commit()
        with self.assertRaisesRegex(SourceError, "canonical URL"):
            read_context(self.root, invalid)
        self.assertEqual(read_context(self.root, self.initial)[2], self.instructions)
        with self.assertRaises(SourceError):
            read_context(self.root, "missing-ref")

    def test_oversized_instructions_are_rejected(self):
        self.write(GUIDE, f"```text\n{SPECIFICATION_URL}\n{'x' * INSTRUCTION_LIMIT}\n```\n")
        with self.assertRaisesRegex(SourceError, "1,500 characters"):
            read_context(self.root, self.commit())

    def test_check_notices_committed_validator_deletion(self):
        (self.root / VALIDATOR).unlink()
        self.commit()
        self.write(VALIDATOR, "# uncommitted replacement does not count\n")
        with redirect_stderr(StringIO()) as errors:
            self.assertEqual(main(["check"], root=self.root), 1)
        self.assertIn(VALIDATOR, errors.getvalue())

    def test_audit_flags_code_replaced_by_docs_and_stubs(self):
        self.write("app/loader.py", "plugin code\n" * 60)
        self.write("app/report.py", "working code\n" * 60)
        baseline = self.commit()
        (self.root / "app/loader.py").unlink()
        self.write("app/loader.md", "A description of the old loader.\n")
        self.write("app/report.py", "pass\n")
        candidate = self.commit()
        output, status = audit_python(self.root, baseline, candidate)
        self.assertEqual(status, 1)
        self.assertIn(f"{baseline}..{candidate}", output)
        self.assertIn('REMOVED "app/loader.py"', output)
        self.assertIn('SHRUNK "app/report.py"', output)
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_audit_uses_commits_and_allows_byte_identical_python_move(self):
        self.write("app/old.py", "def dynamically_loaded():\n    return True\n")
        baseline = self.commit()
        self.git("mv", "app/old.py", "app/new.py")
        candidate = self.commit()
        (self.root / "app/new.py").unlink()
        output, status = audit_python(self.root, baseline, candidate)
        self.assertEqual(status, 0)
        self.assertIn("Python files 2 -> 2", output)

    def test_audit_same_bytes_moved_to_text_still_counts_as_loss(self):
        self.write("working.pyw", "main()\n")
        self.write("second.py", "main()\n")
        baseline = self.commit()
        self.git("mv", "working.pyw", "working.txt")
        (self.root / "second.py").unlink()
        self.write("replacement.py", "main()\n")
        output, status = audit_python(self.root, baseline, self.commit())
        self.assertEqual(status, 1)
        self.assertEqual(output.count("REMOVED"), 1)

    def test_verify_refuses_dirty_checkout_before_tests(self):
        self.write(GUIDE, "Uncommitted work")
        with patch("agent_harness.verification.run_checks") as runner, redirect_stderr(StringIO()) as errors:
            self.assertEqual(main(["verify", "--base-ref", self.initial], root=self.root), 2)
        runner.assert_not_called()
        self.assertIn("clean checkout", errors.getvalue())

    def test_verify_propagates_audit_findings(self):
        (self.root / VALIDATOR).unlink()
        candidate = self.commit()
        with patch("agent_harness.verification.run_checks") as runner, redirect_stdout(StringIO()) as output:
            self.assertEqual(verify_core(self.root, self.initial, candidate), 1)
        runner.assert_not_called()
        self.assertIn("REMOVED", output.getvalue())

    def test_verify_propagates_test_failure(self):
        with patch("agent_harness.verification.run_checks", return_value=False) as runner, redirect_stdout(StringIO()) as output:
            self.assertEqual(verify_core(self.root, self.initial, self.initial), 1)
        runner.assert_called_once_with(self.root, self.initial)
        self.assertNotIn("PASS Agent Core verification", output.getvalue())


if __name__ == "__main__":
    unittest.main()
