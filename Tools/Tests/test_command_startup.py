"""Check real CLI dependency boundaries in fresh interpreters, independent of elapsed time."""
import json
from pathlib import Path
import subprocess
import sys
import unittest

from Tools.Tests.test_orchestration import goal


ROOT = Path(__file__).resolve().parents[2]
PROBE = """
import json, runpy, sys
try:
    runpy.run_path("Tools/core.py", run_name="__main__")
finally:
    modules = [name for name in sys.modules if name.startswith("Agent_Harness.")]
    print(json.dumps(modules), file=sys.stderr)
"""
HEAVY = {"Agent_Harness.verification", "Agent_Harness.context", "Agent_Harness.unittest_runner"}


def invoke(mode, payload, expected):
    run = subprocess.run([sys.executable, "-I", "-B", "-c", PROBE, mode], cwd=ROOT,
                         input=payload.encode(), capture_output=True, timeout=30)
    if run.returncode != expected:
        raise AssertionError((mode, run.returncode, run.stdout, run.stderr))
    return run.stdout, set(json.loads(run.stderr.splitlines()[-1]))


class CommandStartupTests(unittest.TestCase):
    def delivery_input(self):
        step = dict(owner="reader", target="panel", kind="read", after=[],
                    action="reload", retry="inspect", accept="selection preserved")
        plan = dict(goal="Check selection", owner="lead", steps={"check": step})
        return json.dumps(dict(plan=plan, targets={"panel": "a" * 40}, control="continue", receipts={}))

    def test_delivery_starts_without_orchestration_or_verifier(self):
        output, loaded = invoke("delivery", self.delivery_input(), 1)
        result = json.loads(output)
        self.assertEqual((result["status"], result["next"][0]["id"]), ("CONTINUE", "check"))
        self.assertIn("Agent_Harness.delivery", loaded)
        self.assertFalse(loaded & (HEAVY | {"Agent_Harness.orchestration"}), loaded)

    def test_orchestrate_starts_without_verifier(self):
        output, loaded = invoke("orchestrate", json.dumps(goal()), 0)
        self.assertEqual(json.loads(output)["stage"], "propose")
        self.assertIn("Agent_Harness.orchestration", loaded)
        self.assertFalse(loaded & HEAVY, loaded)

    def test_duplicate_fields_fail_before_planning(self):
        nested = self.delivery_input().replace('"kind": "read"', '"kind": "write", "kind": "read"')
        repeated = '{"replies": {},' + json.dumps(goal())[1:]
        for mode, payload in (("delivery", nested), ("orchestrate", repeated)):
            with self.subTest(mode=mode):
                output, loaded = invoke(mode, payload, 2)
                result = json.loads(output)
                self.assertEqual(result["status"], "INVALID")
                self.assertIn("duplicate", result["reason"].lower())
                self.assertFalse(loaded & HEAVY, loaded)

    def test_check_still_validates_committed_context(self):
        output, loaded = invoke("check", "", 0)
        self.assertRegex(output, rb"^PASS [a-f0-9]{40} \| AOS ")
        self.assertIn("Agent_Harness.context", loaded)
        self.assertIn("Agent_Harness.verification", loaded)

    def test_prepare_still_reads_local_specification(self):
        output, loaded = invoke("prepare", "", 0)
        result = json.loads(output)
        self.assertEqual((result["status"], result["source"]), ("READY", "LOCAL_COMMIT"))
        self.assertIn(result["version"], result["text"])
        self.assertIn("Agent_Harness.context", loaded)
