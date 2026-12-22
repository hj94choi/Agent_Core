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
