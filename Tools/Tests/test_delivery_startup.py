"""Keep pinned delivery equivalent to the general parser in fresh processes."""
import json
import subprocess
import sys
import unittest

from Agent_Harness.delivery import commitment
from Tools import core
from Tools.Tests.test_command_routing import PROBE


class DeliveryStartupTests(unittest.TestCase):
    def setUp(self):
        step = dict(owner="x", target="a", kind="read", after=[],
                    action="inspect", accept="matches", retry="review")
        plan = dict(goal="Verify", owner="lead", steps={"read": step})
        targets = {"a": "a" * 40}
        self.pin = commitment(plan, targets)
        self.payload = json.dumps(dict(plan=plan, targets=targets, receipts={}, control="continue")).encode()

    def invoke(self, *args, payload=None):
        run = subprocess.run([sys.executable, "-I", "-B", "-c", PROBE, "delivery", *args],
                             input=self.payload if payload is None else payload,
                             cwd=core.ROOT, capture_output=True, timeout=30)
        return run.returncode, run.stdout, set(run.stderr.decode().splitlines()[-1].split(","))

    def test_single_pin_and_wrong_pin_match_general_parser(self):
        for pin, status in ((self.pin, 1), ("0" * 64, 2)):
            fast = self.invoke("--accepted", pin)
            reference = self.invoke("--accepted=" + pin)
            self.assertEqual(fast[0], status)
            self.assertEqual(fast[:2], reference[:2])
            self.assertFalse(fast[2] & {"argparse", "pathlib", "copy"})
            self.assertIn("argparse", reference[2])
            self.assertIn("hashlib", fast[2])

    def test_extra_options_help_and_invalid_values_use_parser(self):
        for args, code in [(("--accepted", self.pin, "--sessions", "2"), 1),
                           (("--accepted", "bad"), 2), (("--accepted",), 2),
                           (("--help",), 0), (("--accept", self.pin), 2)]:
            result = self.invoke(*args)
            self.assertEqual(result[0], code)
            self.assertIn("argparse", result[2])

    def test_duplicate_key_does_not_load_the_planner(self):
        code, output, loaded = self.invoke("--accepted", self.pin, payload=b'{"a":1,"a":2}')
        self.assertEqual((code, json.loads(output)["status"]), (2, "INVALID"))
        self.assertFalse(loaded & {"Agent_Harness.delivery", "argparse", "pathlib", "hashlib"})
