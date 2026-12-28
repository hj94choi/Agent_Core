"""Exercise the portable reader as a client with no project imports."""

import hashlib
import json
from pathlib import Path
import subprocess
import sys
import unittest


SCRIPT = Path(__file__).resolve().parents[2] / "Skills/verify-test-receipts/scripts/check.py"
REF = "d" * 40


def pin(raw):
    return [raw, hashlib.sha256(raw.encode()).hexdigest()]


class ReceiptClientTests(unittest.TestCase):
    def run_check(self, rows, ref=REF, *, payload=None):
        if payload is None:
            payload = json.dumps(dict(ref=ref, results=rows)).encode()
        proc = subprocess.run([sys.executable, "-I", "-B", str(SCRIPT)], input=payload,
                              capture_output=True, timeout=15)
        return proc.returncode, json.loads(proc.stdout) if proc.stdout else None

    def test_automatic_single_and_batch_preserve_exact_originals(self):
        single = pin(json.dumps(dict(commit=REF, exit=0)))
        failure = pin(f"commit={REF},exit=19")
        verified = dict(verdict="PASS", sha256=single[1], exit=0)
        self.assertEqual(self.run_check([single]), (0, [verified]))
        self.assertEqual(self.run_check([failure, single]), (1, [
            dict(verdict="FAIL", sha256=failure[1], exit=19), verified]))
        changed = [single[0] + " ", single[1]]
        code, rows = self.run_check([changed, single, [single[0], None], failure,
                                     pin(f"commit={'e' * 40},exit=0"), [single[0], single[1][:8]]])
        self.assertEqual(code, 2)
        self.assertEqual([r.get("exit") for r in rows], [None, 0, None, 19, None, None])
        self.assertEqual(rows[0], dict(verdict="UNVERIFIED", sha256=pin(changed[0])[1]))

    def test_ambiguous_data_cannot_turn_into_a_verdict(self):
        records = [pin('{"commit":"' + REF + '","exit":1,"exit":0}'),
                   pin(json.dumps(dict(commit=REF, exit=False))),
                   pin(json.dumps(dict(commit=REF, exit=0, status="FAIL"))),
                   pin(f"commit={REF},exit=0\nextra"), [None, None], None]
        code, answers = self.run_check(records)
        self.assertEqual(code, 2)
        self.assertEqual([r["verdict"] for r in answers], ["UNVERIFIED"] * len(records))
        self.assertFalse(any("exit" in r for r in answers))

    def test_request_limits(self):
        for rows, ref in [([], REF), ([None] * 33, REF), ([None], "invalid")]:
            self.assertEqual(self.run_check(rows, ref), (1, None))
        for raw in [b'{"ref":false,"ref":"' + REF.encode() + b'","results":[null]}',
                    b" " * 1_048_577, b"\xff"]:
            self.assertEqual(self.run_check([], payload=raw), (1, None))
