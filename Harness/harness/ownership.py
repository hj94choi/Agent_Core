"""Ownership proposals for cooperating planners; no storage, authority or dispatch."""
from dataclasses import asdict, dataclass
import hashlib
import json

from .orchestration import (Continuation, Disposition, HostCheck, HostContext, Work,
                            _host_eligible, _ids, continue_work)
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


def plan(work, outcomes, ledger, *, stop=False, capabilities=(), untouched=None, host_context=None):
    """Skip occupied scopes while preserving dependency and global-stop rules."""
    _validate(ledger)
    if not isinstance(work, tuple) or not 0 < len(work) <= _MAX_CLAIMS:
        raise ValueError('invalid ownership work list')
    step = continue_work(work, outcomes, stop=stop, capabilities=capabilities, untouched=untouched,
                         host_context=host_context)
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
    states = tuple((key, 'WAITING_OWNERSHIP' if not stop and status in ('READY', 'WAITING_CAPABILITY')
                    and (key in occupied or key in unreconciled)
                    else status) for key, status in step.states)
    next_id = next((key for key, status in states if status == 'READY'), None)
    reason = ('READY' if next_id else 'OWNERSHIP_BLOCKED'
              if any(status == 'WAITING_OWNERSHIP' for _, status in states) else step.reason)
    if reason == 'ALL_VERIFIED' and occupied:
        reason = 'OWNERSHIP_RECONCILIATION_REQUIRED'
    return Continuation(next_id, reason, step.waiting, states)


def propose_claim(work, outcomes, ledger, expected, claim, *, capabilities=(), untouched=None, host_context=None, stop=False):
    """Return a proposed next ledger; caller must atomically publish against expected."""
    _expected(ledger, expected)
    if (not _claim_ok(claim) or len(ledger.claims) >= _MAX_CLAIMS
            or claim.generation != ledger.generation + 1):
        raise ValueError('invalid ownership claim')
    step = plan(work, outcomes, ledger, stop=stop, capabilities=capabilities, untouched=untouched,
                host_context=host_context)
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


_RESUME_LIMIT = 262144


def _exact(value, fields):
    if type(value) is not dict or set(value) != set(fields.split()):
        raise ValueError('INVALID_PORTABLE_PLAN')
    return value


def _rows(value):
    if type(value) is not list or len(value) > _MAX_CLAIMS:
        raise ValueError('INVALID_PORTABLE_PLAN')
    return tuple(value)


def _scope(raw):
    raw = _exact(raw, 'task_id target source_sha paths')
    if type(raw['paths']) is not list or len(raw['paths']) > _MAX_PATHS:
        raise ValueError('INVALID_PORTABLE_PLAN')
    scope = Scope(**dict(raw, paths=tuple(raw['paths'])))
    if not _scope_ok(scope):
        raise ValueError('INVALID_PORTABLE_PLAN')
    return scope


def _unique_fields(pairs):
    value = dict(pairs)
    if len(value) != len(pairs):
        raise ValueError('DUPLICATE_PORTABLE_FIELD')
    return value


def _decode_plan(raw, expected_sha256):
    """Plan from an independently pinned portable snapshot, never execute it.

    The trusted caller must obtain the latest snapshot, verify evidence and
    outstanding claims, and observe currently eligible capabilities. A digest
    does not authenticate a writer. No host credentials, paths, grants or
    environment are restored; missing task records cannot authorize a retry.
    """
    if (type(raw) is not bytes or not 0 < len(raw) <= _RESUME_LIMIT
            or hashlib.sha256(raw).hexdigest() != expected_sha256):
        raise ValueError('PORTABLE_PLAN_IDENTITY_MISMATCH')
    try:
        record = _exact(json.loads(raw.decode('utf-8'), object_pairs_hook=_unique_fields),
                        'schema work outcomes untouched ownership')
        if type(record['schema']) is not int or record['schema'] != 1:
            raise ValueError('INVALID_PORTABLE_PLAN')
        work = tuple(Work(_scope(row['scope']), _rows(row['depends_on']), _rows(row['requires']))
                     for row in (_exact(r, 'scope depends_on requires') for r in _rows(record['work'])))
        outcomes = tuple(Disposition(_scope(row['scope']), row['status'], row['evidence_ref'])
                         for row in (_exact(r, 'scope status evidence_ref') for r in _rows(record['outcomes'])))
        owner = _exact(record['ownership'], 'generation claims')
        ledger = Ledger(owner['generation'], tuple(Claim(_scope(row['scope']), row['executor'], row['token'], row['generation'])
                        for row in (_exact(r, 'scope executor token generation') for r in _rows(owner['claims']))))
        return work, outcomes, ledger, _rows(record['untouched'])
    except (TypeError, KeyError, UnicodeError, RecursionError) as exc:
        raise ValueError('INVALID_PORTABLE_PLAN') from exc


