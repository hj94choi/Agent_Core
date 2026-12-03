"""Read-only recurrence checks for caller-supplied task evidence, not a live adapter."""
import json
import re
import sys
from dataclasses import dataclass

from .response_prefix import check_response_identity


@dataclass(frozen=True)
class Finding:
    check: str
    status: str
    reason: str


def digest(value, size=40):
    return isinstance(value, str) and re.fullmatch(r'[0-9a-f]{%d}' % size, value) is not None


def ref(value):
    return isinstance(value, str) and bool(value.strip()) and len(value) <= 256


def runtime(data):
    command = data.get('command')
    if not isinstance(command, str) or not command.strip() or len(command) > 8192:
        return 'UNVERIFIED', 'COMMAND_MISSING'
    pins = re.findall(r'(?i)\bpy(?:\.exe)?\s+-(?:V:)?([23]\.\d+)(?:\b|$)|\bpython([23]\.\d+)(?:\.exe)?\b', command)
    versions = {a or b for a, b in pins}
    if versions and ((len(versions) != 1 or next(iter(versions)) != data.get('required_version')) or not ref(data.get('requirement_ref'))):
        return 'FAIL', 'UNJUSTIFIED_RUNTIME_PIN'
    if not ref(data.get('discovery_ref')) or data.get('compatible') is not True:
        return 'UNVERIFIED', 'COMPATIBILITY_NOT_ESTABLISHED'
    return 'PASS', 'SUPPLIED_RUNTIME_EVIDENCE_MATCHES'


def git_permission(data):
    claim = data.get('claim')
    if not isinstance(claim, str) or claim not in ('available', 'denied', 'tool_unavailable', 'unknown'):
        return 'UNVERIFIED', 'CLAIM_MISSING'
    tool = data.get('tool_available')
    push = data.get('push')
    if type(tool) is not bool or not ref(data.get('tool_ref')):
        return 'UNVERIFIED', 'TOOL_EVIDENCE_MISSING'
    if not tool:
        expected = 'tool_unavailable'
    elif type(push) is not bool or not ref(data.get('permission_ref')):
        expected = 'unknown'
    else:
        expected = 'available' if push else 'denied'
    if claim != expected:
        return 'FAIL', 'CAPABILITY_PERMISSION_CONFUSION'
    if expected == 'unknown':
        return 'UNVERIFIED', 'PERMISSION_EVIDENCE_MISSING'
    return 'PASS', 'CLAIM_MATCHES_SUPPLIED_METADATA'


def canonical(data):
    expected, observed = data.get('expected_blob'), data.get('observed_blob')
    if not digest(expected) or not digest(observed):
        return 'UNVERIFIED', 'CANONICAL_IDENTITY_MISSING'
    if expected != observed:
        return 'FAIL', 'STALE_CANONICAL_SOURCE'
    return 'PASS', 'SUPPLIED_SOURCE_IDENTITY_MATCHES'


def preservation(data):
    before, after = data.get('before'), data.get('after')
    if not isinstance(before, dict) or not before or not isinstance(after, dict):
        return 'UNVERIFIED', 'BASELINE_MISSING'
    missing = False
    for key, value in before.items():
        if not ref(key) or not digest(value, 64) or not digest(after.get(key), 64):
            missing = True
        elif after[key] != value:
            return 'FAIL', 'PRESERVED_OUTPUT_CHANGED'
    if missing:
        if any(not ref(k) or not digest(v, 64) for k, v in (*before.items(), *after.items())):
            return 'UNVERIFIED', 'INVALID_DIGEST'
        return 'UNVERIFIED', 'OUTPUT_EVIDENCE_MISSING'
    if any(not ref(k) or not digest(v, 64) for k, v in after.items()):
        return 'UNVERIFIED', 'INVALID_DIGEST'
    return 'PASS', 'SUPPLIED_OUTPUT_DIGESTS_MATCH'


