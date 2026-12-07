"""Read-only recurrence checks for caller-supplied task evidence, not a live adapter."""
import hashlib
import json
import re
import sys
from dataclasses import dataclass

from .response_prefix import check_response_identity
from .feedback import propose
from .policy import valid_id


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

def command_delivery(data):
    """Check a single controlled command artifact against a separately trusted contract.

    The caller selects applicable metadata/behavior requirements and obtains independent
    review evidence. No parsing or execution of arbitrary scripts, no semantic proof
    from keywords, no authentication of the caller, no hosted-response interception.
    Only the exact single-block LF representation is supported; arbitrary Markdown
    or multi-block handoffs must be reviewed separately by their actual controller.
    """
    contract, command, draft = (data.get(k) for k in ('contract', 'command', 'draft'))
    unknown = ('UNVERIFIED', 'COMMAND_DELIVERY_CONTRACT_MISSING')
    if (type(contract) is not dict or set(contract) != {'context_line', 'language', 'source_ref', 'required'}
            or not ref(contract.get('source_ref'))):
        return unknown
    line, language, required = (contract[k] for k in ('context_line', 'language', 'required'))
    if (not isinstance(line, str) or not 0 < len(line) <= 1024 or not line.isprintable()
            or line != line.strip() or '```' in line or '~~~' in line
            or not isinstance(language, str) or re.fullmatch(r'[A-Za-z0-9_+-]{1,32}', language) is None
            or type(required) is not dict or not 1 <= len(required) <= 64
            or not all(ref(k) and ref(v) for k, v in required.items())
            or len(set(required.values())) != len(required)):
        return unknown
    if (not isinstance(command, str) or not command.strip() or len(command) > 65536
            or any(c in command for c in ('\x00', '\r', '```', '~~~'))
            or any(ord(c) < 32 and c not in '\n\t' for c in command)
            or not isinstance(draft, str) or len(draft) > 68000):
        return 'UNVERIFIED', 'COMMAND_ARTIFACT_INVALID'
    expected = f'{line}\n```{language}\n{command}\n```\n'
    if draft != expected:
        return 'FAIL', 'COMMAND_ARTIFACT_CONTEXT_OR_CONTENT_MISMATCH'
    try:
        artifact_sha = hashlib.sha256(draft.encode('utf-8')).hexdigest()
        contract_sha = hashlib.sha256(json.dumps(contract, ensure_ascii=True, sort_keys=True,
                                                  separators=(',', ':')).encode('ascii')).hexdigest()
    except UnicodeError:
        return 'UNVERIFIED', 'COMMAND_ARTIFACT_INVALID'
    observed = data.get('observed')
    if type(observed) is not dict or not set(observed) <= set(required):
        return 'UNVERIFIED', 'COMMAND_REVIEW_EVIDENCE_MISMATCH'
    # Reuse the existing completion gate for failure precedence and missing checks.
    # Evidence is only applicable to the exact rendered artifact and planned ref.
    matched = {key: row for key, row in observed.items()
               if type(row) is dict and row.get('artifact_sha256') == artifact_sha
               and row.get('contract_sha256') == contract_sha
               and row.get('evidence_ref') == required[key]}
    status, reason = completion({'required': list(required), 'observed': matched})
    if status != 'PASS':
        return status, reason
    return 'PASS', 'SUPPLIED_COMMAND_REVIEW_MATCHES_NOT_RUNTIME_PROOF'


CHECKS = {'runtime': runtime, 'git_permission': git_permission, 'canonical': canonical,
          'preservation': preservation, 'design': design, 'response': response, 'response_identity': check_response_identity,
          'completion': completion, 'command_delivery': command_delivery}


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


def _choices(rows):
    """Bound plain-text choices; the host must render them as text, never code."""
    if type(rows) is not list or len(rows) > 8:
        raise ValueError('invalid choices')
    result = []
    for row in rows:
        if type(row) is not dict or set(row) != {'label', 'instruction'}:
            raise ValueError('invalid choice')
        label, instruction = row['label'], row['instruction']
        if not all(isinstance(v, str) and 0 < len(v) <= limit and v == v.strip()
                   and v.isprintable() for v, limit in ((label, 120), (instruction, 4096))):
            raise ValueError('invalid choice text')
        result.append((label, instruction))
    if len({label for label, _ in result}) != len(result) or len({text for _, text in result}) != len(result):
        raise ValueError('ambiguous choices')
    return tuple(result)


