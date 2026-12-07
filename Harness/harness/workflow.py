"""Task transitions and explicit local checkpoint records; no execution or authorization issuance."""
from dataclasses import asdict, dataclass, replace
import hashlib
import json
import os
from pathlib import Path
import stat
from .policy import Request, evaluate, matches_metadata, metadata_request, safe_path, valid_id, valid_sha
from .validation import Gate, assess, verification_identity


@dataclass(frozen=True)
class Task:
    task_id: str
    source_sha: str
    state: str = 'INITIALIZE'
    attempts: int = 0
    max_attempts: int = 2
    request: Request | None = None
    verification: tuple = ()

    def __post_init__(self):
        if not valid_id(self.task_id) or not valid_sha(self.source_sha) or type(self.max_attempts) is not int or not 1 <= self.max_attempts <= 5 or type(self.attempts) is not int or not 0 <= self.attempts <= self.max_attempts:
            raise ValueError('invalid task')
        if self.state not in ('INITIALIZE', 'PLAN', 'PREFLIGHT', 'VERIFY', 'REVIEW', 'FINALIZE', 'BLOCKED', 'CANCELLED'):
            raise ValueError('invalid state')
        if self.request is not None and (not metadata_request(self.request)
                or (self.request.task_id, self.request.source_sha) != (self.task_id, self.source_sha)):
            raise ValueError('invalid request binding')
        if self.verification != ():
            try:
                evidence, standards = self.verification
                expected = verification_identity(dict(standards), {(a, b): c for a, b, c in evidence})
            except (TypeError, ValueError) as exc:
                raise ValueError('invalid verification binding') from exc
            if self.request is None or self.verification != expected:
                raise ValueError('invalid verification binding')
        if self.state in ('VERIFY', 'REVIEW', 'FINALIZE') and (self.request is None or not self.verification or not self.attempts):
            raise ValueError('advanced state requires a bound task')


def advance(task, event, *, source_sha, decision=None, gate=None):
    """Only a simulated metadata workflow; successful state is not a release gate."""
    if task.state in ('FINALIZE', 'BLOCKED', 'CANCELLED'):
        raise ValueError('terminal task')
    if source_sha != task.source_sha:
        return replace(task, state='BLOCKED')
    if event == 'cancel':
        return replace(task, state='CANCELLED')
    if (task.state, event) == ('INITIALIZE', 'plan'):
        return replace(task, state='PLAN')
    if (task.state, event) == ('PLAN', 'preflight'):
        return replace(task, state='PREFLIGHT')
    if (task.state, event) == ('PREFLIGHT', 'metadata_decision'):
        if not matches_metadata(decision, task.request) or not task.verification or task.attempts >= task.max_attempts:
            return replace(task, state='BLOCKED')
        return replace(task, state='VERIFY', attempts=task.attempts + 1)
    if (task.state, event) == ('VERIFY', 'verified'):
        matched = (isinstance(gate, Gate) and gate.status == 'PASS'
                   and gate.reason == 'SUPPLIED_REQUIRED_EVIDENCE_MATCHES'
                   and metadata_request(task.request) and gate.request == task.request
                   and bool(gate.evidence) and bool(gate.standards)
                   and task.verification == (gate.evidence, gate.standards) and task.attempts > 0)
        return replace(task, state='REVIEW' if matched else 'BLOCKED')
    if (task.state, event) == ('REVIEW', 'finish_report'):
        return replace(task, state='FINALIZE' if metadata_request(task.request) and task.verification and task.attempts > 0 else 'BLOCKED')
    raise ValueError('invalid transition')


@dataclass(frozen=True)
class DevelopmentPlan:
    """Host-retained, private metadata; not permission to edit or publish."""
    request: Request
    host_id: str
    attempt_id: str
    risk: str
    constraints: tuple
    check_inventory: tuple
    verification: tuple

    @property
    def identity(self):
        raw = json.dumps(asdict(self), sort_keys=True, separators=(',', ':'),
                         ensure_ascii=True).encode('ascii')
        return hashlib.sha256(raw).hexdigest()


def _development_choices(values):
    if (type(values) is not dict or not 0 < len(values) <= 64
            or not all(valid_id(k) and valid_id(v) for k, v in values.items())):
        raise ValueError('invalid development choices')
    return tuple(sorted(values.items()))