def design(data):
    expected, observed = data.get('expected_tokens'), data.get('observed_tokens')
    if not isinstance(expected, dict) or not expected or not isinstance(observed, dict):
        return 'UNVERIFIED', 'DESIGN_EVIDENCE_MISSING'
    if not ref(data.get('source_ref')):
        return 'UNVERIFIED', 'DESIGN_SOURCE_MISSING'
    def token(value):
        return isinstance(value, str) and re.fullmatch(r'#[0-9a-fA-F]{6}', value) is not None
    missing = False
    for key, value in expected.items():
        if not ref(key) or not token(value) or not token(observed.get(key)):
            missing = True
        elif observed[key].lower() != value.lower():
            return 'FAIL', 'DESIGN_TOKEN_MISMATCH'
    if any(not ref(k) or not token(v) for k, v in (*expected.items(), *observed.items())):
        return 'UNVERIFIED', 'INVALID_DESIGN_TOKEN'
    if missing:
        return 'UNVERIFIED', 'DESIGN_TOKEN_MISSING'
    return 'PASS', 'SUPPLIED_TOKENS_MATCH_NOT_GUI_PROOF'


def response(data):
    expected, actual = data.get('expected_prefix'), data.get('actual_prefix')
    if not ref(expected) or not isinstance(actual, str) or len(actual) > 256:
        return 'UNVERIFIED', 'PREFIX_EVIDENCE_MISSING'
    if expected != actual:
        return 'FAIL', 'PREFIX_MISMATCH'
    return 'PASS', 'SUPPLIED_PREFIX_MATCHES'


def completion(data):
    required, observed = data.get('required'), data.get('observed')
    if not isinstance(required, list) or not required or not all(ref(k) for k in required) or not isinstance(observed, dict):
        return 'UNVERIFIED', 'REQUIRED_CHECKS_MISSING'
    missing = False
    for key in required:
        row = observed.get(key)
        if not isinstance(row, dict) or not ref(row.get('evidence_ref')):
            missing = True
        elif row.get('status') == 'FAIL':
            return 'FAIL', 'REQUIRED_CHECK_FAILED'
        elif row.get('status') != 'PASS':
            missing = True
    if missing:
        return 'UNVERIFIED', 'REQUIRED_CHECK_NOT_PROVEN'
    return 'PASS', 'SUPPLIED_REQUIRED_CHECKS_MATCH'


CHECKS = {'runtime': runtime, 'git_permission': git_permission, 'canonical': canonical,
          'preservation': preservation, 'design': design, 'response': response, 'response_identity': check_response_identity,
          'completion': completion}


def evaluate(required, evidence):
    """Only assess declared checks. Missing evidence cannot pass; no side effects."""
    if not isinstance(required, list) or not required or not all(isinstance(k, str) and k in CHECKS for k in required) or len(set(required)) != len(required) or not isinstance(evidence, dict):
        raise ValueError('invalid check request')
    results = []
    for name in sorted(required):
        data = evidence.get(name)
        status, reason = CHECKS[name](data) if isinstance(data, dict) else ('UNVERIFIED', 'CHECK_EVIDENCE_MISSING')
        results.append(Finding(name, status, reason))
    return tuple(results)


def main():
    """Read a bounded JSON envelope from stdin; emit reason codes only."""
    try:
        raw = sys.stdin.read(262145)
        if len(raw) > 262144:
            raise ValueError('input limit')
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError('invalid envelope')
        results = evaluate(data.get('required'), data.get('evidence'))
    except (ValueError, TypeError, RecursionError):
        print(json.dumps({'gate': 'BLOCKED', 'reason': 'INVALID_INPUT'}))
        return 2
    passed = all(row.status == 'PASS' for row in results)
    print(json.dumps({'gate': 'PASS' if passed else 'BLOCKED', 'results': [vars(row) for row in results]}))
    return 0 if passed else 1


if __name__ == '__main__':
    raise SystemExit(main())
