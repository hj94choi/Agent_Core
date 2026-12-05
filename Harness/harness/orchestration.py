"""Conservative planning only; never launches concurrent work."""
from dataclasses import dataclass
from .policy import Scope, safe_target, valid_id, valid_sha, safe_path


@dataclass(frozen=True)
class Work:
    scope: Scope
    depends_on: tuple[str, ...] = ()
    requires: tuple[str, ...] = ()


def _ids(values):
    return (type(values) is tuple and len(values) <= 64 and all(map(valid_id, values))
            and len(set(values)) == len(values))


def _dependencies(work):
    if not isinstance(work, tuple):
        raise ValueError('invalid work list')
    nodes = {}
    for item in work:
        if not isinstance(item, Work) or not isinstance(item.scope, Scope):
            raise ValueError('invalid work item')
        s = item.scope
        if not valid_id(s.task_id) or not safe_target(s.target) or not valid_sha(s.source_sha) or not isinstance(s.paths, tuple) or not s.paths or not all(map(safe_path, s.paths)) or s.task_id in nodes:
            raise ValueError('invalid work scope')
        if not isinstance(item.depends_on, tuple) or not all(valid_id(x) for x in item.depends_on):
            raise ValueError('invalid dependency')
        if not _ids(item.requires):
            raise ValueError('invalid capability requirements')
        nodes[s.task_id] = set(item.depends_on)
    if any(not deps.issubset(nodes) for deps in nodes.values()):
        raise ValueError('unknown task')
    resolved = set()
    while len(resolved) < len(nodes):
        batch = {key for key, deps in nodes.items() if key not in resolved and deps.issubset(resolved)}
        if not batch:
            raise ValueError('dependency cycle')
        resolved.update(batch)
    return nodes


@dataclass(frozen=True)
class HostCheck:
    """Fresh caller-observed eligibility of one exact planned task and token.

    policy_allowed includes permission for the actual token, not merely the
    nominal privilege label. This is metadata, not authenticated authority.
    """
    scope: Scope
    host_id: str
    token: str
    privilege: str
    policy_allowed: bool
    tools_available: bool


@dataclass(frozen=True)
class HostContext:
    """Current session binding; never restored from historical plan records."""
    host_id: str
    token: str
    checks: tuple[HostCheck, ...] = ()


def _host_eligible(work, context):
    if context is None:
        return {item.scope.task_id for item in work}
    tokens = ('STANDARD', 'ELEVATED', 'UNKNOWN')
    privileges = ('NORMAL', 'STANDARD_ONLY', 'ADMIN_REQUIRED', 'UNKNOWN')
    if (not isinstance(context, HostContext) or not valid_id(context.host_id)
            or context.token not in tokens or type(context.checks) is not tuple
            or len(context.checks) > 64):
        raise ValueError('invalid current host context')
    scopes = {item.scope.task_id: item.scope for item in work}
    eligible, seen = set(), set()
    for check in context.checks:
        if (not isinstance(check, HostCheck) or not isinstance(check.scope, Scope)
                or not valid_id(check.scope.task_id) or not safe_target(check.scope.target)
                or not valid_sha(check.scope.source_sha) or type(check.scope.paths) is not tuple
                or not check.scope.paths or not all(map(safe_path, check.scope.paths))
                or check.host_id != context.host_id or check.token != context.token
                or check.privilege not in privileges or type(check.policy_allowed) is not bool
                or type(check.tools_available) is not bool or check.scope.task_id.lower() in seen):
            raise ValueError('invalid or stale host check')
        key = check.scope.task_id
        seen.add(key.lower())
        if key not in scopes:
            # A retired or not-yet-planned task cannot become eligible.
            continue
        if scopes[key] != check.scope:
            raise ValueError('stale host task scope')
        token_ok = (context.token in ('STANDARD', 'ELEVATED') if check.privilege == 'NORMAL'
                    else context.token == 'STANDARD' if check.privilege == 'STANDARD_ONLY'
                    else context.token == 'ELEVATED' if check.privilege == 'ADMIN_REQUIRED'
                    else False)
        if token_ok and check.policy_allowed and check.tools_available:
            eligible.add(key)
    return eligible


