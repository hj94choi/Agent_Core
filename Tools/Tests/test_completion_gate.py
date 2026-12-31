"""Exercise the opt-in check with real Git, subprocesses and hook events."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from Agent_Harness import completion_gate as gate
from Agent_Harness.feedback_hook import handle

CLI = Path(__file__).resolve().parents[2] / "Tools/core.py"


class CompletionGate(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store = Path(folder.name).resolve()
        self.repo = self.store / "project folder"
        self.repo.mkdir()
        self.data = self.repo / "data"
        self.data.write_text("start")
        (self.repo / ".gitignore").write_text("ignored\n")
        self.git("init", "-qb", "main")
        self.git("add", ".")
        self.git("commit", "-qm", "fixture")
        self.count = self.store / "count"
        script = self.store / "test command.py"
        script.write_text("""from pathlib import Path
with Path(__file__).with_name("count").open("a") as f:
    f.write("x")
print("Private output")
print("CORE_CHECKS=1")
raise SystemExit(int(Path("data").read_text() == "bad"))
""")
        self.cmd = [sys.executable, "-I", "-B", str(script)]
        self.base = dict(cwd=str(self.repo), session_id="session", turn_id="1")

    def git(self, *args):
        subprocess.run(["git", "-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                        "-c", "commit.gpgsign=false", *args], check=True, cwd=self.repo)

    def event(self, name, **kw):
        return dict({**self.base, "hook_event_name": name}, **kw)

    def submit(self, prompt="Edit the file", **kw):
        return handle(self.event("UserPromptSubmit", prompt=prompt, **kw),
                      self.repo, self.store, check=self.cmd)

    def stop(self, retry=False, **kw):
        return handle(self.event("Stop", stop_hook_active=retry, last_assistant_message="Done", **kw),
                      self.repo, self.store, check=self.cmd)

    def test_idle_outside_limits_and_missing_baseline(self):
        self.assertIn("UNVERIFIED", self.stop()["systemMessage"])
        self.assertEqual(self.submit(cwd=str(self.store)), {})
        self.submit("What is the project called?")
        (self.repo / "ignored").write_text("input")
        self.assertEqual(self.stop(), {})
        self.submit("stop now", turn_id="2")
        self.data.write_text("bad")
        self.assertEqual(self.stop(turn_id="2"), {})
        self.assertFalse(self.count.exists())

    def test_pause_and_interrupt_suppress_checks(self):
        for turn, message in (("a", "pause"), ("b", "just explain"), ("c", "ask me first")):
            self.submit(message, turn_id=turn)
            self.data.write_text(turn)
            self.assertEqual(self.stop(turn_id=turn), {})
        self.submit()
        self.data.write_text("bad")
        self.assertEqual(handle(self.event("Interrupt"), self.repo, self.store, check=self.cmd), {})
        self.assertEqual(self.stop(), {})
        self.assertFalse(self.count.exists())

    def test_new_file_dirty_file_staged_file_real_index_unchanged(self):
        index = self.repo / ".git/index"
        before = index.read_bytes()
        self.submit()
        (self.repo / "untracked").write_text("new")
        self.assertEqual(self.stop(), {})
        self.assertEqual(self.stop(), {})
        self.assertEqual(index.read_bytes(), before)
        self.data.write_text("dirty")
        self.submit(turn_id="2")
        self.data.write_text("still dirty")
        self.assertEqual(self.stop(turn_id="2"), {})
        self.submit(turn_id="3")
        self.git("add", "data")
        staged = index.read_bytes()
        self.assertEqual(self.stop(turn_id="3"), {})
        self.assertEqual(index.read_bytes(), staged)
        self.assertEqual(self.count.read_text(), "xxx")

    def test_one_block_then_warning_including_resubmitted_prompt(self):
        self.submit()
        self.data.write_text("bad")
        first = self.stop()
        self.assertEqual(first["decision"], "block")
        self.assertNotIn("Private output", str(first))
        self.assertIn("FAILS", self.stop()["systemMessage"])
        self.submit(turn_id="2")
        self.assertIn("FAILS", self.stop(True, turn_id="2")["systemMessage"])
        self.assertEqual(self.count.read_text(), "x")
        self.data.write_text("repaired")
        self.assertEqual(self.stop(True, turn_id="2"), {})
        self.assertEqual(self.count.read_text(), "xx")

    def test_no_second_block_after_failing_edit(self):
        self.submit("You ignored my instructions again.")
        self.data.write_text("bad")
        first = self.stop()
        self.assertIn("FBK-040", first["reason"])
        self.assertIn("project check failed", first["reason"])
        (self.repo / "attempt").write_text("new")
        second = self.stop(True)
        self.assertNotIn("decision", second)
        self.assertIn("FAILS", second["systemMessage"])
        self.assertEqual(self.count.read_text(), "xx")

    def test_unknown_outcomes(self):
        self.assertEqual(gate.execute(["missing-executable-f5b9"], self.repo, 2), "unknown")
        for text in ("", "CORE_CHECKS=0", "Ran 0 tests in 0s\n\nOK",
                     "Ran 1 test in 1s\n\nOK (skipped=1)", "Ran 1 test in 1s"):
            cmd = [sys.executable, "-c", f"print({text!r})"]
            self.assertEqual(gate.execute(cmd, self.repo, 10), "unknown")
        cmd = [sys.executable, "-c", "import time; time.sleep(10)"]
        self.assertEqual(gate.execute(cmd, self.repo, 0.05), "unknown")
        cmd = [sys.executable, "-c", r"print('Ran 1 test in 0.1s\n\nOK')"]
        self.assertEqual(gate.execute(cmd, self.repo, 10), "pass")
        self.cmd = [sys.executable, "-c", "open('extra','w').close(); print('CORE_CHECKS=1')"]
        self.submit()
        self.data.write_text("changed")
        self.assertIn("UNVERIFIED", self.stop()["systemMessage"])

    def test_cli_and_one_integrated_configuration(self):
        def call(mode, event=None):
            cmd = [sys.executable, "-I", "-B", CLI, mode, "--repo", self.repo]
            if mode == "completion-gate":
                cmd.extend(["--state", self.store, "--"])
            else:
                cmd.extend(["--observations", self.store, "--check"])
            proc = subprocess.run(cmd + self.cmd, cwd=self.repo, input=json.dumps(event).encode(),
                                  capture_output=True, check=True)
            return json.loads(proc.stdout)

        hooks = call("feedback-hooks")["hooks"]
        for key, timeout in (("Stop", 600), ("UserPromptSubmit", 60)):
            group, = hooks[key]
            handler, = group["hooks"]
            self.assertEqual(handler["timeout"], timeout)
            self.assertIn("--check", handler["command"])
        call("completion-gate", self.event("UserPromptSubmit", prompt="Edit the file"))
        self.data.write_text("bad")
        blocked = call("completion-gate", self.event("Stop", stop_hook_active=False))
        self.assertEqual(blocked["decision"], "block")
        self.data.write_text("fixed")
        self.assertEqual(call("feedback-hook", self.event("Stop", stop_hook_active=True)), {})
        self.assertEqual(self.count.read_text(), "xx")