def _execution_report(contract, evidence, body, observation_sha256):
    """Bind controlled report text to a separately pinned host observation.

    The host owns the observed stages, evidence, sanitization and freshness.
    This is not authentication of a host or semantic validation of free prose.
    """
    unknown = ('UNVERIFIED', 'EXECUTION_OBSERVATION_REQUIRED')
    plan, record = contract.get('execution'), evidence.get('execution_report')
    if (not digest(observation_sha256, 64) or type(plan) is not dict
            or set(plan) != {'attempt_id', 'required'} or not valid_id(plan['attempt_id'])
            or type(record) is not dict
            or set(record) != {'task_id', 'source_sha', 'attempt_id', 'prefix', 'rows'}):
        return unknown
    required = plan['required']
    if (type(required) is not list or not 1 <= len(required) <= 64
            or not all(map(valid_id, required)) or len(set(required)) != len(required)):
        return unknown
    if hashlib.sha256(json.dumps(record, sort_keys=True, ensure_ascii=True,
                                  separators=(',', ':')).encode('ascii')).hexdigest() != observation_sha256:
        return 'UNVERIFIED', 'EXECUTION_OBSERVATION_MISMATCH'
    if (record['task_id'], record['source_sha'], record['attempt_id']) != (
            contract['task_id'], contract['source_sha'], plan['attempt_id']):
        return 'UNVERIFIED', 'EXECUTION_IDENTITY_MISMATCH'
    def line(value, limit):
        return (isinstance(value, str) and 0 < len(value) <= limit
                and value == value.strip() and value.isprintable())
    prefix, rows = record['prefix'], record['rows']
    if ((prefix is not None and not line(prefix, 256)) or type(rows) is not list
            or len(rows) != len(required)):
        return unknown
    rendered = [] if prefix is None else [prefix]
    statuses = []
    for name, row in zip(required, rows):
        if (type(row) is not dict or set(row) != {'id', 'status', 'detail', 'evidence_ref'}
                or row['id'] != name or row['status'] not in (
                    'PASS', 'FAIL', 'NOT_RUN', 'UNVERIFIED', 'BLOCKED', 'INFRA_ERROR', 'CONFIG_ERROR')
                or not line(row['detail'], 512) or not line(row['evidence_ref'], 256)):
            return unknown
        statuses.append(row['status'])
        rendered.append(f"{name}: {row['status']} | {row['detail']}")
    if body != '\n'.join(rendered):
        return 'FAIL', 'EXECUTION_REPORT_MISMATCH'
    if contract['reason'] == 'ALL_VERIFIED' and any(status != 'PASS' for status in statuses):
        return 'FAIL', 'EXECUTION_NOT_ALL_VERIFIED'
    return 'PASS', 'SUPPLIED_EXECUTION_OBSERVATION_MATCHES'