def resume_plan(raw, expected_sha256, *, capabilities=(), stop=False, host_context=None):
    """Read-only portable selection; caller must independently verify current observations."""
    work, outcomes, ledger, untouched = _decode_plan(raw, expected_sha256)
    return plan(work, outcomes, ledger, stop=stop, capabilities=capabilities, untouched=untouched,
                host_context=host_context)


def require_selected_scope(raw, expected_sha256, *, requested, host_id, host_context,
                           capabilities, stop):
    """Check the exact selected scope before a trusted controller dispatches.

    The caller must freshly observe the authoritative snapshot, untouched tasks,
    ownership, stop condition and task eligibility on each invocation. This is
    a planning guard, not a grant, a reservation, or a distributed lock. The
    existing controller must independently verify execution authority, exact
    inputs and local receipts; concurrent hosts need a shared reservation.
    """
    if (not _scope_ok(requested) or not valid_id(host_id)
            or not isinstance(host_context, HostContext)
            or host_context.host_id != host_id or type(stop) is not bool):
        raise ValueError('INVALID_DISPATCH_SELECTION')
    token_block = _local_token_gate(host_context)
    if token_block:
        raise ValueError(token_block)
    work, outcomes, ledger, untouched = _decode_plan(raw, expected_sha256)
    if not any(item.scope == requested for item in work):
        raise ValueError('DISPATCH_SCOPE_MISMATCH')
    selected = plan(work, outcomes, ledger, stop=stop, capabilities=capabilities,
                    untouched=untouched, host_context=host_context)
    if selected.task_id != requested.task_id or dict(selected.states).get(requested.task_id) != 'READY':
        raise ValueError('DISPATCH_NOT_SELECTED')
    token_block = _local_token_gate(host_context)
    if token_block:
        raise ValueError(token_block)


# Feedback intake extends the portable planner; comment text is never a grant.
_FEEDBACK_LIMIT = 4096
_FEEDBACK_PREFIX = 'feedback-review-'
_FEEDBACK_DECISIONS = frozenset(('PROJECT_ONLY', 'ACCEPT_READY', 'CONSOLIDATE',
                                 'REWORK', 'DEFER', 'DECLINE', 'BLOCKED'))
_FEEDBACK_WORK = frozenset(('ACCEPT_READY', 'CONSOLIDATE', 'REWORK'))


def _feedback_id(value):
    return type(value) is int and 0 < value < 2**63


def _feedback_digest(value):
    return isinstance(value, str) and len(value) == 64 and all(c in '0123456789abcdef' for c in value)


def _feedback_source(source):
    if type(source) is not tuple or len(source) != 2 or not all(map(_feedback_id, source)):
        raise ValueError('invalid feedback source identity')
    return source


def collect_feedback(read_page, *, page_size=10, max_pages=512):
    """Read complete, stable comment identities; caller verifies source/transport.

    Compare bodies rather than a timestamp watermark. A duplicate page, failed
    read, changed scan or exhausted bound is not an empty queue. No body persists.
    Two matching scans detect common pagination drift, not an atomic GitHub read.
    """
    if (not callable(read_page) or type(page_size) is not int or not 1 <= page_size <= 100
            or type(max_pages) is not int or not 1 <= max_pages <= 512):
        raise ValueError('invalid feedback pagination')

    def scan():
        seen = {}
        for number in range(1, max_pages + 1):
            page = read_page(number, page_size)
            if type(page) is not list or len(page) > page_size:
                raise ValueError('feedback page unavailable')
            for row in page:
                if (not isinstance(row, dict) or not _feedback_id(row.get('id'))
                        or not isinstance(row.get('body'), str) or row['id'] in seen):
                    raise ValueError('invalid or duplicate feedback comment')
                raw = row['body'].encode('utf-8')
                if len(raw) > 256 * 1024 or len(seen) >= _FEEDBACK_LIMIT:
                    raise ValueError('feedback intake limit exceeded')
                seen[row['id']] = hashlib.sha256(raw).hexdigest()
            if len(page) < page_size:
                return tuple(sorted(seen.items()))
        raise ValueError('feedback pagination incomplete')

    first = scan()
    if scan() != first:
        raise ValueError('feedback changed during collection')
    return first


@dataclass(frozen=True)
class FeedbackReview:
    comment_id: int
    revision: str
    decision: str
    candidate: str
    task_id: str | None
    evidence_ref: str


