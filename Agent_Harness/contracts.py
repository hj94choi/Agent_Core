"""Shared request and receipt checks without loading the execution or audit tools."""
import json
import re

from .git_source import SourceError


def _require(ok, reason):
    if not ok:
        raise ValueError(reason)


def _fields(obj, names):
    _require(isinstance(obj, dict) and obj.keys() == set(names), "Unexpected or missing fields")


def _text(value):
    return isinstance(value, str) and value.strip() == value and bool(value)


def _source(value):
    return _text(value) and re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", value) is not None


def _bytes(value):
    return json.dumps(value, sort_keys=True, allow_nan=False, separators=(",", ":")).encode("ascii")


def _digest(value):
    import hashlib

    return hashlib.sha256(_bytes(value)).hexdigest()


def _unique_fields(pairs):
    record = dict(pairs)
    if len(record) != len(pairs):
        raise ValueError("Duplicate receipt field")
    return record


_COUNTERS = {"FAIL": "failures", "ERROR": "errors", "SKIP": "skips",
             "EXPECTED_FAILURE": "expected_failures", "UNEXPECTED_SUCCESS": "unexpected_successes"}


def _names(values):
    return (isinstance(values, (list, tuple)) and all(
        isinstance(name, str) and re.fullmatch(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*", name)
        for name in values))


def _valid_report(report, expected, required):
    ids, outcomes = report.get("test_ids"), report.get("outcomes")
    if (not isinstance(ids, list) or not _names(ids) or len(set(ids)) != len(ids)
            or not isinstance(outcomes, dict) or len(outcomes) != expected
            or not _names(list(outcomes)) or not set(required).issubset(outcomes)
            or report.get("stage") not in ("tests", "fixture")
            or type(report.get("tests")) is not int or len(ids) != report["tests"]
            or {name for name, value in outcomes.items() if value != "NOT_RUN"} != set(ids)):
        return False
    values = list(outcomes.values())
    if not all(isinstance(v, str) and (v in _COUNTERS or v in ("PASS", "NOT_RUN", "UNVERIFIED"))
               for v in values):
        return False
    # Multiple failing subtests can contribute to the same test ID.
    for label, key in _COUNTERS.items():
        if type(report.get(key)) is not int or report[key] < values.count(label):
            return False
    return True


ROLE_NAMES = ("function", "future", "performance", "design")


def checked_outcomes(prior, base):
    """Validate a complete scoped result before comparison or goal review."""
    if (not isinstance(prior, dict) or prior.get("check") != "scoped_unittest"
            or prior.get("commit") != base or prior.get("completion") != "NOT_RUN"
            or prior.get("stage") != "tests" or prior.get("status") not in ("PASS", "FAIL")
            or type(prior.get("exit")) is not int or type(prior.get("expected_tests")) is not int):
        raise SourceError("Expected a scoped test receipt for the reviewed baseline.")
    outcomes = prior.get("outcomes")
    required = prior.get("required_tests")
    if (not _names(required) or len(set(required)) != len(required)
            or not outcomes or not _valid_report(prior, prior["expected_tests"], required)
            or any(v in ("UNVERIFIED", "NOT_RUN") for v in outcomes.values())):
        raise SourceError("Baseline test inventory is incomplete.")
    # The runner records ERROR last. A method can have multiple failing
    # subtests, but no later label can hide every error on a complete run.
    labels = set(outcomes.values())
    if (prior["errors"] and "ERROR" not in labels
            or prior["failures"] and labels.isdisjoint(("FAIL", "ERROR"))):
        raise SourceError("Failure counters have no matching test outcome.")
    passed = all(value == "PASS" for value in outcomes.values())
    if (passed == any(prior[k] for k in _COUNTERS.values())
            or (prior["status"], prior["exit"]) != (("PASS", 0) if passed else ("FAIL", 1))):
        raise SourceError("Baseline outcomes disagree with the reported result.")
    return outcomes