def ready(work, completed=(), *, capabilities=(), host_context=None):
    """Return one eligible task ID in input order, or None; reject invalid graphs."""
    nodes = _dependencies(work)
    if not isinstance(completed, tuple) or not all(valid_id(x) for x in completed) or not set(completed).issubset(nodes):
        raise ValueError('invalid completed tasks')
    if not _ids(capabilities):
        raise ValueError('invalid current capabilities')
    eligible = ({item.scope.task_id for item in work if set(item.requires) <= set(capabilities)}
                & _host_eligible(work, host_context))
    done = set(completed)
    if any(not nodes[key].issubset(done) for key in done):
        raise ValueError('inconsistent completion')
    return next((key for key, deps in nodes.items() if key not in done and deps.issubset(done) and key in eligible), None)


@dataclass(frozen=True)
class Disposition:
    """Supplied observation for one exact planned scope, not authenticated evidence."""
    scope: Scope
    status: str
    evidence_ref: str


@dataclass(frozen=True)
class Continuation:
    task_id: str | None
    reason: str
    waiting: tuple[str, ...] = ()
    states: tuple[tuple[str, str], ...] = ()


def continue_work(work, outcomes=(), *, stop=False, capabilities=(), untouched=None, host_context=None):
    """Select independent unfinished work; never retry or dispatch automatically.

    Trusted callers supply scoped outcomes and global-stop conditions. A deferred
    or failed dependency is not complete. No approval or new scope is inferred.
    Capabilities are fresh, eligible observations for the current executor, not
    persisted results. Optional current host checks further restrict exact tasks;
    missing checks cannot be treated as permission. For a capability-scoped or explicit resume plan, only
    independently observed untouched IDs may be selected. Missing records are
    UNVERIFIED, never permission to retry. Legacy unscoped planning retains its
    original behavior when untouched is omitted.
    """
    nodes = _dependencies(work)
    if not nodes:
        raise ValueError('empty continuation plan')
    scopes = {item.scope.task_id: item.scope for item in work}
    if type(stop) is not bool or not isinstance(outcomes, tuple) or not _ids(capabilities):
        raise ValueError('invalid continuation input')
    observed = {}
    for outcome in outcomes:
        if (not isinstance(outcome, Disposition) or not isinstance(outcome.scope, Scope)
                or not valid_id(outcome.scope.task_id) or scopes.get(outcome.scope.task_id) != outcome.scope
                or outcome.scope.task_id in observed or not isinstance(outcome.status, str)
                or outcome.status not in ('VERIFIED', 'DEFERRED', 'BLOCKED', 'FAILED', 'OWNER_WAIT', 'UNVERIFIED')
                or not isinstance(outcome.evidence_ref, str) or not outcome.evidence_ref.strip()
                or len(outcome.evidence_ref) > 256):
            raise ValueError('invalid outcome')
        observed[outcome.scope.task_id] = outcome.status
    done = {key for key, status in observed.items() if status == 'VERIFIED'}
    if any(not nodes[key].issubset(done) for key in done):
        raise ValueError('inconsistent completion')
    portable = host_context is not None or untouched is not None or any(item.requires for item in work)
    if portable:
        untouched = () if untouched is None else untouched
        if (not _ids(untouched) or not set(untouched).issubset(nodes)
                or set(untouched).intersection(observed)):
            raise ValueError('invalid untouched tasks')
        pending = set(untouched)
    else:
        pending = set(nodes) - set(observed)
    eligible = ({item.scope.task_id for item in work if set(item.requires) <= set(capabilities)}
                & _host_eligible(work, host_context))
    waiting = tuple(key for key, deps in nodes.items() if key in pending and not deps.issubset(done))
    states = tuple((key, observed[key] if key in observed else
                    'UNVERIFIED' if key not in pending else
                    'WAITING_DEPENDENCY' if not deps.issubset(done) else
                    'GLOBAL_STOP' if stop else
                    'WAITING_CAPABILITY' if key not in eligible else 'READY') for key, deps in nodes.items())
    if stop:
        return Continuation(None, 'GLOBAL_STOP', waiting, states)
    next_id = next((key for key, status in states if status == 'READY'), None)
    if next_id is not None:
        return Continuation(next_id, 'READY', waiting, states)
    reason = ('ALL_VERIFIED' if len(done) == len(nodes) else
              'CAPABILITY_BLOCKED' if any(status == 'WAITING_CAPABILITY' for _, status in states)
              else 'BLOCKED_REMAINDER')
    return Continuation(None, reason, waiting, states)
