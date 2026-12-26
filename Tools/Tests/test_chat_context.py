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
from Agent_Harness.context import GUIDE, INSTRUCTION_LIMIT, SPECIFICATION, SPECIFICATION_URL, read_context
from Agent_Harness.git_source import SourceError
from Agent_Harness.verification import VALIDATOR, audit_python, check_checkout_paths, check_execution_inputs, run_checks, verify_core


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

    def test_chat_entry_survives_both_exports(self):
        # Use public sources only. Prose elsewhere in the guide never reaches the host.
        root = Path(__file__).resolve().parents[2]
        guide = (root / GUIDE).read_text(encoding="utf-8")
        expected = guide.partition("```text\n")[2].partition("\n```")[0]
        self.write(GUIDE, guide + "\nGuide-only sentinel.\n")
        self.write(SPECIFICATION, (root / SPECIFICATION).read_text(encoding="utf-8"))
        revision = self.commit()
        for mode in ("instructions", "snapshot"):
            with self.subTest(mode=mode):
                dest = self.root / (mode + ".txt")
                self.assertEqual(main([mode, "--ref", revision, "--output", str(dest)],
                                      root=self.root), 0)
                payload = dest.read_text(encoding="utf-8")
                self.assertNotIn("excluded sentinel", payload)
                self.assertNotIn("Guide-only sentinel.", payload)
                if mode == "snapshot":
                    text = payload.partition("```text\n")[2].partition("\n```")[0]
                else:
                    text = payload.removesuffix("\n")
                self.assertEqual(text, expected)
                self.assertTrue(text.startswith("Before the first reply"))
                intro, _, rest = text.partition("On every message")
                review, _, finish = rest.partition("Before sending")
                for phrase in ("each required source", "designated private context",
                               "authorized reads", "one commit", "Disclose gaps"):
                    self.assertIn(phrase, intro)
                with self.subTest(section="review"):
                    for phrase in ("FBK-040", "indirect complaints", "quotes", "verify", "blocker",
                                   "silently review", "Respect limits"):
                        self.assertIn(phrase, review)
                self.assertNotIn("start FBK-040", review)
                with self.subTest(section="finish"):
                    for phrase in ("actual first line", "required reads", "each report",
                                   "Keep FBK-040 internal", "No added labels",
                                   "Recompute before agreeing", "Reject double counting",
                                   "Match opening to conclusion",
                                   "request and target", "original results", "restore access",
                                   "request matching records", "pending without rerunning",
                                   "safe rejections if authorized"):
                        self.assertIn(phrase, finish)
                with self.subTest(section="scope"):
                    self.assertIn("Answer self-contained questions directly", intro)
                    self.assertIn("For live Core reads verify repository ID", intro)
                    self.assertIn("Check units and baselines separately", finish)
                    self.assertNotIn("savings =", text)
                    self.assertNotIn("Budget left =", text)
                with self.subTest(section="checks"):
                    self.assertIn("Fix and retest failures", finish)
                    self.assertIn("Run each skipped test for the first time", finish)
                    self.assertIn("한 줄이어도 미실행마다 ‘항목명 최초 실행’ 명시", finish)
                with self.subTest(section="exact output"):
                    self.assertIn("Read raw at SHA", intro)
                    self.assertIn("exact field order, types and literal values", finish)
                    self.assertIn("Match case", finish)
                    self.assertIn("When asked for raw JSON, omit Markdown fences.", finish)
                    self.assertIn("Cite outside values where allowed", finish)
                    self.assertIn("repository ID 1482368766 at https://api.github.com/repos/hj94choi/Agent_Core", intro)
                self.assertLessEqual(len(text), INSTRUCTION_LIMIT)
                self.assertLessEqual(len(text), 1400, "Review starter budget before adding guidance")

    def test_value_checks_reach_both_the_policy_and_portable_setup(self):
        root = Path(__file__).resolve().parents[2]
        spec = (root / SPECIFICATION).read_text(encoding="utf-8")
        finish = spec.split("### FIN-030", 1)[1].split("## 15.", 1)[0]
        guide = (root / "README.md").read_text(encoding="utf-8")
        checklist = guide.split("1. **Before the first reply**", 1)[1].split("**First-use check.**", 1)[0]
        for path in (finish, checklist):
            with self.subTest(section=path[:40]):
                self.assertIn("order, types and literal values", path)
                self.assertIn("mandatory attribution cannot fit", path)
                self.assertIn("spelling and case", path)
        self.assertIn("Preserve requested literal text", finish)
        self.assertIn("read the file at that revision", checklist)
        self.assertIn("A second room with shared history", checklist)
        self.assertIn("Verify dispatch and result retrieval separately", checklist)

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
        self.assertIn("Python source-loss check", output)
        self.assertIn('IDENTICAL_MOVE "app/old.py" -> "app/new.py"', output)
        self.assertIn(self.git("rev-parse", f"{baseline}:app/old.py"), output)

    def test_audit_same_bytes_moved_to_text_still_counts_as_loss(self):
        self.write("working.pyw", "main()\n")
        self.write("second.py", "main()\n")
        baseline = self.commit()
        self.git("mv", "working.pyw", "working.txt")
        (self.root / "second.py").unlink()
        self.write("replacement.py", "main()\n")
        output, status = audit_python(self.root, baseline, self.commit())
        self.assertEqual(status, 1)
        self.assertIn('IDENTICAL_MOVE "second.py" -> "replacement.py"', output)
        self.assertIn('REMOVED "working.pyw"', output)

    def test_edited_move_requires_explicit_exact_review(self):
        self.write("old.py", "from old_package import work\n" + "def process():\n    return work()\n" * 20)
        base = self.commit()
        self.git("mv", "old.py", "New.py")
        self.write("New.py", (self.root / "New.py").read_text().replace("old_package", "New_Package"))
        candidate = self.commit()
        self.assertEqual(audit_python(self.root, base, candidate)[1], 1)
        moves = [("old.py", "New.py")]
        output, status = audit_python(self.root, base, candidate, reviewed_moves=moves)
        self.assertEqual(status, 0)
        self.assertIn('REVIEWED_MOVE "old.py" -> "New.py"', output)
        self.assertIn(self.git("rev-parse", f"{base}:old.py"), output)
        self.assertIn(self.git("rev-parse", f"{candidate}:New.py"), output)
        with self.assertRaisesRegex(SourceError, "exact baseline and candidate"):
            audit_python(self.root, base, "HEAD", reviewed_moves=moves)

    def test_reviewed_move_accepts_valid_non_utf8_python(self):
        original = b"# coding: latin-1\n# caf\xe9\n" + b"value = 123\n" * 30
        (self.root / "old.py").write_bytes(original)
        baseline = self.commit()
        self.git("mv", "old.py", "new.py")
        replacement = original + b"# moved\n"
        (self.root / "new.py").write_bytes(replacement)
        compile(replacement, "new.py", "exec")
        candidate = self.commit()
        self.assertEqual(audit_python(self.root, baseline, candidate)[1], 1)
        output, status = audit_python(self.root, baseline, candidate, reviewed_moves=[("old.py", "new.py")])
        self.assertEqual(status, 0)
        self.assertIn('REVIEWED_MOVE "old.py" -> "new.py"', output)

    def test_reviewed_move_rejects_unrelated_and_shrunken_source(self):
        self.write("old.py", "print('original working source')\n" * 40)
        base = self.commit()
        (self.root / "old.py").unlink()
        self.write("new.py", "raise RuntimeError('unrelated replacement')\n" * 40)
        with self.assertRaisesRegex(SourceError, "retains less than 90%"):
            audit_python(self.root, base, self.commit(), reviewed_moves=[("old.py", "new.py")])
        self.write("new.py", "pass\n")
        with self.assertRaisesRegex(SourceError, "loses too much source"):
            audit_python(self.root, base, self.commit(), reviewed_moves=[("old.py", "new.py")])

    def test_reviewed_move_rejects_missing_duplicate_and_nonpython_paths(self):
        self.write("old.py", "value = 123\n" * 30)
        self.write("another.py", "value = 456\n" * 30)
        base = self.commit()
        (self.root / "old.py").unlink()
        (self.root / "another.py").unlink()
        self.write("new.py", "value = 123\n" * 30 + "# moved\n")
        self.write("new.txt", "value = 456\n" * 30)
        candidate = self.commit()
        for moves in [[("missing.py", "new.py")], [("another.py", "new.txt")],
                      [("old.py", "new.py"), ("another.py", "new.py")]]:
            with self.subTest(moves=moves), self.assertRaisesRegex(SourceError, "unique removed and added Python paths"):
                audit_python(self.root, base, candidate, reviewed_moves=moves)

    def test_reviewed_move_cannot_consume_same_destination_twice(self):
        source = "def work():\n    return 123\n" * 30
        self.write("old.py", source + "# old\n")
        self.write("second.py", source + "# new\n")
        base = self.commit()
        (self.root / "old.py").unlink()
        (self.root / "second.py").unlink()
        self.write("new.py", source + "# new\n")
        output, status = audit_python(self.root, base, self.commit(), reviewed_moves=[("old.py", "new.py")])
        self.assertEqual(status, 1)
        self.assertIn('REMOVED "second.py"', output)

    def test_paths_checks_actual_case_without_modifying_checkout(self):
        self.write("Case_Dir/Child.py", "pass\n")
        candidate = self.commit()
        self.assertIn("PASS checkout path spelling", check_checkout_paths(self.root, candidate))
        (self.root / "Case_Dir").rename(self.root / "temp-case")
        (self.root / "temp-case").rename(self.root / "case_dir")
        with self.assertRaisesRegex(SourceError, "spelling mismatch"):
            check_checkout_paths(self.root, candidate)
        self.assertIn("case_dir", [p.name for p in self.root.iterdir()])
        with redirect_stderr(StringIO()) as errors:
            self.assertEqual(main(["paths", "--ref", candidate], root=self.root), 1)
        self.assertIn("spelling mismatch", errors.getvalue())
        (self.root / "case_dir").rename(self.root / "temp-case")
        (self.root / "temp-case").rename(self.root / "Case_Dir")
        with redirect_stdout(StringIO()) as output:
            self.assertEqual(main(["paths", "--ref", candidate], root=self.root), 0)
        self.assertIn("PASS checkout path spelling", output.getvalue())

    def test_paths_refuses_an_unchecked_out_revision(self):
        self.write("current.py", "pass\n")
        self.commit()
        with redirect_stderr(StringIO()) as errors:
            self.assertEqual(main(["paths", "--ref", self.initial], root=self.root), 1)
        self.assertIn("requested commit checked out", errors.getvalue())

    def test_verify_refuses_dirty_checkout_before_tests(self):
        self.write(GUIDE, "Uncommitted work")
        with patch("Agent_Harness.verification.run_checks") as runner, redirect_stderr(StringIO()) as errors:
            self.assertEqual(main(["verify", "--base-ref", self.initial], root=self.root), 2)
        runner.assert_not_called()
        self.assertIn("clean checkout", errors.getvalue())

    def test_verify_refuses_hidden_index_flags_before_tests(self):
        for flag in ("assume-unchanged", "skip-worktree"):
            with self.subTest(flag=flag):
                self.git("update-index", "--" + flag, VALIDATOR)
                try:
                    self.write(VALIDATOR, "# hidden modification\n")
                    self.assertEqual(self.git("status", "--porcelain"), "")
                    with patch("Agent_Harness.verification.run_checks") as runner, redirect_stderr(StringIO()) as errors:
                        self.assertEqual(main(["verify", "--base-ref", self.initial], root=self.root), 2)
                    runner.assert_not_called()
                    self.assertIn("hidden index flags", errors.getvalue())
                finally:
                    self.git("update-index", "--no-" + flag, VALIDATOR)
                    self.write(VALIDATOR, "# validator fixture\n")

    def test_execution_inputs_match_committed_bytes_or_crlf(self):
        self.assertIn("PASS committed execution inputs", check_execution_inputs(self.root, self.initial))
        (self.root / VALIDATOR).write_bytes(b"# validator fixture\r\n")
        self.assertIn("PASS committed execution inputs", check_execution_inputs(self.root, self.initial))
        self.write(VALIDATOR, "# altered executable input\n")
        with self.assertRaisesRegex(SourceError, "differs from committed source"):
            check_execution_inputs(self.root, self.initial)

    def test_independent_test_suites_continue_after_failure(self):
        failed = unittest.TestResult()
        failed.testsRun = 1
        failed.failures.append((None, "fixture failure"))
        passed = unittest.TestResult()
        passed.testsRun = 1
        with patch("Agent_Harness.verification.subprocess.run", return_value=subprocess.CompletedProcess([], 0)), \
                patch("Agent_Harness.verification.unittest.TestLoader") as loader, \
                patch("Agent_Harness.verification.unittest.TextTestRunner") as runner, \
                redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            runner.return_value.run.side_effect = [failed, passed]
            self.assertFalse(run_checks(self.root, self.initial))
            self.assertEqual(loader.return_value.discover.call_count, 2)
            self.assertEqual(runner.return_value.run.call_count, 2)

    def test_verify_propagates_audit_findings(self):
        (self.root / VALIDATOR).unlink()
        candidate = self.commit()
        with patch("Agent_Harness.verification.run_checks") as runner, redirect_stdout(StringIO()) as output:
            self.assertEqual(verify_core(self.root, self.initial, candidate), 1)
        runner.assert_not_called()
        self.assertIn("REMOVED", output.getvalue())

    def test_verify_propagates_test_failure(self):
        with patch("Agent_Harness.verification.run_checks", return_value=False) as runner, redirect_stdout(StringIO()) as output:
            self.assertEqual(verify_core(self.root, self.initial, self.initial), 1)
        runner.assert_called_once_with(self.root, self.initial)
        self.assertNotIn("PASS Agent Core verification", output.getvalue())


if __name__ == "__main__":
    unittest.main()