def _prepare_response(data, observation_sha256=None):
    """Prepare a reviewed response for a trusted controller, not a hosted-chat hook.

    The controller must obtain the continuation from its current planning/outcome
    state, decide whether the surface actually needs user action, and independently
    review the exact envelope. Only a missing choice list can be repaired, from
    that reviewed contract. No user action, authority or semantic PASS is inferred.
    The caller must retain returned feedback and deliver only a PASS artifact.
    """
    if type(data) is not dict or set(data) != {'contract', 'draft', 'required', 'evidence'}:
        raise ValueError('invalid response envelope')
    contract, draft = data['contract'], data['draft']
    fields = {'source_ref', 'task_id', 'source_sha', 'reason', 'next_task_id', 'user_action', 'choices'}
    if (type(contract) is not dict or set(contract) not in (fields, fields | {'execution'})
            or not ref(contract['source_ref'])
            or not valid_id(contract['task_id']) or not digest(contract['source_sha'])):
        raise ValueError('invalid response contract')
    reason, next_id, action = (contract[k] for k in ('reason', 'next_task_id', 'user_action'))
    expected = _choices(contract['choices'])
    modes = {'READY': ('NONE', 'USER_TURN'), 'ALL_VERIFIED': ('NONE',), 'GLOBAL_STOP': ('NONE',),
             'CAPABILITY_BLOCKED': ('NONE', 'OWNER_DECISION', 'HANDOFF'),
             'BLOCKED_REMAINDER': ('NONE', 'OWNER_DECISION', 'HANDOFF')}
    if (not isinstance(reason, str) or reason not in modes or action not in modes[reason]
            or (not valid_id(next_id) if reason == 'READY' else next_id is not None)
            or bool(expected) != (action != 'NONE')):
        raise ValueError('invalid continuation contract')
    if (type(draft) is not dict or set(draft) not in ({'body'}, {'body', 'choices'})
            or not isinstance(draft['body'], str) or not draft['body'].strip()
            or len(draft['body']) > 65536
            or any(not c.isprintable() and c not in '\n\t' for c in draft['body'])):
        raise ValueError('invalid response draft')
    body = draft['body']
    actual = _choices(draft.get('choices', []))
    before = json.dumps(data, sort_keys=True,
                        ensure_ascii=True, separators=(',', ':')).encode('ascii')

    def feedback(reason_code, *, corrected=None, confirmed=True):
        after = (json.dumps(dict(data, draft=corrected), sort_keys=True,
                            ensure_ascii=True, separators=(',', ':')).encode('ascii')
                 if corrected is not None else before)
        old_sha, new_sha = hashlib.sha1(before).hexdigest(), hashlib.sha1(after).hexdigest()
        proposal = propose(cause='noncompliance' if confirmed else None, evidence_sha=old_sha,
                           previous_condition=old_sha, current_condition=new_sha, attempts=0, limit=1)
        return dict(reason=reason_code, task_id=contract['task_id'], source_sha=contract['source_sha'],
                    evidence_sha256=hashlib.sha256(before).hexdigest(),
                    corrected_sha256=hashlib.sha256(after).hexdigest() if proposal.retry_allowed else None,
                    next_step=proposal.next_step, corrected=proposal.retry_allowed)

    def blocked(reason_code, *, confirmed=True):
        return dict(gate='BLOCKED', reason=reason_code, feedback=feedback(reason_code, confirmed=confirmed))

    # A READY task is not a reason to ask for approval. Only the independently
    # observed surface constraint may require a user turn instead of continuing.
    if reason == 'READY' and action == 'NONE':
        return blocked('INDEPENDENT_WORK_REMAINS')
    required, evidence = data['required'], data['evidence']
    if not isinstance(required, list) or 'command_delivery' in required or not isinstance(evidence, dict):
        raise ValueError('invalid response checks')
    if reason == 'ALL_VERIFIED' and 'completion' not in required:
        return blocked('COMPLETION_CHECK_REQUIRED', confirmed=False)
    if ('execution' in contract or 'execution_report' in evidence or observation_sha256 is not None):
        status, code = _execution_report(contract, evidence, body, observation_sha256)
        if status != 'PASS':
            return blocked(code, confirmed=status == 'FAIL')
    evidence = dict(evidence)
    for name in ('response', 'response_identity'):
        if name in required and isinstance(evidence.get(name), dict):
            # Observe the actual rendered first line, not the draft's assertion.
            evidence[name] = dict(evidence[name], actual_prefix=body.split('\n', 1)[0])
    results = evaluate(required, evidence)
    failed = next((row for row in results if row.status == 'FAIL'), None)
    if failed is None:
        failed = next((row for row in results if row.status != 'PASS'), None)
    if failed is not None:
        return blocked(failed.reason, confirmed=failed.status == 'FAIL')
    event = None
    if actual != expected:
        if actual or not expected:
            return blocked('CONTINUATION_CHOICES_MISMATCH')
        # One deterministic correction, not a model retry or a work replay.
        corrected = dict(draft, choices=contract['choices'])
        event = feedback('CONTINUATION_OMITTED', corrected=corrected)
        if not event['corrected'] or _choices(corrected['choices']) != expected:
            return blocked('CONTINUATION_CORRECTION_BLOCKED')
        actual = expected
    return dict(gate='PASS', reason='REVIEWED_RESPONSE_READY', body=body,
                choices=actual, feedback=event)