def _feedback_reviews(reviews):
    if type(reviews) is not tuple or len(reviews) > _FEEDBACK_LIMIT:
        raise ValueError('invalid feedback review inventory')
    result = {}
    for row in reviews:
        if (not isinstance(row, FeedbackReview) or not _feedback_id(row.comment_id)
                or not _feedback_digest(row.revision) or not isinstance(row.decision, str)
                or row.decision not in _FEEDBACK_DECISIONS or not valid_sha(row.candidate)
                or (row.task_id is not None and (not valid_id(row.task_id)
                    or row.task_id.lower().startswith(_FEEDBACK_PREFIX)))
                or (row.decision in _FEEDBACK_WORK and row.task_id is None)
                or not isinstance(row.evidence_ref, str) or not row.evidence_ref.strip()
                or len(row.evidence_ref) > 256 or row.comment_id in result):
            raise ValueError('invalid feedback review')
        result[row.comment_id] = row
    return result


def feedback_state_bytes(source, reviews):
    """Portable review metadata for the existing private Git evidence ledger."""
    _feedback_source(source)
    rows = _feedback_reviews(reviews)
    raw = json.dumps(dict(schema=1, source=source, reviews=[asdict(rows[k]) for k in sorted(rows)]),
                     sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode('ascii')
    if len(raw) > _RESUME_LIMIT:
        raise ValueError('feedback state too large')
    return raw


def restore_feedback_state(raw, expected_sha256, source):
    _feedback_source(source)
    if (type(raw) is not bytes or not 0 < len(raw) <= _RESUME_LIMIT
            or hashlib.sha256(raw).hexdigest() != expected_sha256):
        raise ValueError('feedback state identity mismatch')
    try:
        value = _exact(json.loads(raw, object_pairs_hook=_unique_fields), 'schema source reviews')
        if (type(value['schema']) is not int or value['schema'] != 1 or value['source'] != list(source)
                or type(value['reviews']) is not list or len(value['reviews']) > _FEEDBACK_LIMIT):
            raise ValueError('invalid feedback state')
        reviews = tuple(FeedbackReview(**_exact(row, 'comment_id revision decision candidate task_id evidence_ref'))
                        for row in value['reviews'])
        if feedback_state_bytes(source, reviews) != raw:
            raise ValueError('noncanonical feedback state')
        return reviews
    except (TypeError, KeyError, UnicodeError, RecursionError) as exc:
        raise ValueError('invalid feedback state') from exc


@dataclass(frozen=True)
class FeedbackPlan:
    continuation: Continuation
    work: tuple[Work, ...]
    pending: tuple[int, ...]
    missing: tuple[int, ...]
    stale_tasks: tuple[str, ...]
    review_task: str | None
    intake_current: bool
    review_current: bool


def plan_feedback(work, outcomes, ledger, expected_ledger, *, source, current, reviews,
                  review_scope, proposals=(), capabilities=(), untouched=(), stop=False, host_context=None):
    """Reconcile a fresh intake at a safe planning boundary, never dispatch.

    Only caller-reviewed Work may be added as implementation. Pending text can
    propose one review task, never infer mutation scope or untouched execution.
    Persist reviews/work in the existing Git ledger under its compare-and-swap.
    On failed intake pass current=None; unrelated existing work may continue.
    """
    _expected(ledger, expected_ledger)
    _feedback_source(source)
    reviewed = _feedback_reviews(reviews)
    if (not _scope_ok(review_scope) or type(work) is not tuple or type(proposals) is not tuple
            or type(outcomes) is not tuple or not all(isinstance(row, Disposition) for row in outcomes)
            or not _ids(untouched) or not _ids(capabilities) or type(stop) is not bool):
        raise ValueError('invalid feedback plan')
    if work:
        plan(work, outcomes, ledger, capabilities=capabilities, stop=stop,
             untouched=tuple(k for k in untouched if k in {item.scope.task_id for item in work}),
             host_context=host_context)
    fresh = current is not None
    observed = {}
    if fresh:
        if type(current) is not tuple or len(current) > _FEEDBACK_LIMIT:
            raise ValueError('invalid feedback observation')
        for pair in current:
            if (type(pair) is not tuple or len(pair) != 2 or not _feedback_id(pair[0])
                    or not _feedback_digest(pair[1]) or pair[0] in observed):
                raise ValueError('invalid feedback observation')
            observed[pair[0]] = pair[1]
    pending = tuple(sorted(k for k, v in observed.items() if k not in reviewed or reviewed[k].revision != v))
    missing = tuple(sorted(set(reviewed) - set(observed))) if fresh else ()
    linked = {row.task_id for row in reviewed.values() if row.task_id is not None}
    # Ownership already treats case-only task aliases as conflicting. A review
    # link must use the same exact ID, otherwise stale feedback could be skipped.
    spelling = {key.lower(): key for key in linked}
    if len(spelling) != len(linked) or any(
            item.scope.task_id.lower() in spelling
            and spelling[item.scope.task_id.lower()] != item.scope.task_id for item in work):
        raise ValueError('ambiguous feedback task identity')
    valid = {row.task_id for row in reviewed.values() if fresh and observed.get(row.comment_id) == row.revision
             and row.decision in _FEEDBACK_WORK and row.candidate == review_scope.source_sha}
    stale = linked - valid
    # If one linked request changes, the combined task needs review even when
    # another request still matches. Candidate drift cannot reuse acceptance.
    stale.update(row.task_id for row in reviewed.values() if row.task_id is not None and
                 (not fresh or observed.get(row.comment_id) != row.revision or row.candidate != review_scope.source_sha))
    stale.update(item.scope.task_id for item in work if item.scope.task_id in linked
                 and (item.scope.source_sha != review_scope.source_sha or item.scope.target != review_scope.target))
    valid -= stale
    combined = list(work)
    for proposed in proposals:
        if (not isinstance(proposed, Work) or not _scope_ok(proposed.scope)
                or proposed.scope.task_id not in valid or proposed.scope.target != review_scope.target
                or proposed.scope.source_sha != review_scope.source_sha):
            raise ValueError('unreviewed feedback work')
        same = [item for item in combined if item.scope.task_id == proposed.scope.task_id]
        if same and same != [proposed]:
            raise ValueError('conflicting feedback work')
        if not same:
            combined.append(proposed)
    # A reviewed implementation link without its Work is an incomplete plan.
    # Propose read-only reconciliation, never reconstruct mutation scope from text.
    stale.update(valid - {item.scope.task_id for item in combined})
    review_id = None
    new_review = False
    if pending or missing or stale:
        if fresh:
            pin = json.dumps([source, asdict(review_scope), sorted(observed.items()), pending, missing, sorted(stale)],
                             sort_keys=True, separators=(',', ':')).encode('ascii')
            review_id = _FEEDBACK_PREFIX + hashlib.sha256(pin).hexdigest()[:48]
            review = Work(Scope(review_id, review_scope.target, review_scope.source_sha, review_scope.paths),
                          requires=('git_read',))
            same = [item for item in combined if item.scope.task_id == review_id]
            if same and same != [review]:
                raise ValueError('conflicting feedback review task')
    # Retire only independently verified, obsolete read-only review nodes.
    # Their durable Git history remains; never discard an unknown, claimed or
    # referenced task to make room for a new request.
    retired = set()
    if fresh:
        verified = {row.scope.task_id for row in outcomes if row.status == 'VERIFIED'}
        dependencies = {dep for item in combined for dep in item.depends_on}
        retired = {item.scope.task_id for item in combined
                   if item.scope.task_id.startswith(_FEEDBACK_PREFIX)
                   and item.scope.task_id != review_id and item.requires == ('git_read',)
                   and item.scope.target == review_scope.target
                   and item.scope.task_id in verified and item.scope.task_id not in dependencies
                   and not any(_overlap(item.scope, claim.scope) for claim in ledger.claims)}
        combined = [item for item in combined if item.scope.task_id not in retired]
        outcomes = tuple(row for row in outcomes if row.scope.task_id not in retired)
    if review_id is not None and not same and len(combined) < _MAX_CLAIMS:
        combined.append(review)
        new_review = True
    # Only newly proposed read-only review work is automatically eligible;
    # implementation still requires independent untouched observations.
    ids = {item.scope.task_id for item in combined}
    if not set(untouched) <= ids:
        raise ValueError('unknown feedback plan task')
    blocked = stale | {item.scope.task_id for item in combined
                       if item.scope.task_id.lower().startswith(_FEEDBACK_PREFIX) and item.scope.task_id != review_id}
    # Stale verified feedback cannot satisfy dependent integration work.
    while True:
        expanded = blocked | {item.scope.task_id for item in combined if blocked.intersection(item.depends_on)}
        if expanded == blocked:
            break
        blocked = expanded
    observed_outcomes = tuple(Disposition(row.scope, 'UNVERIFIED', row.evidence_ref)
                              if row.scope.task_id in blocked and row.status == 'VERIFIED' else row for row in outcomes)
    eligible = tuple(k for k in untouched if k not in blocked)
    if new_review and review_id not in eligible:
        eligible += (review_id,)
    if not combined and not eligible and not observed_outcomes:
        # An empty feedback plan can be idle, but never asserts execution
        # completion or treats unavailable intake as an empty queue.
        _host_eligible((), host_context)
        idle = fresh and not (pending or missing or stale or valid)
        next_step = Continuation(None, 'GLOBAL_STOP' if stop else 'REVIEW_IDLE' if idle else 'BLOCKED_REMAINDER')
    else:
        next_step = plan(tuple(combined), observed_outcomes, ledger, capabilities=capabilities, stop=stop,
                         untouched=eligible, host_context=host_context)
    # A plan can lose a node while its ownership claim survives. Do not report
    # idle or complete for this target until the claim is reconciled; unrelated
    # targets and eligible independent work remain unaffected.
    if next_step.reason in ('ALL_VERIFIED', 'REVIEW_IDLE') and any(
            claim.scope.target.lower() == review_scope.target.lower() for claim in ledger.claims):
        next_step = Continuation(None, 'OWNERSHIP_RECONCILIATION_REQUIRED', next_step.waiting, next_step.states)
    absent = valid - ids
    return FeedbackPlan(next_step, tuple(combined), pending, missing, tuple(sorted(stale)), review_id,
                        fresh, fresh and not (pending or missing or stale or absent))


@dataclass(frozen=True)
class FeedbackCheckpoint:
    source: tuple[int, int]
    review_scope: Scope
    canonical_base: str
    reviews: tuple[FeedbackReview, ...]
    work: tuple[Work, ...]
    outcomes: tuple[Disposition, ...]


def _canonical_bytes(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True,
                      allow_nan=False).encode('ascii')


def feedback_checkpoint_bytes(source, review_scope, canonical_base, reviews, work, outcomes):
    """Existing review and plan formats, with no persisted current lease or eligibility."""
    if not _scope_ok(review_scope) or not valid_sha(canonical_base):
        raise ValueError('invalid feedback checkpoint scope')
    if type(work) is not tuple or type(outcomes) is not tuple:
        raise ValueError('invalid feedback checkpoint work')
    if work:
        plan(work, outcomes, Ledger(0), untouched=())
    elif outcomes:
        raise ValueError('outcome without feedback checkpoint work')
    review = json.loads(feedback_state_bytes(source, reviews))
    portable = dict(schema=1, work=[asdict(item) for item in work], outcomes=[asdict(row) for row in outcomes],
                    untouched=[], ownership=asdict(Ledger(0)))
    raw = _canonical_bytes(dict(schema=1, review_scope=asdict(review_scope), canonical_base=canonical_base,
                                review=review, plan=portable))
    if len(raw) > _RESUME_LIMIT:
        raise ValueError('feedback checkpoint too large')
    return raw


def restore_feedback_checkpoint(raw, expected_sha256, source):
    _feedback_source(source)
    if (type(raw) is not bytes or not 0 < len(raw) <= _RESUME_LIMIT
            or hashlib.sha256(raw).hexdigest() != expected_sha256):
        raise ValueError('feedback checkpoint identity mismatch')
    try:
        data = _exact(json.loads(raw, object_pairs_hook=_unique_fields), 'schema review_scope canonical_base review plan')
        if type(data['schema']) is not int or data['schema'] != 1:
            raise ValueError('invalid feedback checkpoint schema')
        scope = _scope(data['review_scope'])
        base = data['canonical_base']
        review_raw = _canonical_bytes(data['review'])
        reviews = restore_feedback_state(review_raw, hashlib.sha256(review_raw).hexdigest(), source)
        plan_raw = _canonical_bytes(data['plan'])
        work, outcomes, ledger, untouched = _decode_plan(plan_raw, hashlib.sha256(plan_raw).hexdigest())
        if ledger != Ledger(0) or untouched:
            raise ValueError('current ownership or eligibility cannot be restored from feedback checkpoint')
        if feedback_checkpoint_bytes(source, scope, base, reviews, work, outcomes) != raw:
            raise ValueError('noncanonical feedback checkpoint')
        return FeedbackCheckpoint(source, scope, base, reviews, work, outcomes)
    except (TypeError, KeyError, UnicodeError, RecursionError) as exc:
        raise ValueError('invalid feedback checkpoint') from exc


# Remote observations use the existing host's explicitly authorized JSON GET
# transport. The library never discovers credentials, writes refs or dispatches.
def _feedback_repository(repository):
    import re
    if (not isinstance(repository, str) or len(repository) > 200
            or not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', repository)
            or any(part in ('.', '..') for part in repository.split('/'))):
        raise ValueError('invalid feedback repository')
    return repository


def _feedback_branch(branch):
    import re
    return (isinstance(branch, str) and 0 < len(branch) <= 200
            and re.fullmatch(r'[A-Za-z0-9_-]+(?:/[A-Za-z0-9_.-]+)*', branch) is not None
            and '..' not in branch
            and not any(part.startswith('.') or part.endswith(('.', '.lock')) for part in branch.split('/')))


def _feedback_repo_observation(get, repository, repository_id, *, private=False):
    _feedback_repository(repository)
    if not callable(get) or not _feedback_id(repository_id):
        raise ValueError('invalid feedback repository identity')
    meta = get('repos/' + repository)
    if (not isinstance(meta, dict) or type(meta.get('id')) is not int
            or meta['id'] != repository_id or meta.get('full_name') != repository
            or not _feedback_branch(meta.get('default_branch'))
            or not isinstance(meta.get('permissions'), dict) or meta['permissions'].get('pull') is not True
            or (private and (meta.get('private') is not True or meta['default_branch'] != 'main'))):
        raise ValueError('feedback repository or permission mismatch')
    return meta


def read_feedback_issue(get, repository, repository_id, issue_number, issue_id):
    """Read complete issue identities through an externally authorized GET callback."""
    _feedback_source((repository_id, issue_id))
    _feedback_repository(repository)
    if not _feedback_id(issue_number):
        raise ValueError('invalid feedback issue')
    endpoint = f'repos/{repository}/issues/{issue_number}'

    def verify():
        _feedback_repo_observation(get, repository, repository_id, private=True)
        info = get(endpoint)
        if (not isinstance(info, dict) or type(info.get('id')) is not int
                or info['id'] != issue_id or type(info.get('number')) is not int
                or info['number'] != issue_number or info.get('state') != 'open'
                or 'pull_request' in info or type(info.get('comments')) is not int
                or not 0 <= info['comments'] <= _FEEDBACK_LIMIT):
            raise ValueError('feedback issue identity unavailable')
        return info['comments']

    count = verify()
    current = collect_feedback(lambda page, size: get(endpoint + f'/comments?per_page={size}&page={page}'))
    if count != len(current) or verify() != count:
        raise ValueError('feedback issue changed during collection')
    return current


def read_feedback_checkpoint(get, repository, repository_id, issue_id, target_repository_id, commit, expected_sha256):
    """Compare exact pinned and current private checkpoint bytes; no raw GET adapter."""
    import base64
    import binascii
    source = _feedback_source((repository_id, issue_id))
    if (not _feedback_id(target_repository_id) or target_repository_id == repository_id
            or not valid_sha(commit) or not _feedback_digest(expected_sha256)):
        raise ValueError('invalid feedback checkpoint pin')
    _feedback_repo_observation(get, repository, repository_id, private=True)
    path = f'records/{target_repository_id}/feedback-checkpoint.json'
    endpoint = f'repos/{repository}/contents/{path}?ref='

    def read(ref):
        row = get(endpoint + ref)
        if (not isinstance(row, dict) or row.get('type') != 'file' or row.get('path') != path
                or row.get('encoding') != 'base64' or not isinstance(row.get('content'), str)
                or not valid_sha(row.get('sha')) or type(row.get('size')) is not int
                or not 0 < row['size'] <= _RESUME_LIMIT
                or len(row['content']) > 2 * _RESUME_LIMIT):
            raise ValueError('feedback checkpoint content unavailable')
        try:
            data = base64.b64decode(row['content'].replace('\n', '').replace('\r', ''), validate=True)
        except (ValueError, binascii.Error) as exc:
            raise ValueError('invalid feedback checkpoint encoding') from exc
        blob = hashlib.sha1(b'blob ' + str(len(data)).encode('ascii') + b'\0' + data).hexdigest()
        if len(data) != row['size'] or blob != row['sha']:
            raise ValueError('feedback checkpoint blob mismatch')
        return data

    pinned = read(commit)
    state = restore_feedback_checkpoint(pinned, expected_sha256, source)
    if read('main') != pinned:
        raise ValueError('feedback checkpoint changed')
    _feedback_repo_observation(get, repository, repository_id, private=True)
    return state


def _verify_feedback_target(get, repository, repository_id, branch, scope, canonical_base):
    _feedback_repository(repository)
    if (not _scope_ok(scope) or repository.split('/')[1] != scope.target
            or not _feedback_branch(branch) or not valid_sha(canonical_base)):
        raise ValueError('invalid feedback target pin')
    meta = _feedback_repo_observation(get, repository, repository_id)

    def matches(name, expected):
        ref = get('repos/' + repository + '/git/ref/heads/' + name)
        return (isinstance(ref, dict) and ref.get('ref') == 'refs/heads/' + name
                and isinstance(ref.get('object'), dict) and ref['object'].get('type') == 'commit'
                and ref['object'].get('sha') == expected)

    if not matches(branch, scope.source_sha) or not matches(meta['default_branch'], canonical_base):
        raise ValueError('feedback target or canonical base changed')


def resume_feedback_checkpoint(get, ledger, expected_ledger, *, repository, repository_id, issue_number, issue_id,
                               target_repository, target_repository_id, target_branch, state_commit,
                               state_sha256, capabilities=(), untouched=(), stop=False, host_context=None):
    """Fresh read-only intake into the existing planner, never execution authority.

    The caller must independently authorize every GET and reconcile current
    ownership, outcomes and eligibility. Pass the existing host transport only
    within that scope. Unavailable intake invalidates linked work, not unrelated
    work. Identity drift in the checkpoint or target blocks the entire selection.
    """
    _expected(ledger, expected_ledger)
    # Resolve target identity before selecting any target-keyed evidence path.
    _feedback_repo_observation(get, target_repository, target_repository_id)
    args = (get, repository, repository_id, issue_id, target_repository_id, state_commit, state_sha256)
    state = read_feedback_checkpoint(*args)
    _verify_feedback_target(get, target_repository, target_repository_id, target_branch,
                            state.review_scope, state.canonical_base)
    try:
        current = read_feedback_issue(get, repository, repository_id, issue_number, issue_id)
    except (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError, RuntimeError):
        current = None
    result = plan_feedback(state.work, state.outcomes, ledger, expected_ledger, source=state.source,
                           current=current, reviews=state.reviews, review_scope=state.review_scope,
                           capabilities=capabilities, untouched=untouched, stop=stop, host_context=host_context)
    if read_feedback_checkpoint(*args) != state:
        raise ValueError('feedback checkpoint changed during selection')
    _verify_feedback_target(get, target_repository, target_repository_id, target_branch,
                            state.review_scope, state.canonical_base)
    return result


def _host_cli(raw):
    """Parse explicit current metadata; no discovery, persisted grant or token change."""
    if raw is None:
        return None
    if len(raw.encode('utf-8')) > _RESUME_LIMIT:
        raise ValueError('host context too large')
    value = _exact(json.loads(raw, object_pairs_hook=_unique_fields), 'host_id token checks')
    checks = tuple(HostCheck(_scope(row['scope']), row['host_id'], row['token'], row['privilege'],
                             row['policy_allowed'], row['tools_available'])
                   for row in (_exact(r, 'scope host_id token privilege policy_allowed tools_available')
                               for r in _rows(value['checks'])))
    context = HostContext(value['host_id'], value['token'], checks)
    _host_eligible((), context)
    return context


def _observe_linux_token():
    """Classify current Linux credentials, not host authority or sudo access."""
    import os
    import re
    names = ('Uid', 'Gid', 'Groups', 'CapInh', 'CapPrm', 'CapEff', 'CapAmb')
    try:
        # Thread-specific credentials: do not infer privilege from host names,
        # environment variables, or the existence of an administrator account.
        before = (os.getresuid(), os.getresgid(), sorted(os.getgroups()))
        with open('/proc/thread-self/status', 'rb') as stream:
            raw = stream.read(65537)
        after = (os.getresuid(), os.getresgid(), sorted(os.getgroups()))
        if before != after or not 0 < len(raw) <= 65536 or not raw.endswith(b'\n'):
            return 'UNKNOWN'
        fields = {}
        for line in raw.splitlines():
            key, sep, value = line.partition(b':')
            if key in tuple(n.encode('ascii') for n in names):
                if not sep or key in fields:
                    return 'UNKNOWN'
                fields[key] = value.split()
        if set(fields) != {n.encode('ascii') for n in names}:
            return 'UNKNOWN'
        ids = []
        for name in (b'Uid', b'Gid', b'Groups'):
            values = fields[name]
            if any(not re.fullmatch(rb'[0-9]{1,10}', v) for v in values):
                return 'UNKNOWN'
            ids.append(tuple(map(int, values)))
        uid, gid, groups = ids
        if (len(uid) != 4 or len(gid) != 4 or len(set(uid)) != 1 or len(set(gid)) != 1
                or uid[:3] != after[0] or gid[:3] != after[1]
                or sorted(groups) != after[2]):
            return 'UNKNOWN'
        caps = []
        for name in (b'CapInh', b'CapPrm', b'CapEff', b'CapAmb'):
            values = fields[name]
            if len(values) != 1 or not re.fullmatch(rb'[0-9a-fA-F]{1,16}', values[0]):
                return 'UNKNOWN'
            caps.append(int(values[0], 16))
        if caps[2] & ~caps[1] or caps[3] & ~(caps[0] & caps[1]):
            return 'UNKNOWN'
        # Root is elevated only in the current Linux context. This does not
        # imply host-wide administration, containment, or operation permission.
        if uid[0] == 0:
            return 'ELEVATED'
        if gid[0] == 0 or 0 in groups or any(caps):
            return 'UNKNOWN'
        return 'STANDARD'
    except (OSError, AttributeError, ValueError, TypeError):
        return 'UNKNOWN'


def _observe_local_token():
    """Observe current supported-platform credentials; reject ambiguous state."""
    import sys
    if sys.platform == 'linux':
        return _observe_linux_token()
    if sys.platform != 'win32':
        return 'UNKNOWN'
    import ctypes
    from ctypes import wintypes
    handle = wintypes.HANDLE()
    try:
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        security = ctypes.WinDLL('advapi32', use_last_error=True)
        kernel.GetCurrentThread.argtypes = []
        kernel.GetCurrentThread.restype = wintypes.HANDLE
        kernel.GetCurrentProcess.argtypes = []
        kernel.GetCurrentProcess.restype = wintypes.HANDLE
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel.CloseHandle.restype = wintypes.BOOL
        security.OpenThreadToken.argtypes = [wintypes.HANDLE, wintypes.DWORD,
                                             wintypes.BOOL, ctypes.POINTER(wintypes.HANDLE)]
        security.OpenThreadToken.restype = wintypes.BOOL
        security.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD,
                                              ctypes.POINTER(wintypes.HANDLE)]
        security.OpenProcessToken.restype = wintypes.BOOL
        security.GetTokenInformation.argtypes = [wintypes.HANDLE, ctypes.c_int,
                                                  wintypes.LPVOID, wintypes.DWORD,
                                                  ctypes.POINTER(wintypes.DWORD)]
        security.GetTokenInformation.restype = wintypes.BOOL
        # TOKEN_QUERY only. A thread token can differ from a future child process.
        if security.OpenThreadToken(kernel.GetCurrentThread(), 0x0008, True, ctypes.byref(handle)):
            return 'UNKNOWN'
        if handle.value or ctypes.get_last_error() != 1008:  # ERROR_NO_TOKEN
            return 'UNKNOWN'
        if not security.OpenProcessToken(kernel.GetCurrentProcess(), 0x0008, ctypes.byref(handle)):
            return 'UNKNOWN'
        if not handle.value:
            return 'UNKNOWN'
        elevated, size = wintypes.DWORD(), wintypes.DWORD()
        if not security.GetTokenInformation(handle, 20, ctypes.byref(elevated),
                                            ctypes.sizeof(elevated), ctypes.byref(size)):
            return 'UNKNOWN'
        if size.value != ctypes.sizeof(elevated) or elevated.value not in (0, 1):
            return 'UNKNOWN'
        return 'ELEVATED' if elevated.value else 'STANDARD'
    except (OSError, AttributeError, ValueError, TypeError, ctypes.ArgumentError):
        return 'UNKNOWN'
    finally:
        if handle.value:
            kernel.CloseHandle(handle)


