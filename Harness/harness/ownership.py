"""Ownership proposals for cooperating planners; no storage, authority or dispatch."""
from dataclasses import asdict, dataclass
import hashlib
import json

from .orchestration import Continuation, Disposition, continue_work
from .policy import Scope, safe_path, safe_target, valid_id, valid_sha

_MAX_CLAIMS = 64
_MAX_PATHS = 128


@dataclass(frozen=True)
class Claim:
    scope: Scope
    executor: str
    token: str
    generation: int


@dataclass(frozen=True)
class Ledger:
    generation: int
    claims: tuple[Claim, ...] = ()


def _scope_ok(scope):
    return (isinstance(scope, Scope) and valid_id(scope.task_id)
            and safe_target(scope.target) and valid_sha(scope.source_sha)
            and isinstance(scope.paths, tuple) and 0 < len(scope.paths) <= _MAX_PATHS
            and all(map(safe_path, scope.paths))
            and len({p.lower() for p in scope.paths}) == len(scope.paths))


def _overlap(a, b):
    if a.task_id.lower() == b.task_id.lower():
        return True
    if a.target.lower() != b.target.lower():
        return False
    # Until integration reconciles the baseline, serialize different revisions.
    if a.source_sha != b.source_sha:
        return True
    for x in a.paths:
        for y in b.paths:
            x_lower, y_lower = x.lower(), y.lower()
            if (x_lower == y_lower or x_lower.startswith(y_lower + '/')
                    or y_lower.startswith(x_lower + '/')):
                return True
    return False


def _claim_ok(claim):
    return (isinstance(claim, Claim) and _scope_ok(claim.scope)
            and valid_id(claim.executor) and valid_id(claim.token)
            and type(claim.generation) is int and 0 < claim.generation < 2**63)


def _validate(ledger):
    if (not isinstance(ledger, Ledger) or type(ledger.generation) is not int
            or not 0 <= ledger.generation < 2**63 or not isinstance(ledger.claims, tuple)
            or len(ledger.claims) > _MAX_CLAIMS or not all(map(_claim_ok, ledger.claims))):
        raise ValueError('invalid ownership ledger')
    for i, claim in enumerate(ledger.claims):
        if claim.generation > ledger.generation:
            raise ValueError('invalid claim generation')
        if any(claim.generation == other.generation or claim.token.lower() == other.token.lower()
               or _overlap(claim.scope, other.scope)
               for other in ledger.claims[:i]):
            raise ValueError('conflicting ownership ledger')


def snapshot_bytes(ledger):
    _validate(ledger)
    return json.dumps(asdict(ledger), sort_keys=True, separators=(',', ':')).encode('ascii')


def identity(ledger):
    return hashlib.sha256(snapshot_bytes(ledger)).hexdigest()


def _expected(ledger, expected):
    if identity(ledger) != expected:
        raise ValueError('stale ownership snapshot')


def plan(work, outcomes, ledger, *, stop=False, capabilities=(), untouched=None):
    """Skip occupied scopes while preserving dependency and global-stop rules."""
    _validate(ledger)
    if not isinstance(work, tuple) or not 0 < len(work) <= _MAX_CLAIMS:
        raise ValueError('invalid ownership work list')
    step = continue_work(work, outcomes, stop=stop, capabilities=capabilities, untouched=untouched)
    scopes = {item.scope.task_id: item.scope for item in work}
    if not all(map(_scope_ok, scopes.values())) or len({s.lower() for s in scopes}) != len(scopes):
        raise ValueError('invalid ownership work scope')
    occupied = {key for key, scope in scopes.items()
                if any(_overlap(scope, claim.scope) for claim in ledger.claims)}
    # A verified observation is not a released ownership claim. Prevent its
    # dependents from starting until reconciliation, including indirect ones.
    unreconciled = {key for key, status in step.states
                    if status == 'VERIFIED' and key in occupied}
    while True:
        expanded = unreconciled | {item.scope.task_id for item in work
                                  if unreconciled.intersection(item.depends_on)}
        if expanded == unreconciled:
            break
        unreconciled = expanded
    states = tuple((key, 'WAITING_OWNERSHIP' if status == 'READY'
                    and (key in occupied or key in unreconciled)
                    else status) for key, status in step.states)
    next_id = next((key for key, status in states if status == 'READY'), None)
    reason = ('READY' if next_id else 'OWNERSHIP_BLOCKED'
              if any(status == 'WAITING_OWNERSHIP' for _, status in states) else step.reason)
    if reason == 'ALL_VERIFIED' and occupied:
        reason = 'OWNERSHIP_RECONCILIATION_REQUIRED'
    return Continuation(next_id, reason, step.waiting, states)


def propose_claim(work, outcomes, ledger, expected, claim, *, capabilities=(), untouched=None, stop=False):
    """Return a proposed next ledger; caller must atomically publish against expected."""
    _expected(ledger, expected)
    if (not _claim_ok(claim) or len(ledger.claims) >= _MAX_CLAIMS
            or claim.generation != ledger.generation + 1):
        raise ValueError('invalid ownership claim')
    step = plan(work, outcomes, ledger, capabilities=capabilities, untouched=untouched, stop=stop)
    if not any(item.scope == claim.scope for item in work) or dict(step.states).get(claim.scope.task_id) != 'READY':
        raise ValueError('ownership claim not ready')
    updated = Ledger(ledger.generation + 1, ledger.claims + (claim,))
    _validate(updated)
    return updated


def check_scope(ledger, expected, claim, requested):
    """Check declared scope only, never grant mutation authority or open a path."""
    _expected(ledger, expected)
    return (_claim_ok(claim) and claim in ledger.claims and _scope_ok(requested)
            and (requested.task_id, requested.target, requested.source_sha)
            == (claim.scope.task_id, claim.scope.target, claim.scope.source_sha)
            and set(requested.paths) <= set(claim.scope.paths))


def propose_release(ledger, expected, claim, outcome):
    """Only exact supplied verified disposition; uncertainty retains the claim."""
    _expected(ledger, expected)
    if (not _claim_ok(claim) or claim not in ledger.claims
            or not isinstance(outcome, Disposition) or outcome.scope != claim.scope
            or outcome.status != 'VERIFIED' or not isinstance(outcome.evidence_ref, str)
            or not outcome.evidence_ref.strip() or len(outcome.evidence_ref) > 256):
        raise ValueError('ownership reconciliation required')
    updated = Ledger(ledger.generation + 1, tuple(c for c in ledger.claims if c != claim))
    _validate(updated)
    return updated
