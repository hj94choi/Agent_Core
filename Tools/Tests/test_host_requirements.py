"""Exercise host selection without depending on the platform of the test runner."""

from contextlib import redirect_stderr
from io import StringIO
import unittest

from Agent_Harness.unittest_runner import applicable, cases, only_when, run_suite


class HostRequirements(unittest.TestCase):
    def check(self, *classes):
        suite = unittest.TestSuite(unittest.defaultTestLoader.loadTestsFromTestCase(c) for c in classes)
        selected, excluded = applicable(suite)
        with redirect_stderr(StringIO()):
            report, code = run_suite(selected, [case.id() for case in cases(selected)])
        return report, code, excluded

    def test_declared_method_and_class_are_reported_before_planning(self):
        @only_when(False, "different host")
        class Other(unittest.TestCase):
            def test_other(self):
                self.fail()

        class Current(unittest.TestCase):
            @only_when(False, "different layout")
            def test_other(self):
                self.fail()

            @only_when(True, "current host")
            def test_here(self):
                self.assertTrue(True)

        report, code, excluded = self.check(Other, Current)
        self.assertEqual((code, report["tests"], report["skips"]), (0, 1, 0))
        self.assertEqual(excluded, [(Other("test_other").id(), "different host"),
                                    (Current("test_other").id(), "different layout")])
        self.assertEqual(self.check(Other)[1], 2)

    def test_ordinary_skip_still_fails(self):
        class Skipped(unittest.TestCase):
            def test_unexpected(self):
                self.skipTest("missing evidence")

        report, code, excluded = self.check(Skipped)
        self.assertEqual((code, report["skips"], excluded), (1, 1, []))