def prepare_reviewed_response(raw, review_sha256, *, observation_sha256=None):
    """Shared byte-pinned response entry point for terminal and interactive hosts.

    The expected digest must come from an independent current review. This API
    does not authenticate the controller or submit a choice. A host must retain
    feedback before rendering a PASS result, and bind its actual controls to the
    returned exact choices; a direct draft-rendering bypass is not protected.
    For controlled execution reports, the observation digest must be obtained
    separately from the draft and bound to the current host-observed attempt.
    """
    def blocked(reason):
        return dict(gate='BLOCKED', reason=reason, feedback=None)

    if not digest(review_sha256, 64):
        return blocked('REVIEW_IDENTITY_REQUIRED')
    if type(raw) is not bytes or not 0 < len(raw) <= 262144:
        return blocked('INVALID_INPUT')
    if hashlib.sha256(raw).hexdigest() != review_sha256:
        return blocked('REVIEW_IDENTITY_MISMATCH')
    try:
        return _prepare_response(json.loads(raw.decode('utf-8'), object_pairs_hook=_unique_fields),
                                 observation_sha256)
    except (ValueError, TypeError, RecursionError):
        return blocked('INVALID_INPUT')


def _deliver_response(raw, review_sha256, observation_sha256=None):
    result = prepare_reviewed_response(raw, review_sha256, observation_sha256=observation_sha256)
    if result['feedback'] is not None:
        # A host retains this sanitized receipt in its existing evidence route.
        sys.stderr.write(json.dumps(result['feedback'], sort_keys=True) + '\n')
        sys.stderr.flush()
    if result['gate'] != 'PASS':
        print(json.dumps({'gate': result['gate'], 'reason': result['reason']}))
        return 2 if result['reason'] in ('INVALID_INPUT', 'REVIEW_IDENTITY_REQUIRED') else 1
    # The terminal is a plain-text fallback; interactive hosts render the same
    # approved choices and submit only after an actual user selection.
    text = result['body']
    if not text.endswith('\n'):
        text += '\n'
    for label, instruction in result['choices']:
        text += '\n' + label + '\n' + instruction + '\n'
    sys.stdout.buffer.write(text.encode('utf-8'))
    return 0


def _unique_fields(pairs):
    value = dict(pairs)
    if len(value) != len(pairs):
        raise ValueError('duplicate review field')
    return value


def main():
    """Deliver only the exact independently pinned, reviewed UTF-8 envelope.

    The trusted controller must obtain the current review digest separately from
    the draft producer. The digest binds bytes, not authority, freshness or UI
    behavior. This entry point never executes the artifact.
    """
    args = sys.argv[1:]
    deliver = bool(args) and args[0] in ('--deliver-reviewed', '--deliver-response')
    observation = None
    if (deliver and args[0] == '--deliver-response' and len(args) == 5
            and args[3] == '--observation-sha256' and digest(args[4], 64)):
        observation = args[4]
        args = args[:3]
    if deliver and (len(args) != 3 or args[1] != '--review-sha256' or not digest(args[2], 64)):
        print(json.dumps({'gate': 'BLOCKED', 'reason': 'REVIEW_IDENTITY_REQUIRED'}))
        return 2
    if args and not deliver:
        print(json.dumps({'gate': 'BLOCKED', 'reason': 'INVALID_ARGUMENTS'}))
        return 2
    try:
        raw = sys.stdin.buffer.read(262145)
        if deliver and args[0] == '--deliver-response':
            return _deliver_response(raw, args[2], observation)
        if not 0 < len(raw) <= 262144:
            raise ValueError('input limit')
        if deliver and hashlib.sha256(raw).hexdigest() != args[2]:
            print(json.dumps({'gate': 'BLOCKED', 'reason': 'REVIEW_IDENTITY_MISMATCH'}))
            return 1
        data = json.loads(raw.decode('utf-8'), object_pairs_hook=_unique_fields)
        if not isinstance(data, dict):
            raise ValueError('invalid envelope')
        results = evaluate(data.get('required'), data.get('evidence'))
        if deliver and 'command_delivery' not in data['required']:
            raise ValueError('command delivery check required')
    except (ValueError, TypeError, RecursionError):
        print(json.dumps({'gate': 'BLOCKED', 'reason': 'INVALID_INPUT'}))
        return 2
    passed = all(row.status == 'PASS' for row in results)
    if deliver and passed:
        sys.stdout.buffer.write(data['evidence']['command_delivery']['draft'].encode('utf-8'))
    else:
        print(json.dumps({'gate': 'PASS' if passed else 'BLOCKED', 'results': [vars(row) for row in results]}))
    return 0 if passed else 1


if __name__ == '__main__':
    raise SystemExit(main())
