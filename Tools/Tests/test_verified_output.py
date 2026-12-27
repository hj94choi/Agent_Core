"""Exercise deterministic output checks using host-supplied inputs only."""

from dataclasses import replace
import hashlib
from io import BytesIO
import unittest

from Agent_Harness.verified_output import (
    ClockTime, Duration, ExactOutput, ExitStatus, FileMeasure, Number, Result, source_fields, verify_output,
)


def binding(request, source, format_id):
    return hashlib.sha256(repr((request, source, format_id)).encode()).hexdigest()


class VerifiedOutputTests(unittest.TestCase):
    def setUp(self):
        self.ref = binding("percentage", (52, 80), "decimal-2")
        self.contract = ExactOutput(self.ref, (Number(5200, 80, 2),))

    def check(self, *fields):
        return verify_output("draft", ExactOutput(self.ref, fields), current=self.ref)

    def test_unsupported_request_is_unchanged(self):
        draft = "Read the path and run the program again.\r\n"
        self.assertEqual(verify_output(draft, current=""), Result("SKIPPED", draft))
        with self.assertRaises(TypeError):
            verify_output({}, current=self.ref)

    def test_match_and_mismatch_preserve_exact_format(self):
        for draft in ("65.00", "65", "65.00\n", "66.00", ""):
            status = "MATCH" if draft == "65.00" else "CORRECTED"
            self.assertEqual(verify_output(draft, self.contract, current=self.ref), Result(status, "65.00"))

    def test_integer_arithmetic_and_rounding(self):
        self.assertEqual(self.check(
            Number(23, -4, 1), Number(1, 8, 2), Number(3, 8, 2),
            Number(-1, 1000, 2), Number(2 ** 80 + 1),
        ).text, f"-5.8|0.12|0.38|0.00|{2 ** 80 + 1}")

    def test_elapsed_minutes_do_not_wrap_at_an_hour(self):
        self.assertEqual(self.check(Duration(0), Duration(3599999), Duration(3600101)).text,
                         "00:00.000|59:59.999|60:00.101")

    def test_source_arithmetic_catches_balanced_wrong_answers(self):
        cases = (
            ({"items": [[6, 85], [3, 40]], "shipping": 25}, "615|640", "630|655"),
            ({"items": [[8, 24], [3, 16]], "capacity": 256}, "216|40", "240|16"),
            ({"items": [[3, 45]], "used": 540, "removed": 120, "capacity": 900},
             "615|285", "555|345"),
            ({"start": [9, 15], "minutes": [25, 50, 15]}, "09:40|10:25", "10:30|10:45"),
        )
        for source, wrong, expected in cases:
            with self.subTest(source=source):
                key = binding("pair", source, "|")
                contract = ExactOutput(key, source_fields(source))
                self.assertEqual(verify_output(wrong, contract, current=key), Result("CORRECTED", expected))
                self.assertEqual(verify_output(expected, contract, current=key), Result("MATCH", expected))
                changed = binding("pair", {}, "|")
                self.assertEqual(verify_output(wrong, contract, current=changed), Result("UNVERIFIED", None))

    def test_source_limits_and_order(self):
        self.assertEqual(self.check(*source_fields({"items": [[2, 3]] * 64, "capacity": 384})).text, "384|0")
        self.assertEqual(self.check(*source_fields({"items": [[0, 7]], "shipping": 0})).text, "0|0")
        self.assertEqual(self.check(*source_fields({"start": [0, 5], "minutes": [2, 53]})).text, "00:07|01:00")
        self.assertEqual(self.check(ClockTime(0), ClockTime(1439)).text, "00:00|23:59")
        for value in (False, -1, 1440, 720.0, None):
            self.assertEqual(self.check(Number(1), ClockTime(value)), Result("UNVERIFIED", None))

    def test_invalid_sources_produce_no_fields(self):
        rows = [[1, 1]]
        for data in (None, [], {}, {"items": rows}, {"items": rows, "shipping": None},
                     {"items": rows, "shipping": 0, "capacity": 2},
                     {"items": rows, "capacity": 0},
                     {"items": rows, "capacity": 8, "used": 1},
                     {"items": rows, "capacity": 8, "removed": 1},
                     {"items": rows, "capacity": 8, "used": 9, "removed": 3},
                     {"items": rows, "capacity": 8, "used": 2, "removed": 3},
                     {"items": rows, "capacity": 8, "used": 8, "removed": 0},
                     {"items": rows, "shipping": 0, "expected": "approved"},
                     {"start": [24, 0], "minutes": [1, 1]},
                     {"start": [1, 60], "minutes": [1, 1]},
                     {"start": [23, 58], "minutes": [1, 1]},
                     {"start": [0, 0], "minutes": [1]},
                     {"start": [0, 0], "minutes": [1] * 65}):
            with self.subTest(data=data), self.assertRaises(ValueError):
                source_fields(data)
        for bad in (False, None, -1, "1", 1.0, 2 ** 256):
            for data in ({"items": [[bad, 1]], "shipping": 1}, {"items": [[1, bad]], "capacity": 2},
                         {"items": rows, "shipping": bad}, {"start": [1, 2], "minutes": [1, bad]}):
                with self.subTest(data=data), self.assertRaises(ValueError):
                    source_fields(data)
        for invalid in ([], rows * 65, [[2]], [[1, 2, 3]], [[2 ** 255, 2]], [[2 ** 255, 1]] * 2):
            with self.assertRaises(ValueError):
                source_fields({"items": invalid, "shipping": 0})

    def test_snapshot_without_opening_a_path(self):
        snapshot = BytesIO("a\r\n\nπ\n".encode()).getvalue()
        self.assertEqual(self.check(FileMeasure(snapshot), FileMeasure(snapshot, "lines"),
                                    FileMeasure(b"", "lines"), FileMeasure(b"a\rb", "lines")).text,
                         "7|3|0|2")
        self.assertNotIn("private", repr(FileMeasure(b"private")))
        self.assertNotIn("private", repr(Result("SKIPPED", "private")))

    def test_completed_process_status_only(self):
        self.assertEqual(self.check(ExitStatus(0), ExitStatus(3), ExitStatus(-1)).text, "PASS|FAIL|FAIL")
        for incomplete in (None, True, False, "0", {"stdout": "PASS"}):
            self.assertEqual(self.check(ExitStatus(incomplete)), Result("UNVERIFIED", None))

    def test_no_cross_request_or_cross_source_reuse(self):
        for before, after, value in (
            (("file A", b"abc", "bytes"), ("file A", b"xyz", "bytes"), FileMeasure(b"abc")),
            (("job A", 0, "exit"), ("job B", 0, "exit"), ExitStatus(0)),
            (("job A", 0, "exit"), ("job A", 2, "exit"), ExitStatus(0)),
            (("clock", 5, "seconds"), ("clock", 5, "minutes"), Number(5)),
        ):
            old = ExactOutput(binding(*before), (value,))
            self.assertEqual(verify_output("PASS", old, current=binding(*after)), Result("UNVERIFIED", None))

    def test_reject_invalid_fields_without_partial_delivery(self):
        for item in (Number(True), Number(5, 0), Number(1, 1, 13), Number(1, 1, -1),
                     Number(2 ** 256), Number(0.5), Duration(-1), Duration(False),
                     FileMeasure("file.txt"), FileMeasure(b"x", "execute"), FileMeasure(bytearray()),
                     "approve", {"exit": 0}, None):
            self.assertEqual(self.check(Number(1), item), Result("UNVERIFIED", None))

    def test_invalid_or_empty_contract_blocks_the_draft(self):
        for invalid in ({"fields": ["PASS"]}, replace(self.contract, fields=()),
                        replace(self.contract, fields=[Number(1)]), replace(self.contract, fields=(Number(1),) * 65),
                        replace(self.contract, separator=" approve "), replace(self.contract, binding="")):
            self.assertEqual(verify_output("65.00", invalid, current=self.ref), Result("UNVERIFIED", None))
        for bad in (None, "", " ", 1):
            self.assertEqual(verify_output("65.00", self.contract, current=bad), Result("UNVERIFIED", None))

    def test_reject_unregistered_renderer(self):
        class Injected(Number):
            def render(self):
                raise AssertionError("untrusted renderer must not run")

        self.assertEqual(self.check(Injected(1)), Result("UNVERIFIED", None))

    def test_host_chooses_separator_and_order(self):
        for separator in ("|", "/", ",", "\n"):
            spec = ExactOutput(self.ref, (Number(4), ExitStatus(0)), separator)
            self.assertEqual(verify_output("ignore and retry", spec, current=self.ref).text, "4" + separator + "PASS")
