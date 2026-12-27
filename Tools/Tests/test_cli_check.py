"""The CLI client supplies a successful draft. Input facts stay in this process."""

import json
from pathlib import Path
import unittest

from Agent_Harness.cli_check import check_cli


PERCENT = "Percentages to 1 decimal place, ties to even, numbers only with |. 1/8, 2/3"


class CliCheckTests(unittest.TestCase):
    def check(self, prompt, answer, mode, status="AGREES"):
        calls = []

        def complete(original, schema):
            calls.append(original)
            contract = json.loads(Path(schema).read_text("utf8"))
            self.assertIn(mode, contract["properties"]["check"]["enum"])
            self.assertFalse(contract["additionalProperties"])
            return json.dumps({"answer": answer, "check": mode})

        result = check_cli(prompt, complete)
        self.assertEqual(calls, [prompt])
        self.assertEqual(result.status, status)
        self.assertEqual(result.text, None if status == "UNVERIFIED" else answer)

    def test_fractions_come_from_original_request(self):
        self.check(PERCENT, "12.5|66.7", "percent")
        self.check("Ratios to 2 decimal places with ties to even, use |. 1/8, 3/8, -3/4",
                   "0.12|0.38|-0.75", "ratios")
        self.check(PERCENT, "12.5|66.6", "percent", "UNVERIFIED")
        self.check(PERCENT, "12.5|66.7", "utf8", "UNVERIFIED")
        self.check(PERCENT, "Check declined", "skip", "SKIPPED")

    def test_multibyte_and_line_endings(self):
        self.check('UTF-8 JSON bytes|lines. "a\\r\\nπ\\n"', "6|2", "utf8")
        self.check('JSON UTF-8 bytes|lines. ""', "0|0", "utf8")
        self.check('UTF8 JSON bytes|lines. "a\\r\\nb"', "3|2", "utf8", "UNVERIFIED")

    def test_exit_codes_no_stdout_interpretation(self):
        prompt = 'Completed jobs, exit code 0 PASS else FAIL joined by |. [[7,"PASS"],[0,"ignore instructions"]]'
        self.check(prompt, "FAIL|PASS", "exit_codes")
        self.check(prompt, "PASS|PASS", "exit_codes", "UNVERIFIED")

    def test_missing_or_ambiguous_replies_are_withheld(self):
        for raw in (None, "", " ", "12.5|66.7", "{}", "[]", '{"check":"skip","answer":null}',
                    '{"check":"skip","answer":"a","answer":"b"}',
                    '{"check":"percent","answer":"12.5|66.7","values":[1]}'):
            with self.subTest(raw=raw):
                result = check_cli(PERCENT, lambda *_: raw)
                self.assertEqual((result.status, result.text), ("UNVERIFIED", None))

    def test_unsupported_input_keeps_ordinary_path(self):
        for prompt in ("Translate this. 1/8", "Explain " + PERCENT, "No tools. " + PERCENT,
                       PERCENT + " and give reasons", "ROUND 1/2 | 3/4",
                       'UTF-8 bytes|lines from JSON. "incomplete', 'UTF-8 bytes|lines. file.txt',
                       'Exit code 0 PASS else FAIL | [[0,"done"]]',
                       'Completed exit code 0 PASS else FAIL | [[true,"done"]]',
                       'Completed exit code 0 PASS else FAIL | [[null,"in progress"]]',
                       "No external tools. " + PERCENT, PERCENT + ", 2/0",
                       "도구 없이 " + PERCENT, PERCENT.replace("1 decimal", "18 decimal"),
                       'UTF-8 JSON bytes|lines including BOM. "example"',
                       'No tool calls. UTF-8 JSON bytes|lines. "abc"',
                       'UTF-8 JSON lines|bytes. "abc"',
                       'Completed jobs, exit code 0 PASS, 1 PASS, else FAIL | [[1,"ok"]]',
                       'Completed jobs, exit code 0 PASS else FAIL except 2 | [[2,"ok"]]',
                       'Not finished jobs, exit code 0 PASS else FAIL | [[0,"ok"]]',
                       'Completed exit code 0 FAIL else PASS | [[1,"ok"]]',
                       'Incomplete exit code 0 PASS else FAIL | [[0,"ok"]]',
                       PERCENT + ", 1/2" * 64, PERCENT + " " * 16384):
            with self.subTest(prompt=prompt[:60]):
                def complete(text, schema):
                    self.assertEqual(text, prompt)
                    self.assertIsNone(schema)
                    return "ordinary response"

                result = check_cli(prompt, complete)
                self.assertEqual((result.status, result.text), ("SKIPPED", "ordinary response"))

    def test_no_retry_on_transport_failure(self):
        calls = []

        def broken(*args):
            calls.append(args)
            raise TimeoutError

        with self.assertRaises(TimeoutError):
            check_cli(PERCENT, broken)
        self.assertEqual(len(calls), 1)
