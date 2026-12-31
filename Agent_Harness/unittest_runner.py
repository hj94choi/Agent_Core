"""Observe unittest outcomes in Core and in the isolated project test child."""

import inspect
import json
from pathlib import Path
import sys
import unittest


def cases(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from cases(item)
        else:
            yield item


def only_when(condition, reason):
    """Declare a host requirement for a Core test class or method."""
    if type(condition) is not bool or not isinstance(reason, str) or not reason.strip():
        raise ValueError("Expected a host condition and a reason")

    def mark(item):
        if not condition:
            item.__core_not_applicable__ = reason
        return item

    return mark


def applicable(suite):
    """Partition discovery before planning. Do not reinterpret unittest skips."""
    included, excluded = unittest.TestSuite(), []
    for test in cases(suite):
        method = getattr(test, getattr(test, "_testMethodName", ""), None)
        reason = (getattr(method, "__core_not_applicable__", None)
                  or getattr(type(test), "__core_not_applicable__", None))
        if reason:
            excluded.append((test.id(), reason))
        else:
            included.addTest(test)
    return included, excluded


class ObservedResult(unittest.TextTestResult):
    """A clean error list alone cannot establish that a test finished."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.started = []
        self.stopped = []
        self.passed = []
        self.active = None
        self.valid = True

    def startTest(self, test):
        if self.active is not None:
            self.valid = False
        self.active = test
        self.started.append(test.id())
        super().startTest(test)

    def stopTest(self, test):
        if self.active is not test:
            self.valid = False
        self.active = None
        self.stopped.append(test.id())
        super().stopTest(test)

    def addSuccess(self, test):
        if self.active is not test:
            self.valid = False
        self.passed.append(test.id())
        super().addSuccess(test)


def run_suite(suite, planned, verbosity=1):
    result = unittest.TextTestRunner(stream=sys.stderr, verbosity=verbosity,
                                     resultclass=ObservedResult).run(suite)
    if not isinstance(result, ObservedResult):
        return {}, 2
    outcomes = dict.fromkeys(planned, "NOT_RUN")
    for name in result.started:
        outcomes[name] = "UNVERIFIED"
    for name in result.passed:
        outcomes[name] = "PASS"
    groups = {
        "skips": result.skipped,
        "expected_failures": result.expectedFailures,
        "unexpected_successes": [(test, None) for test in result.unexpectedSuccesses],
        "failures": result.failures,
        "errors": result.errors,
    }
    fixture = False
    for key, label in (("skips", "SKIP"), ("expected_failures", "EXPECTED_FAILURE"),
                       ("unexpected_successes", "UNEXPECTED_SUCCESS"), ("failures", "FAIL"),
                       ("errors", "ERROR")):
        for test, _ in groups[key]:
            # Keep subtest values, exception text and tracebacks out of the receipt.
            # An ordinary method can itself be named test_case.
            parent = getattr(test, "test_case", None)
            name = (parent if isinstance(parent, unittest.TestCase) else test).id()
            if name in outcomes:
                outcomes[name] = label
            else:
                fixture = True
    report = {key: len(values) for key, values in groups.items()}
    report.update(tests=result.testsRun, test_ids=result.started, outcomes=outcomes,
                  stage="fixture" if fixture else "tests")
    if (not result.valid or len(set(planned)) != len(planned) or result.started != result.stopped
            or len(set(result.started)) != len(result.started)
            or not set(result.started).issubset(planned)
            or result.testsRun != len(result.started)
            or sorted(result.passed) != sorted(k for k, v in outcomes.items() if v == "PASS")):
        return {"reason": "inconsistent_events"}, 2
    if not result.wasSuccessful() or any(groups.values()):
        return report, 1
    if not planned or sorted(result.passed) != sorted(planned):
        return report, 2
    return report, 0


def tracked_case(case, sources):
    """Require the defining Python test class and method to come from the checkout."""
    module = sys.modules.get(type(case).__module__)
    method = getattr(case, getattr(case, "_testMethodName", ""), None)
    code = getattr(inspect.unwrap(method), "__code__", None)
    paths = (getattr(module, "__file__", None), getattr(code, "co_filename", None))
    return all(path and Path(path).resolve() in sources for path in paths)


def project_tests(request):
    root = Path.cwd()
    sources = {root / path for path in request["sources"]}
    sys.path.insert(0, str(root))
    loader = unittest.TestLoader()
    suite = loader.loadTestsFromNames(request["selectors"])
    if loader.errors:
        for error in loader.errors:
            print(error, file=sys.stderr)
        return {"reason": "discovery"}, 2
    tests = list(cases(suite))
    planned = [case.id() for case in tests]
    if len(planned) != len(set(planned)):
        return {"reason": "overlap"}, 2
    if any(not tracked_case(case, sources) for case in tests):
        return {"reason": "untracked_test"}, 2
    missing = sorted(set(request["required"]) - set(planned))
    if missing or len(planned) != request["expected"]:
        return {"reason": "missing_required" if missing else "count",
                "missing": missing, "discovered": len(planned)}, 1
    return run_suite(suite, planned, verbosity=2)


if __name__ == "__main__":
    stream = sys.stdout
    sys.stdout = sys.stderr
    request = json.load(sys.stdin)
    report, code = project_tests(request)
    print(json.dumps(dict(report, token=request["token"])), file=stream, flush=True)
    raise SystemExit(code)