def prepare_development(scope, request, *, host_id, attempt_id, approved, proposed,
                        standards, mandatory, affected, remaining, risk, remaining_inputs=None):
    """Preflight for cooperating project hosts, with no tool or write authority.

    The host independently establishes the approved constraint values, authority,
    risk and complete check inventory. Use opaque local IDs, not private text.
    A routine task selects mandatory plus affected checks; elevated tasks select
    all checks. Mandatory checks never depend on the caller's risk label. The
    host must recheck mutable authority immediately before any sensitive effect.

    Optional remaining_inputs maps a remaining check to the host-reviewed complete
    set of its file inputs (including indirect and non-code dependencies). An
    omitted or unknown input set promotes that check to affected, as does any
    intersection with the entire planned change scope. This is a conservative
    selection aid, not dependency discovery, proof of evidence reuse or a waiver
    of any mandatory check. Omission of the option preserves the existing API.
    """
    decision = evaluate(scope, request)
    if not matches_metadata(decision, request):
        return Gate('BLOCKED', decision.reason)
    try:
        if not valid_id(host_id) or not valid_id(attempt_id) or risk not in ('routine', 'elevated'):
            raise ValueError('invalid development context')
        constraints = _development_choices(approved)
        choices = _development_choices(proposed)
        if constraints != choices:
            return Gate('BLOCKED', 'DEVELOPMENT_CONSTRAINT_MISMATCH')
        if (not all(type(x) is dict for x in (mandatory, affected, remaining))
                or not mandatory or set(mandatory) & (set(affected) | set(remaining))
                or set(affected) & set(remaining)):
            raise ValueError('invalid development check inventory')
        if remaining_inputs is not None:
            if type(remaining_inputs) is not dict or not set(remaining_inputs) <= set(remaining):
                raise ValueError('invalid remaining input inventory')
            affected, remaining = dict(affected), dict(remaining)
            planned = {path.casefold() for path in request.paths}
            for key, refs in tuple(remaining.items()):
                inputs = remaining_inputs.get(key)
                if (type(inputs) is not tuple or not inputs
                        or not all(map(safe_path, inputs))
                        or any(path.casefold() in planned for path in inputs)):
                    affected[key] = refs
                    del remaining[key]
        checks = dict(mandatory)
        checks.update(affected)
        all_checks = dict(checks)
        all_checks.update(remaining)
        inventory, revisions = verification_identity(standards, all_checks)
        partitions = tuple(tuple(row for row in inventory if row[:2] in section)
                           for section in (mandatory, affected, remaining))
        selected = inventory if risk == 'elevated' else tuple(
            row for row in inventory if row[:2] in checks)
        return DevelopmentPlan(request, host_id, attempt_id, risk, constraints,
                               partitions, (selected, revisions))
    except (TypeError, ValueError):
        return Gate('BLOCKED', 'INVALID_DEVELOPMENT_PLAN')


def review_development(plan, *, host_id, attempt_id, base_sha, candidate_sha,
                       changed_paths, observed, report):
    """Review host-observed candidate, independent project checks and exact plan.

    Actual path/commit observations and evidence authenticity belong to the host.
    A PASS is only supplied-evidence acceptance, never permission to merge or
    evidence that all effects were intercepted. No source data or network I/O.
    """
    blocked = lambda reason: Gate('BLOCKED', reason)
    if not isinstance(plan, DevelopmentPlan) or not metadata_request(plan.request):
        return blocked('INVALID_DEVELOPMENT_PLAN')
    if ((host_id, attempt_id, base_sha) != (plan.host_id, plan.attempt_id, plan.request.source_sha)
            or not valid_sha(candidate_sha) or candidate_sha == base_sha):
        return blocked('DEVELOPMENT_IDENTITY_MISMATCH')
    if (type(changed_paths) is not tuple or not changed_paths
            or not all(map(safe_path, changed_paths)) or len(set(changed_paths)) != len(changed_paths)
            or not set(changed_paths) <= set(plan.request.paths)):
        return blocked('DEVELOPMENT_SCOPE_MISMATCH')
    try:
        if _development_choices(observed) != plan.constraints:
            return blocked('DEVELOPMENT_CONSTRAINT_MISMATCH')
        evidence, standards = plan.verification
        revisions = dict(standards)
        # Validate the retained plan's complete inventory, not only its selected rows.
        if (not valid_id(plan.host_id) or not valid_id(plan.attempt_id)
                or plan.risk not in ('routine', 'elevated')
                or type(plan.check_inventory) is not tuple or len(plan.check_inventory) != 3
                or not all(type(section) is tuple for section in plan.check_inventory)
                or not plan.check_inventory[0]):
            return blocked('INVALID_DEVELOPMENT_PLAN')
        mandatory, affected, remaining = plan.check_inventory
        inventory = mandatory + affected + remaining
        all_required = {(check, subject): refs for check, subject, refs in inventory}
        canonical, bound_standards = verification_identity(revisions, all_required)
        if (len(all_required) != len(inventory) or tuple(sorted(inventory)) != canonical
                or any(tuple(sorted(section)) != section for section in plan.check_inventory)):
            return blocked('INVALID_DEVELOPMENT_PLAN')
        selected = canonical if plan.risk == 'elevated' else tuple(sorted(mandatory + affected))
        required = {(check, subject): refs for check, subject, refs in selected}
        if (plan.verification != (selected, bound_standards)
                or not isinstance(report, dict) or report.get('development_plan_sha256') != plan.identity):
            return blocked('DEVELOPMENT_EVIDENCE_MISMATCH')
    except (TypeError, ValueError):
        return blocked('INVALID_DEVELOPMENT_EVIDENCE')
    request = replace(plan.request, source_sha=candidate_sha, paths=changed_paths)
    return assess(report, repository=request.target, snapshot=candidate_sha,
                  standards=revisions, required=required, request=request)


