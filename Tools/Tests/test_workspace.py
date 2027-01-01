"""Exercise public entry points against isolated, real Git repositories."""

import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from Agent_Harness import build
from Agent_Harness.build import find_stage, package_key, reusable_package, sync_stage
from Agent_Harness.git_source import SourceError, blob_batch
from Agent_Harness.verification import audit_files
from Agent_Harness.workspace import audit_workspace, recovery_copy


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.path = Path(scratch.name).resolve()
        self.src = self.path / "source"
        self.src.mkdir()
        self.git("init", "-q", "-b", "main")
        self.git("config", "core.autocrlf", "false")
        self.stage = self.path / "build stage"
        self.backup = self.path / "save"
        self.a = self.src / "Main.cs"
        self.a.write_bytes(b"int main = 1;\n" * 30)
        self.b = self.src / "tool.ps1"
        self.b.write_bytes(b"exit 0")
        self.base = self.commit()

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.src), "-c", "user.name=Fixture",
                                        "-c", "user.email=fixture@example.invalid", "-c", "commit.gpgsign=false",
                                        *args], text=True).strip()

    def commit(self):
        self.git("add", ".")
        self.git("commit", "-qm", "fixture")
        return self.git("rev-parse", "HEAD")

    def cli(self, *args, code=0):
        cmd = [sys.executable, "-B", str(Path(__file__).resolve().parents[1] / "core.py"),
               args[0], "--repo", self.src, *args[1:]]
        r = subprocess.run(cmd, capture_output=True, text=True)
        self.assertEqual(r.returncode, code, r.stderr + r.stdout)
        return r.stdout

    def test_csharp_logs_are_opt_in_and_separate_from_build_execution(self):
        build = self.src / "build.log"
        publish = self.src / "publish.log"
        clean = "Build succeeded.\n    0 Warning(s)\n    0 Error(s)\n"
        build.write_text(clean, encoding="utf-8-sig")
        publish.write_text("빌드했습니다.\n    경고 0개\n    오류 0개\n", encoding="utf-16")
        flags = ("verify", "--csharp", "--csharp-log", build.name, "--csharp-log", publish.name)
        report = json.loads(self.cli(*flags))
        self.assertEqual(report["tests"], "NOT_RUN")
        self.assertEqual([log["status"] for log in report["csharp_logs"]], ["PASS", "PASS"])
        warning = "vendor/Model.cs(9,7): warning CS8618: missing privateField\n"
        pair = warning + warning.replace("privateField", "otherField")
        publish.write_text("1>" + pair + "Build succeeded.\n  " + pair + "    2 Warning(s)\n    0 Error(s)\n",
                           encoding="utf-8")
        report = json.loads(self.cli(*flags, code=1))
        self.assertEqual(report["csharp"]["status"], "PASS")
        self.assertEqual(report["csharp_logs"][1]["diagnostics"], {"CS8618": 2})
        self.assertNotIn("privateField", str(report))
        self.assertIn("Log 2", str(report["findings"]))
        self.assertNotIn("csharp_logs", audit_workspace(self.src))
        self.cli("verify", "--csharp-log", "../other.log", code=2)
        self.cli("verify", "--csharp-log", build.name, "--baseline-receipt", "unused", code=2)

    def test_csharp_log_rejects_missing_incomplete_or_contradictory_results(self):
        log = self.src / "build.log"
        clean = "Build succeeded.\n0 Warning(s)\n0 Error(s)\n"
        for data in (None, b"", b"\xff", b"Build succeeded.\n", (clean * 2).encode(),
                     clean.replace("0 Warning", "1 Warning").encode(),
                     clean.replace("0 Error", "1 Error").encode(),
                     ("CSC : error CS1030: warning as error\n" + clean).encode(),
                     ("CSC : fatal error CS0001: invalid input\n" + clean).encode(),
                     ("1>warning CS8618: field\n" + clean).encode(),
                     ("warning NU1234: dependency\n" + clean).encode(),
                     ("Model.cs(9,7): 경고 CS8618: field\n" + clean).encode(),
                     ("MSBUILD : warning : message\n" + clean).encode()):
            with self.subTest(data=data):
                if data is not None:
                    log.write_bytes(data)
                report = audit_workspace(self.src, csharp_logs=[log.name])
                self.assertEqual(report["status"], "REVIEW")
                self.assertEqual(report["findings"][0][0], "CSHARP_LOG")

    def test_all_regular_files_and_empty_small_file(self):
        for name in ("run", "page.tsx", "style.css"):
            (self.src / name).write_bytes(b"data" * 100)
        before = self.commit()
        self.a.unlink()
        self.b.write_bytes(b"")
        (self.src / "run").unlink()
        (self.src / "page.tsx").write_bytes(b"stub")
        (self.src / "style.css").rename(self.src / "style.txt")
        result = self.cli("audit", "--base-ref", before, "--ref", self.commit(), code=1)
        for finding in ('REMOVED "Main.cs"', 'SHRUNK "tool.ps1"', 'REMOVED "run"',
                        'SHRUNK "page.tsx"', 'REMOVED "style.css"'):
            self.assertIn(finding, result)

    def test_same_type_moves_and_edited_review_remain_distinct(self):
        self.b.rename(self.src / "run.ps1")
        self.a.rename(self.src / "Program.cs")
        (self.src / "Program.cs").write_bytes(b"// moved\n" + (self.src / "Program.cs").read_bytes())
        head = self.commit()
        self.assertEqual(audit_files(self.src, self.base, head)[1], 1)
        args = {"reviewed_moves": [("Main.cs", "Program.cs")]}
        result, code = audit_files(self.src, self.base, head, **args)
        self.assertEqual(code, 0)
        self.assertIn("IDENTICAL_MOVE", result)
        self.assertIn("REVIEWED_MOVE", result)
        with self.assertRaises(SourceError):
            audit_files(self.src, self.base, "HEAD", **args)

    def test_workspace_reports_staged_and_unstaged_loss_without_imports(self):
        self.a.write_bytes(b"stub")
        self.git("add", "Main.cs")
        self.a.write_bytes(b"z" * 500)
        self.b.unlink()
        test = self.src / "test_trap.py"
        test.write_text("raise AssertionError()")
        self.git("add", "test_trap.py")
        test.unlink()
        before = self.git("status", "--porcelain")
        result = json.loads(self.cli("verify", code=1))
        self.assertEqual(result["tests"], "NOT_RUN")
        self.assertIn(["INDEX_SHRUNK", "Main.cs"], result["findings"])
        self.assertIn(["WORKTREE_REMOVED", "tool.ps1"], result["findings"])
        self.assertIn(["WORKTREE_REMOVED", "test_trap.py"], result["findings"])
        self.assertEqual(before, self.git("status", "--porcelain"))

    def test_clean_workspace_and_hidden_flags(self):
        self.assertEqual(audit_workspace(self.src)["status"], "PASS")
        self.git("update-index", "--assume-unchanged", "Main.cs")
        with self.assertRaises(SourceError):
            audit_workspace(self.src)

    def test_csharp_checks_staged_untracked_and_ignored_root_regressions(self):
        self.assertNotIn("csharp", audit_workspace(self.src))
        self.assertEqual(json.loads(self.cli("verify", "--csharp"))["csharp"]["status"], "PASS")
        (self.src / "App.csproj").write_text("<Project />")
        (self.src / "MainTests.cs").write_text("class MainTests {}")
        self.git("add", "App.csproj", "MainTests.cs")
        auto = json.loads(self.cli("verify"))
        self.assertEqual(auto["status"], "PASS")
        self.assertEqual(auto["csharp"]["status"], "REVIEW")
        self.assertFalse(auto["csharp"]["required"])
        report = json.loads(self.cli("verify", "--csharp", code=1))
        self.assertTrue(report["csharp"]["required"])
        self.assertIn("MainTests.cs", str(report["findings"]))
        folder = self.src / "_project"
        (folder / "tests").mkdir(parents=True)
        (folder / "src" / "Audio").mkdir(parents=True)
        self.a.rename(folder / "src" / "Audio" / "Player.cs")
        (self.src / "MainTests.cs").rename(folder / "tests" / "PlayerTests.cs")
        (self.src / ".gitignore").write_text("/*.cs\n")
        self.commit()
        self.assertEqual(audit_workspace(self.src)["csharp"]["status"], "PASS")
        self.assertEqual(json.loads(self.cli("verify", "--csharp"))["csharp"]["source_files"], 2)
        for name in ("_project/src/Stray.cs", "Ignored.cs"):
            (self.src / name).write_text("class Stray {}")
        before = self.git("status", "--porcelain")
        report = json.loads(self.cli("verify", "--csharp", code=1))
        self.assertEqual(report["csharp"]["status"], "REVIEW")
        self.assertIn("Ignored.cs", str(report["findings"]))
        self.assertIn("_project/src/Stray.cs", str(report["findings"]))
        self.assertEqual(self.git("status", "--porcelain"), before)
        self.cli("verify", "--csharp", "--baseline-receipt", "unused", code=2)

    def test_ignored_sources_beside_nested_project(self):
        app = self.src / "src" / "App"
        (app / "Audio").mkdir(parents=True)
        (app / "App.csproj").write_text("<Project />")
        self.a.rename(app / "Audio" / "Player.cs")
        (self.src / ".gitignore").write_text("/src/App/*.cs\n")
        self.commit()
        (app / "Program.cs").write_text("class Program {}")
        self.assertEqual(audit_workspace(self.src, csharp=True)["csharp"]["status"], "PASS")
        (app / "Orphan.cs").write_text("class Orphan {}")
        self.assertFalse(self.git("status", "--porcelain").strip())
        self.assertEqual(audit_workspace(self.src)["csharp"]["status"], "PASS")
        check = audit_workspace(self.src, csharp=True)
        self.assertEqual(check["csharp"]["status"], "REVIEW")
        self.assertIn("src/App/Orphan.cs", str(check["findings"]))

    def test_recover_only_missing_selected_bytes(self):
        draft = self.src / "scratch.txt"
        expected = b"\x00draft\r\n"
        draft.write_bytes(expected)
        self.a.write_bytes(b"unsaved")
        args = ["--backup", self.backup, "--allow-path", "scratch.txt", "--allow-path", "Main.cs"]
        d = json.loads(self.cli("protect", *args))["sha256"]
        draft.unlink()
        self.cli("recover", *args, "--sha256", "0" * 64, code=2)
        self.assertFalse(draft.exists())
        result = json.loads(self.cli("recover", *args, "--sha256", d))
        self.assertEqual(result["copied"], ["scratch.txt"])
        self.assertEqual(draft.read_bytes(), expected)
        self.a.write_bytes(b"newer")
        self.cli("recover", *args, "--sha256", d, code=2)
        self.assertEqual(self.a.read_bytes(), b"newer")
        self.assertEqual(self.git("rev-parse", "HEAD"), self.base)

    def test_ignored_traversal_and_existing_folder_refused(self):
        (self.src / ".gitignore").write_text("secret\n")
        (self.src / "secret").touch()
        for name in ("secret", "../other", ".git/config"):
            with self.assertRaises(SourceError):
                recovery_copy(self.src, self.backup, [name])
        self.backup.mkdir()
        with self.assertRaises(FileExistsError):
            recovery_copy(self.src, self.backup, ["Main.cs"])
        with self.assertRaises(SourceError):
            recovery_copy(self.src, self.src / "inside", ["Main.cs"])

    def test_refusal_does_not_reserve_backup_name(self):
        self.b.rename(self.src / "moved.ps1")
        with self.assertRaisesRegex(SourceError, "Missing source"):
            recovery_copy(self.src, self.backup, [self.a.name, self.b.name])
        self.assertFalse(self.backup.exists())
        saved = recovery_copy(self.src, self.backup, [self.a.name])
        self.assertEqual(saved["copied"], [self.a.name])
        self.assertEqual((self.backup / self.a.name).read_bytes(), self.a.read_bytes())
        with self.assertRaises(FileExistsError):
            recovery_copy(self.src, self.backup, [self.a.name])

    def test_backup_tampering_and_other_root_refused(self):
        receipt = recovery_copy(self.src, self.backup, ["tool.ps1"])
        self.b.unlink()
        other = self.path / "other"
        subprocess.check_call(["git", "init", "-q", str(other)])
        with self.assertRaises(SourceError):
            recovery_copy(other, self.backup, ["tool.ps1"], restore=receipt["sha256"])
        (self.backup / "tool.ps1").write_bytes(b"changed")
        with self.assertRaises(SourceError):
            recovery_copy(self.src, self.backup, ["tool.ps1"], restore=receipt["sha256"])
        self.assertFalse(self.b.exists())
        self.assertFalse((other / "tool.ps1").exists())

    def test_batch_framing_rejects_extra_truncated_and_wrong_blobs(self):
        oid = "1" * 40
        header = oid.encode() + b" blob 2\n"
        for data in (header + b"x\n", header + b"xx\nextra", b"2" * 40 + b" blob 1\nx\n"):
            with patch("Agent_Harness.git_source.git_bytes", return_value=data), self.assertRaises(SourceError):
                list(blob_batch(self.src, [oid]))

    def sync(self, target, previous=None):
        return sync_stage(self.stage, self.src.as_uri(), "main", target, previous=previous, tip_only=True)

    def test_clone_update_noop_and_dirty_stage(self):
        self.assertEqual(self.sync(self.base), "CLONED")
        self.assertEqual(self.sync(self.base, self.base), "UNCHANGED")
        self.a.write_bytes(b"updated")
        head = self.commit()
        with self.assertRaises(SourceError):
            self.sync("a" * 40, self.base)
        self.assertEqual(self.sync(head, self.base), "UPDATED")
        self.assertEqual((self.stage / "Main.cs").read_bytes(), b"updated")
        (self.stage / "tool.ps1").write_bytes(b"keep")
        with self.assertRaises(SourceError):
            self.sync(head, head)
        self.assertEqual((self.stage / "tool.ps1").read_bytes(), b"keep")

    def test_stage_trust_and_no_replacement(self):
        with self.assertRaises(SourceError):
            self.sync("a" * 40)
        self.assertFalse((self.stage / "Main.cs").exists())
        with self.assertRaises(FileExistsError):
            self.sync(self.base)

    def test_resume_after_fast_forward_does_not_repeat_the_update(self):
        self.sync(self.base)
        self.a.write_bytes(b"next")
        target = self.commit()
        execute = build._run

        def interrupt(root, command, *args):
            execute(root, command, *args)
            if command == "merge":
                raise InterruptedError("Fast-forward completed before the worker stopped")

        with patch.object(build, "_run", interrupt), self.assertRaises(InterruptedError):
            self.sync(target, self.base)
        self.assertEqual((self.stage / self.a.name).read_bytes(), b"next")
        with patch.object(build, "_run", wraps=execute) as calls:
            self.assertEqual(self.sync(target, self.base), "UNCHANGED")
        commands = [call.args[1] for call in calls.call_args_list]
        self.assertFalse({"clone", "checkout", "fetch", "merge"} & set(commands))
        with self.assertRaises(SourceError):
            self.sync(target, "a" * 40)
        (self.stage / ".git" / "FETCH_HEAD").write_text(self.base + "\n")
        with self.assertRaises(SourceError):
            self.sync(target, self.base)
        # An ordinary ref with the same name cannot substitute for a lost record.
        (self.stage / ".git" / "FETCH_HEAD").unlink()
        subprocess.check_call(["git", "-C", str(self.stage), "update-ref", "refs/heads/FETCH_HEAD", target])
        with self.assertRaises(SourceError):
            self.sync(target, self.base)

    def test_resumed_stage_still_requires_exclusive_use_and_a_clean_tree(self):
        self.sync(self.base)
        self.a.write_bytes(b"next")
        target = self.commit()
        self.assertEqual(self.sync(target, self.base), "UPDATED")
        lock = self.stage / ".git" / "index.lock"
        lock.write_bytes(b"held")
        with self.assertRaises(SourceError):
            self.sync(target, self.base)
        self.assertEqual(lock.read_bytes(), b"held")
        lock.unlink()
        (self.stage / ".git/info/exclude").write_text("asset.bin\n")
        asset = self.stage / "asset.bin"
        asset.write_bytes(b"preserve")
        with self.assertRaises(SourceError):
            self.sync(target, self.base)
        self.assertEqual(asset.read_bytes(), b"preserve")
        asset.unlink()
        tracked = self.stage / self.a.name
        tracked.write_bytes(b"edited")
        with self.assertRaises(SourceError):
            self.sync(target, self.base)
        self.assertEqual(tracked.read_bytes(), b"edited")

    def test_find_stage_after_rename_refuses_ambiguous_or_missing_origins(self):
        remote = self.src.as_uri()
        self.sync(self.base)
        moved = self.stage.rename(self.path / "renamed")
        # This checkout shares the same files and branch but a different origin.
        sync_stage(self.stage, moved.as_uri(), "main", self.base)
        candidates = [self.stage, moved]
        self.assertEqual(find_stage(candidates, remote, "main"), moved)
        with self.assertRaises(SourceError):
            find_stage(candidates, remote, "other")
        second = self.path / "second"
        sync_stage(second, remote, "main", self.base)
        draft = moved / "draft"
        draft.write_bytes(b"local work")
        with self.assertRaises(SourceError):
            find_stage([second, moved], remote, "main")
        self.assertEqual(draft.read_bytes(), b"local work")
        with self.assertRaises(SourceError):
            sync_stage(second, remote, "main", self.base, previous="a" * 40)

    def test_ignore_rules_cannot_hide_local_stage_data(self):
        self.sync(self.base)
        (self.stage / ".git/info/exclude").write_text("user.dat\n")
        (self.stage / "user.dat").write_bytes(b"keep")
        with self.assertRaises(SourceError):
            self.sync(self.base, self.base)
        self.assertEqual((self.stage / "user.dat").read_bytes(), b"keep")

    def test_bad_origin_or_revision_never_creates_a_stage(self):
        with self.assertRaises(SourceError):
            sync_stage(self.src / ".." / self.stage.name, self.src.as_uri(), "main", self.base)
        self.assertFalse(self.stage.exists())
        for remote, target in [("ext::example", self.base), ("https://user@example.invalid/repo", self.base),
                               (self.src.as_uri(), "main")]:
            with self.assertRaises(SourceError):
                sync_stage(self.stage, remote, "main", target)
            self.assertFalse(self.stage.exists())

    def test_package_hit_requires_matching_inputs_and_artifact(self):
        inputs = dict(toolchain="v1", settings="debug", dependencies="lock", environment="x64")
        key = package_key(self.src, self.base, **inputs)
        artifact = self.path / "demo.bin"
        artifact.write_bytes(b"demo")
        receipt = dict(verified_key=key, verified_sha256=hashlib.sha256(b"demo").hexdigest())
        self.assertTrue(reusable_package(artifact, key, **receipt))
        for name in inputs:
            changed = package_key(self.src, self.base, **{**inputs, name: "changed"})
            self.assertFalse(reusable_package(artifact, changed, **receipt))
        artifact.write_bytes(b"tampered")
        self.assertFalse(reusable_package(artifact, key, **receipt))
        self.a.unlink()
        with self.assertRaises(SourceError):
            package_key(self.src, self.base, **inputs)
