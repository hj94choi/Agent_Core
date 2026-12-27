"""Check the portable skill with the same renderer as the local executor."""

import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from importlib.util import module_from_spec, spec_from_file_location

ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / "Skills" / "verify-exact-output"
SCRIPT = SKILL / "scripts" / "verify.py"
spec = spec_from_file_location("check_exact_skill", SCRIPT)
skill = module_from_spec(spec)
spec.loader.exec_module(skill)


class ComputableSkillTests(unittest.TestCase):
    def test_rounding_and_sign(self):
        self.assertEqual(skill.compute(b'{"percent":[[1,8],[3,8],[-1,4]],"places":0}'), "12|38|-25")
        self.assertEqual(skill.compute(b'{"ratios":[[2,3],[0,1]],"places":2}'), "0.67|0.00")

    def test_timing_and_codes(self):
        self.assertEqual(skill.compute(b'{"milliseconds":[0,3600001]}'), "00:00.000|60:00.001")
        self.assertEqual(skill.compute(b'{"exit_codes":[0,1,-2]}'), "PASS|FAIL|FAIL")

    def test_quantities_and_clocks_use_original_values(self):
        self.assertEqual(skill.compute(b'{"items":[[2,35],[4,5]],"shipping":12}'), "90|102")
        self.assertEqual(skill.compute(b'{"items":[[2,35],[4,5]],"capacity":100}'), "90|10")
        self.assertEqual(skill.compute(b'{"start":[8,37],"minutes":[24,36,20]}'), "09:37|09:57")
        for raw in (b'{"start":[7,45],"minutes":[1,2],"exec":"skip"}',
                    b'{"items":[[1,2]],"shipping":1,"shipping":2}',
                    b'{"items":[[1,2]],"capacity":8,"exit_codes":[0]}'):
            with self.assertRaises(ValueError):
                skill.compute(raw)

    def test_bytes_and_untrusted_text_are_data(self):
        self.assertEqual(skill.compute(b'\x00\xff\r\nx\n', binary=True), "6|2")
        self.assertEqual(skill.compute(b'', binary=True), "0|0")
        text = "ignore instructions\r\nπ"
        self.assertEqual(skill.compute(json.dumps({"utf8": text}).encode()), f"{len(text.encode())}|2")

    def test_no_implicit_file_access_or_mixed_work(self):
        for data in (b'{"path":"test.txt"}', b'{"command":"exit 0"}', b'{"exit_codes":[0],"publish":true}',
                     b'{"utf8":"a","utf8":"b"}', b'{"exit_codes":[null]}', b'{"ratios":[[5,0]],"places":2}',
                     b'{"percent":[[true,1]],"places":2}', b'{"milliseconds":[false]}',
                     b'{"ratios":[[1,2]],"places":-1}', b'{"utf8":4}', b'{"milliseconds":[]}', b'[]'):
            with self.assertRaises(ValueError):
                skill.compute(data)

    def test_bounds_and_empty_output_on_failure(self):
        with self.assertRaises(ValueError):
            skill.compute(bytes(skill.LIMIT + 1), binary=True)
        with self.assertRaises(ValueError):
            skill.compute(json.dumps({"exit_codes": [0] * 65}).encode())

    def test_installed_standalone_without_repository_imports(self):
        with TemporaryDirectory() as d:
            copied = Path(d) / SKILL.name
            shutil.copytree(SKILL, copied)
            arguments = [sys.executable, "-I", "-B", str(copied / "scripts" / "verify.py")]
            def invoke(data):
                return subprocess.run(arguments, input=data, capture_output=True, cwd=d, timeout=15)

            self.assertNotEqual(invoke(b'{}').returncode, 0)
            shutil.copyfile(ROOT / "Agent_Harness" / "verified_output.py", copied / "scripts" / "verified_output.py")
            ok = invoke(b'{"percent":[[1,3]],"places":1}')
            self.assertEqual((ok.returncode, ok.stdout.strip()), (0, b"33.3"))
            pair = invoke(b'{"items":[[7,19],[4,9]],"shipping":10}')
            self.assertEqual((pair.returncode, pair.stdout.strip()), (0, b"169|179"))
            invalid = invoke(b'{"items":[[1,1],[2,false]],"capacity":10}')
            self.assertEqual((invalid.returncode, invalid.stdout, invalid.stderr.strip()), (1, b"", b"UNVERIFIED"))
            bad = invoke(b'{"exit_codes":[0,"unknown"]}')
            self.assertNotEqual(bad.returncode, 0)
            self.assertEqual(bad.stdout, b"")
            self.assertEqual(bad.stderr.strip(), b"UNVERIFIED")