def checkpoint(task):
    """Serialize a trusted simulated task; no execution or durable storage."""
    data = {'schema_version': 1, 'task_id': task.task_id, 'source_sha': task.source_sha, 'state': task.state, 'attempts': task.attempts, 'max_attempts': task.max_attempts}
    if task.request is not None:
        data.update(schema_version=2, request=asdict(task.request), verification=task.verification)
    return data


def restore(data, *, source_sha):
    fields = {'schema_version', 'task_id', 'source_sha', 'state', 'attempts', 'max_attempts'}
    if not isinstance(data, dict) or type(data.get('schema_version')) is not int:
        raise ValueError('invalid checkpoint')
    version = data['schema_version']
    request = None
    verification = ()
    if version == 2 and set(data) == fields | {'request', 'verification'}:
        raw = data['request']
        if not isinstance(raw, dict) or set(raw) != {'task_id', 'target', 'source_sha', 'action', 'paths', 'change_sha'} or not isinstance(raw['paths'], (list, tuple)):
            raise ValueError('invalid checkpoint request')
        request = Request(**dict(raw, paths=tuple(raw['paths'])))
        try:
            if not isinstance(data['verification'], (list, tuple)):
                raise ValueError('invalid checkpoint verification')
            if data['verification']:
                evidence, standards = data['verification']
                if not isinstance(evidence, (list, tuple)) or not isinstance(standards, (list, tuple)):
                    raise ValueError('invalid checkpoint verification')
                if not all(isinstance(row, (list, tuple)) and len(row) == 3 and isinstance(row[2], (list, tuple)) for row in evidence):
                    raise ValueError('invalid checkpoint evidence')
                if not all(isinstance(row, (list, tuple)) and len(row) == 2 for row in standards):
                    raise ValueError('invalid checkpoint standards')
                verification = (tuple((a, b, tuple(c)) for a, b, c in evidence),
                                tuple((a, b) for a, b in standards))
        except (TypeError, ValueError) as exc:
            raise ValueError('invalid checkpoint verification') from exc
    elif version != 1 or set(data) != fields:
        raise ValueError('invalid checkpoint')
    elif data['state'] in ('VERIFY', 'REVIEW', 'FINALIZE'):
        raise ValueError('unbound checkpoint requires replanning')
    if not valid_sha(source_sha) or source_sha != data['source_sha']:
        raise ValueError('stale checkpoint')
    return Task(data['task_id'], data['source_sha'], data['state'], data['attempts'], data['max_attempts'], request, verification)


_CHECKPOINT_LIMIT = 4096


@dataclass(frozen=True)
class Recovery:
    status: str
    reason: str
    attempts: int
    task: Task | None = None


def _checkpoint_json(data):
    return json.dumps(data, sort_keys=True, separators=(',', ':')).encode('utf-8')


def _checkpoint_binding(task, host_id, attempt_id):
    if (not isinstance(task, Task) or not metadata_request(task.request) or not task.verification
            or not valid_id(host_id) or not valid_id(attempt_id)):
        raise ValueError('invalid checkpoint binding')
    plan = replace(task, state='INITIALIZE', attempts=0)
    return hashlib.sha256(_checkpoint_json(dict(plan=checkpoint(plan), host=host_id,
                                                attempt=attempt_id))).hexdigest()


