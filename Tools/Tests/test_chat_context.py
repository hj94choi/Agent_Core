"""Exercise conversation exports without a network or a real profile."""

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core import main
from Agent_Harness.context import (
    GITHUB_REPOSITORY_ID, GUIDE, INSTRUCTION_LIMIT, SPECIFICATION, SPECIFICATION_URL, read_context,
)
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

    def test_reviewed_split_requires_exact_order_contents_links_and_commits(self):
        from Agent_Harness.document_split import render
        from Agent_Harness.verification import audit_files

        guide = "# Start\n\n[Next](#one)\n\n## One\n\n" + "Read [two](#two).\n" * 100
        guide += "\n## Two\n\n[Other](other.md)\n"
        self.write("QUICKSTART.md", guide)
        self.write("other.md", "A separate file.\n" * 50)
        baseline = self.commit()
        pages = render(guide, {"Reference/A.md": "## One", "Reference/B.md": "## Two"})
        for path, text in pages.items():
            self.write(path, text)
        paths = list(pages)
        good = self.commit()
        report, code = audit_files(self.root, baseline, good)
        self.assertTrue(code)
        self.assertIn("SHRUNK", report)
        report, code = audit_files(self.root, baseline, good, reviewed_split=paths)
        self.assertEqual(code, 0)
        self.assertIn("REVIEWED_SPLIT", report)
        self.assertIn("[two](B.md#two)", pages[paths[1]])
        self.assertIn("[Other](../other.md)", pages[paths[2]])
        for subset in (paths[:2], [paths[0], paths[2], paths[1]], paths + paths[1:],
                       paths + ["other.md"], ["other.md", *paths[1:]]):
            with self.assertRaises(SourceError):
                audit_files(self.root, baseline, good, reviewed_split=subset)
        with self.assertRaises(SourceError):
            audit_files(self.root, baseline, "HEAD", reviewed_split=paths)
        for index, old, new in ((1, "Read ", ""), (1, "B.md#two", "B.md#one"),
                                (2, "../other.md", "outside.md"), (0, "#one", "#two")):
            bad = pages[paths[index]].replace(old, new, 1)
            self.assertNotEqual(bad, pages[paths[index]])
            self.write(paths[index], bad)
            with self.assertRaises(SourceError):
                audit_files(self.root, baseline, self.commit(), reviewed_split=paths)
            self.write(paths[index], pages[paths[index]])
        self.write("other.md", "Short.\n")
        report, code = audit_files(self.root, baseline, self.commit(), reviewed_split=paths)
        self.assertTrue(code)
        self.assertIn('SHRUNK "other.md"', report)
        (self.root / "other.md").unlink()
        report, code = audit_files(self.root, baseline, self.commit(), reviewed_split=paths)
        self.assertTrue(code)
        self.assertIn('REMOVED "other.md"', report)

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
        root = Path(__file__).resolve().parents[2]
        guide = (root / GUIDE).read_text(encoding="utf-8")
        specification = (root / SPECIFICATION).read_text(encoding="utf-8")
        fences = re.compile(r"^```text\n(.*?)^```[ \t]*$", re.MULTILINE | re.DOTALL)
        blocks = fences.findall(guide)
        self.assertEqual(len(blocks), 1, "Expected one text block in the chat guide")
        expected = blocks[0].removesuffix("\n")
        self.assertLessEqual(len(expected), INSTRUCTION_LIMIT)
        self.assertIn(SPECIFICATION_URL, expected.split())
        self.assertRegex(expected, rf"\b{GITHUB_REPOSITORY_ID}\b")

        self.write(GUIDE, guide + "\nGuide-only sentinel.\n")
        self.write(SPECIFICATION, specification)
        revision = self.commit()
        for mode in ("instructions", "snapshot"):
            with self.subTest(mode=mode):
                dest = self.root / (mode + ".txt")
                self.assertEqual(main([mode, "--ref", revision, "--output", str(dest)],
                                      root=self.root), 0)
                payload = dest.read_text(encoding="utf-8")
                self.assertNotIn("excluded sentinel", payload)
                self.assertNotIn("Guide-only sentinel.", payload)
                if mode == "instructions":
                    self.assertEqual(payload, expected + "\n")
                else:
                    self.assertTrue(payload.endswith(specification))
                    header = payload.removesuffix(specification)
                    self.assertEqual(fences.findall(header), [expected + "\n"])

    def test_value_checks_reach_both_the_policy_and_portable_setup(self):
        # Check the paths to the guidance. Review the wording in the diff.
        root = Path(__file__).resolve().parents[2]
        guide = (root / GUIDE).read_text(encoding="utf-8")
        readme = (root / "README.md").read_text(encoding="utf-8")
        spec = (root / SPECIFICATION).read_text(encoding="utf-8")

        def section(document, heading):
            sections = re.split(r"^#{1,3} +", document, flags=re.MULTILINE)[1:]
            bodies = []
            for part in sections:
                title, _, body = part.partition("\n")
                if re.fullmatch(heading, title, re.IGNORECASE):
                    bodies.append(body.strip())
            self.assertEqual(len(bodies), 1, f"Expected one section matching {heading}")
            self.assertTrue(bodies[0], f"Empty section matching {heading}")
            return bodies[0]

        section(spec, r"FIN-030\b.*")
        self.assertIn("](README.md#portable-checklist)", guide)
        checklist = section(readme, "Portable checklist")
        self.assertIn(f"]({SPECIFICATION})", checklist)
        self.assertIn(f"]({GUIDE}#first-use-check)", checklist)
        section(guide, "First-use check")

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
