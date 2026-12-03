"""Bounded private regression pilot for explicitly trusted committed Python code."""
from dataclasses import asdict, dataclass
import hashlib
import json
from pathlib import Path
import re
import sys
from uuid import uuid4

from context_plan import Source
from git_context import Binding, ReadBlocked, _Git, _binding
from harness.policy import safe_path, valid_id, valid_sha
from runtime_evidence import check_command_length, check_files, expected_tests, run_suite, suite_args


@dataclass(frozen=True)
class File:
    path: str
    blob: str
    size: int


@dataclass(frozen=True)
class Plan:
    task_id: str
    attempt_id: str
    host_id: str
    source: Binding
    files: tuple[File, ...]
    tests: tuple[str, ...]
    python: str
    policy_sha256: str | None = None


@dataclass(frozen=True)
class Permit:
    plan: Plan
    grant_id: str
    active: bool


def _valid(plan):
    return (isinstance(plan, Plan) and all(map(valid_id, (plan.task_id, plan.attempt_id, plan.host_id)))
            and _binding(plan.source) and plan.python == sys.executable
            and (plan.policy_sha256 is None or isinstance(plan.policy_sha256, str)
                 and re.fullmatch(r"[a-f0-9]{64}", plan.policy_sha256) is not None)
            and isinstance(plan.files, tuple) and 0 < len(plan.files) <= 256
            and all(isinstance(f, File) and safe_path(f.path) and valid_sha(f.blob)
                    and type(f.size) is int and 0 <= f.size <= 200_000 for f in plan.files)
            and sum(f.size for f in plan.files) <= 8_000_000
            and len({f.path.casefold() for f in plan.files}) == len(plan.files)
            and isinstance(plan.tests, tuple) and 0 < len(plan.tests) <= 512
            and all(isinstance(t, str) and len(t) <= 200 and re.fullmatch(
                r'test_[A-Za-z0-9_]+\.[A-Za-z_][A-Za-z0-9_]*\.test_[A-Za-z0-9_]+', t) for t in plan.tests)
            and tuple(sorted(set(plan.tests))) == plan.tests)


def plan_digest(plan):
    data = asdict(plan)
    # Preserve identity for earlier unbound low-level fixture/primitive plans.
    if data['policy_sha256'] is None:
        del data['policy_sha256']
    return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def _permit(authorize, plan, previous=None):
    try:
        grant = authorize(plan)
    except Exception:
        raise ReadBlocked('AUTHORITY_UNAVAILABLE') from None
    if (not isinstance(grant, Permit) or grant.plan != plan or grant.active is not True
            or not valid_id(grant.grant_id) or previous is not None and grant != previous):
        raise ReadBlocked('AUTHORITY_CHANGED_OR_DENIED')
    return grant


def _write_once(path, record):
    with path.open('x', encoding='utf-8', newline='\n') as handle:
        json.dump(record, handle, sort_keys=True, separators=(',', ':'))
        handle.write('\n')
        handle.flush()
        import os
        os.fsync(handle.fileno())


def run(plan, *, authorize, git, journal, before_dispatch=None):
    """Run a fixed unittest entry point from an exact, approved text snapshot.

    Trusted host owns the plan, executable, authority callback and journal root.
    No automatic retry, arbitrary command, install, remote mutation or fetch.
    Code is explicitly trusted for execution: environment isolation is not an
    OS sandbox; filesystem/network access and child processes need host controls.
    The exclusive attempt directory prevents reuse of the SAME attempt ID only.
    Host must coordinate distinct attempts and reconcile unfinished receipts.
    """
    if not _valid(plan) or not callable(authorize) or (before_dispatch is not None and not callable(before_dispatch)):
        raise ReadBlocked('INVALID_REGRESSION_PLAN')
    grant = _permit(authorize, plan)
    reader = _Git(git)
    root, common = reader.identity(plan.source)
    journal = Path(journal).resolve(strict=True)
    if not journal.is_dir() or journal.is_relative_to(root) or root.is_relative_to(journal) or journal.is_relative_to(common):
        raise ReadBlocked('UNSAFE_JOURNAL_ROOT')
    attempt = journal / plan.attempt_id
    try:
        attempt.mkdir()
    except FileExistsError:
        raise ReadBlocked('ATTEMPT_EXISTS_RECONCILE') from None
    identity = plan_digest(plan)
    start = dict(plan_sha256=identity, task_id=plan.task_id, attempt_id=plan.attempt_id,
                 host_id=plan.host_id, revision=plan.source.revision, grant_id=grant.grant_id)
    _write_once(attempt / 'begin.json', start)
    report = dict(start, status='BLOCKED', reason='PREPARATION_BLOCKED', execution='NOT_RUN')
    manifest = {'files': [asdict(f) for f in plan.files]}
    snapshot = attempt / 'snapshot'
    log = attempt / 'regression.log'
    try:
        snapshot.mkdir()
        for f in plan.files:
            _permit(authorize, plan, grant)
            doc = reader.blob(root, plan.source, Source(plan.source.alias, f.path, 'regression_input'))
            raw = doc.content.encode('utf-8')
            if doc.blob != f.blob or len(raw) != f.size:
                raise ReadBlocked('SOURCE_MANIFEST_MISMATCH')
            path = snapshot / f.path
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open('xb') as out:
                out.write(raw)
        check_files(snapshot, manifest)
        if expected_tests(snapshot, len(plan.tests)) != list(plan.tests):
            raise ReadBlocked('TEST_INVENTORY_MISMATCH')
        if reader.identity(plan.source) != (root, common):
            raise ReadBlocked('SOURCE_IDENTITY_CHANGED')
        _permit(authorize, plan, grant)
        if before_dispatch is not None:
            before_dispatch(plan)
            if reader.identity(plan.source) != (root, common):
                raise ReadBlocked('SOURCE_IDENTITY_CHANGED')
            _permit(authorize, plan, grant)
        nonce = uuid4().hex
        check_command_length(suite_args(nonce))
        _write_once(attempt / 'dispatch.json', dict(start, test_count=len(plan.tests), nonce=nonce))
        report.update(status='UNVERIFIED', execution='DISPATCHED', reason='EXECUTION_UNCERTAIN')
        stage = run_suite(snapshot, list(plan.tests), log, nonce=nonce)
        report['stage'] = stage
        check_files(snapshot, manifest)
        if reader.identity(plan.source) != (root, common):
            raise ReadBlocked('SOURCE_IDENTITY_CHANGED')
        _permit(authorize, plan, grant)
        if stage['status'] == 'PASS':
            report.update(status='PASS', execution='COMPLETED', reason='EXACT_TESTS_PASSED')
        elif stage['status'] == 'FAIL':
            report.update(status='FAIL', execution='COMPLETED', reason='TEST_FAILURE')
        else:
            report.update(reason='INCOMPLETE_TEST_EVIDENCE')
    except ReadBlocked as exc:
        report['reason'] = str(exc)
    except (OSError, ValueError, SyntaxError, TypeError, RuntimeError):
        report['reason'] = 'REGRESSION_EVIDENCE_BLOCKED'
    # If terminal recording fails, do not return success. An unfinished attempt
    # is retained and must be reconciled by the trusted host, never auto-replayed.
    _write_once(attempt / 'terminal.json', report)
    return report