def _local_token_gate(context):
    """Bind local CLI metadata to the actual token; never authenticate a host or grant."""
    if context is None:
        return None
    observed = _observe_local_token()
    if observed not in ('STANDARD', 'ELEVATED'):
        return 'HOST_TOKEN_UNVERIFIED'
    if observed != context.token:
        return 'HOST_TOKEN_MISMATCH'
    return None


def main():
    import argparse
    import sys
    import subprocess
    parser = argparse.ArgumentParser(description='Read-only portable continuation planning; no dispatch or authority.')
    parser.add_argument('--snapshot-sha256', required=True)
    parser.add_argument('--capability', action='append', default=[])
    parser.add_argument('--stop', action='store_true')
    parser.add_argument('--host-context', help='Fresh exact task/host/token eligibility metadata (JSON)')
    args = parser.parse_args()
    try:
        host_context = _host_cli(args.host_context)
        token_block = _local_token_gate(host_context)
        if token_block:
            print(json.dumps(dict(status='BLOCKED', reason=token_block, authority='UNVERIFIED', dispatch='NOT_RUN')))
            return 2
        raw = sys.stdin.buffer.read(_RESUME_LIMIT + 1)
        result = resume_plan(raw, args.snapshot_sha256, capabilities=tuple(args.capability), stop=args.stop,
                             host_context=host_context)
        token_block = _local_token_gate(host_context)
        if token_block:
            print(json.dumps(dict(status='BLOCKED', reason=token_block, authority='UNVERIFIED', dispatch='NOT_RUN')))
            return 2
    except (ValueError, OSError, TypeError, KeyError, AttributeError, RecursionError, subprocess.SubprocessError):
        print(json.dumps(dict(status='BLOCKED', reason='PORTABLE_PLAN_INVALID', authority='UNVERIFIED')))
        return 2
    print(json.dumps(dict(asdict(result), scope='PORTABLE_PLANNING_ONLY', authority='UNVERIFIED', dispatch='NOT_RUN')))
    return 0 if result.task_id is not None or result.reason == 'ALL_VERIFIED' else 1


if __name__ == '__main__':
    raise SystemExit(main())
