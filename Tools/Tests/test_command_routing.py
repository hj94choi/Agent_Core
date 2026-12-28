"""Exact JSON commands skip the option parser without changing its other routes."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from Agent_Harness.delivery import commitment, delivery
from Agent_Harness.orchestration import orchestrate
from Tools import core
from Tools.Tests.test_orchestration import goal


PROBE = """
import runpy, sys
before = set(sys.modules)
try:
    runpy.run_path("Tools/core.py", run_name="__main__")
finally:
    print(",".join(sorted(set(sys.modules) - before)), file=sys.stderr)
"""


class CommandRoutingTests(unittest.TestCase):
    def setUp(self):
        step = dict(owner="x", target="a", kind="read", after=[],
                    action="inspect", accept="matches", retry="review")
        plan = dict(goal="Verify", owner="lead", steps={"read": step})
        self.request = dict(plan=plan, targets={"a": "a" * 40}, receipts={}, control="continue")

    def invoke(self, argv, payload):
        stream = io.TextIOWrapper(io.BytesIO(payload))
        with stream, patch.object(sys, "stdin", stream), redirect_stdout(io.StringIO()) as out:
            code = core.main(argv, root=core.ROOT)
        return code, json.loads(out.getvalue())

    def help_text(self, *args):
        with redirect_stdout(io.StringIO()) as output, self.assertRaises(SystemExit) as result:
            core.main([*args, "--help"])
        self.assertEqual(result.exception.code, 0)
        return output.getvalue()

    def test_help_lists_each_command_and_scopes_its_options(self):
        commands = {
            "instructions": "--output", "snapshot": "--output", "check": "--ref",
            "prepare": "--live", "paths": "--ref", "audit": "--unit-test",
            "verify": "--baseline-receipt", "orchestrate": "--help", "delivery": "--accepted",
            "protect": "--backup", "recover": "--sha256", "feedback": "--repo",
            "feedback-hook": "--observations", "feedback-hooks": "--observations",
            "outcome": "--accepted", "test-evidence": "--target-test",
        }
        top = self.help_text()
        for name, option in commands.items():
            with self.subTest(name=name):
                self.assertRegex(top, rf"(?m)^\s+{name}\s")
                help_text = self.help_text(name)
                self.assertIn(option, help_text)
                self.assertEqual("--live" in help_text, name == "prepare")
                self.assertEqual("--unit-test" in help_text, name == "audit")
                self.assertEqual("--sha256" in help_text, name == "recover")

    def test_invalid_combinations_stop_before_dispatch(self):
        for argv in (["check", "--output", "file"], ["verify", "--unit-test", "case"],
                     ["feedback-hook", "--repo", ".", "--obs", "store"],
                     ["feedback-hooks", "--repo", "."], ["delivery", "--repo", "."],
                     ["protect", "--repo", ".", "--backup", "folder", "--allow-path", "a",
                      "--sha256", "0" * 64],
                     ["recover", "--repo", ".", "--backup", "folder", "--allow-path", "a"]):
            with self.subTest(argv=argv), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as err:
                core.main(argv)
            self.assertEqual(err.exception.code, 2)

    def test_legacy_leading_options_preserve_values_and_order(self):
        with patch("Agent_Harness.context.prepare_context", return_value={"status": "READY"}) as prepare:
            self.assertEqual(self.invoke(["--ref", "check", "prepare", "--live"], b"")[0], 0)
            prepare.assert_called_once_with(core.ROOT, True, "check", recheck=False)
        with patch.object(core, "review", return_value=0) as review:
            self.assertEqual(core.main(["--allow-path", "verify", "audit", "--allow-path", "b",
                                        "--base-ref", "old", "--ref", "new"]), 0)
            args = review.call_args.args[0]
            self.assertEqual((args.mode, args.allow_path), ("audit", ["verify", "b"]))

    def test_copy_commands_pass_only_the_selected_paths_and_recovery_digest(self):
        options = ["--repo", "project", "--backup", "copy", "--allow-path", "a", "--allow-path", "b"]
        for mode, digest in (("protect", None), ("recover", "a" * 64)):
            argv = [mode, *options] + (["--sha256", digest] if digest else [])
            with self.subTest(mode=mode), patch("Agent_Harness.workspace.recovery_copy", return_value={}) as copy:
                self.assertEqual(self.invoke(argv, b""), (0, {}))
                copy.assert_called_once_with(Path("project"), Path("copy"), ["a", "b"], restore=digest)

    def test_exact_commands_match_library_without_loading_parser_or_paths(self):
        request = goal()
        cases = (("delivery", self.request, 1, delivery(**self.request)),
                 ("orchestrate", request, 0, orchestrate(request)))
        for command, data, code, expected in cases:
            with self.subTest(command=command):
                payload = json.dumps(data).encode("utf-8-sig")
                run = subprocess.run([sys.executable, "-I", "-B", "-c", PROBE, command],
                                     input=payload, cwd=core.ROOT, capture_output=True, timeout=30)
                self.assertEqual(run.returncode, code, run.stderr)
                self.assertEqual(json.loads(run.stdout), expected)
                loaded = set(run.stderr.decode().splitlines()[-1].split(","))
                self.assertIn("Agent_Harness.contracts", loaded)
                self.assertFalse(loaded & {"argparse", "pathlib"}, loaded)
                self.assertEqual(self.invoke((command,), payload), (code, expected))

    def test_input_limit_and_malformed_input_still_fail_closed(self):
        for command in ("delivery", "orchestrate"):
            for payload in (b" " * 1_048_577, b"\xff", b'{"check":1,"check":2}'):
                with self.subTest(command=command, size=len(payload)):
                    code, output = self.invoke([command], payload)
                    self.assertEqual((code, output["status"]), (2, "INVALID"))
                    if len(payload) > 1_048_576:
                        self.assertIn("1 MiB", output["reason"])

    def test_options_still_use_parser_and_explicit_pin(self):
        self.assertIsInstance(core.ROOT, Path)
        pin = commitment(self.request["plan"], self.request["targets"])
        args = ["delivery", "--accepted", pin, "--sessions", "1"]
        code, result = self.invoke(args, json.dumps(self.request).encode())
        self.assertEqual((code, result["bound"], result["sessions"][0]["id"]), (1, True, "read"))
        for argv in (["delivery", "--sess", "1"], ["orchestrate", "--ref", "HEAD"],
                     ["--ref", "HEAD", "orchestrate"]):
            with self.subTest(argv=argv), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as err:
                self.invoke(argv, b"{}")
            self.assertEqual(err.exception.code, 2)