def _checkpoint_path(directory, digest):
    if (not isinstance(digest, str) or len(digest) != 64
            or any(c not in '0123456789abcdef' for c in digest)):
        raise ValueError('invalid checkpoint digest')
    root = Path(directory).absolute()
    if root.resolve(strict=True) != root or not root.is_dir():
        raise ValueError('checkpoint directory must be an existing trusted directory')
    return root / ('checkpoint-' + digest + '.json')


def _checkpoint_regular(info):
    return (stat.S_ISREG(info.st_mode) and info.st_nlink == 1
            and not (getattr(info, 'st_file_attributes', 0)
                     & getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0)))


def _read_checkpoint(path, digest):
    before = path.lstat()
    if not _checkpoint_regular(before) or not 0 < before.st_size <= _CHECKPOINT_LIMIT:
        raise ValueError('invalid checkpoint file')
    flags = os.O_RDONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0)
    with os.fdopen(os.open(path, flags), 'rb') as handle:
        opened = os.fstat(handle.fileno())
        if (not _checkpoint_regular(opened)
                or (opened.st_dev, opened.st_ino) != (before.st_dev, before.st_ino)):
            raise ValueError('checkpoint file changed')
        raw = handle.read(_CHECKPOINT_LIMIT + 1)
    if len(raw) > _CHECKPOINT_LIMIT or hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError('checkpoint digest mismatch')
    return raw


def save_checkpoint(directory, task, *, host_id, attempt_id):
    """Store a redacted immutable record in a caller-owned private directory.

    No path/evidence contents or approvals are persisted. The caller must retain
    the returned digest separately as the trusted latest receipt. Existing
    identical records are reused; partial/conflicting files are never replaced.
    Not an adversarial filesystem sandbox or power-loss durability guarantee.
    """
    binding = _checkpoint_binding(task, host_id, attempt_id)
    raw = _checkpoint_json(dict(schema_version=1, binding=binding,
                                state=task.state, attempts=task.attempts))
    digest = hashlib.sha256(raw).hexdigest()
    path = _checkpoint_path(directory, digest)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_BINARY', 0)
    try:
        fd = os.open(path, flags, 0o600)
    except FileExistsError:
        if _read_checkpoint(path, digest) != raw:
            raise ValueError('checkpoint conflict')
    except PermissionError:
        # Windows may report EACCES instead of EEXIST for an existing directory.
        # Normalize only a verified nonregular collision, not real access errors.
        try:
            existing = path.lstat()
        except OSError:
            existing = None
        if existing is not None and not _checkpoint_regular(existing):
            raise ValueError('invalid checkpoint file') from None
        raise
    else:
        with os.fdopen(fd, 'wb') as handle:
            handle.write(raw)
            handle.flush()
            os.fsync(handle.fileno())
    return digest


def resume_checkpoint(directory, digest, *, current, host_id, attempt_id, snapshot, standards):
    """Reconcile a pinned record with fresh trusted read-only plan metadata.

    Never restore a success state, reset consumed attempts, or repeat an
    interrupted execution. A digest is identity evidence, not authentication;
    the caller must supply the latest trusted receipt and current observations.
    """
    binding = _checkpoint_binding(current, host_id, attempt_id)
    if (current.state != 'INITIALIZE' or current.attempts != 0
            or not isinstance(snapshot, tuple) or len(snapshot) != 2
            or snapshot[0] != current.source_sha or snapshot[1] is not False
            or not isinstance(standards, dict) or standards != dict(current.verification[1])):
        raise ValueError('checkpoint current plan not verified')
    raw = _read_checkpoint(_checkpoint_path(directory, digest), digest)
    record = json.loads(raw)
    if (not isinstance(record, dict) or set(record) != {'schema_version', 'binding', 'state', 'attempts'}
            or type(record['schema_version']) is not int or record['schema_version'] != 1
            or record['binding'] != binding or _checkpoint_json(record) != raw):
        raise ValueError('checkpoint binding mismatch')
    prior = replace(current, state=record['state'], attempts=record['attempts'])
    if prior.state in ('FINALIZE', 'BLOCKED', 'CANCELLED'):
        return Recovery('BLOCKED', 'TERMINAL_CHECKPOINT_REVIEW_REQUIRED', prior.attempts)
    if prior.attempts >= prior.max_attempts:
        return Recovery('BLOCKED', 'RETRY_BUDGET_EXHAUSTED', prior.attempts)
    if prior.attempts or prior.state in ('VERIFY', 'REVIEW'):
        return Recovery('BLOCKED', 'RECONCILIATION_REQUIRED', prior.attempts)
    return Recovery('PREFLIGHT_REQUIRED', 'RECHECK_REQUIRED', prior.attempts,
                    replace(prior, state='PREFLIGHT'))
