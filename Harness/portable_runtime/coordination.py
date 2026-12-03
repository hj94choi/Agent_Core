"""Single-host serialized regression pilot; uncertain claims remain occupied."""
from contextlib import contextmanager, nullcontext
from dataclasses import asdict, dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import stat
from uuid import uuid4

from git_context import ReadBlocked, _Git
from harness.policy import valid_id
from regression import _permit, _valid, _write_once, plan_digest, run
from runtime_evidence import check_files


_ACTIVE = '.active-regression'
_CONTROLLER = '.controller-lock'


def _plain(path, directory=False):
    info = path.lstat()
    if (getattr(info, 'st_file_attributes', 0) & getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0)
            or not (stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode))
            or not directory and info.st_nlink != 1):
        raise ValueError('nonregular receipt')


def _read(path):
    _plain(path)
    with path.open('rb') as handle:
        raw = handle.read(32769)
    if len(raw) > 32768:
        raise ValueError('receipt limit')
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError('invalid receipt')
    return value


def _present(path):
    return os.path.lexists(path)


@contextmanager
def _controller(journal):
    """Stable OS lock; never unlink the lock file, even after release."""
    path = journal / _CONTROLLER
    flags = os.O_RDWR | os.O_CREAT | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_BINARY', 0)
    try:
        if _present(path):
            _plain(path)
        fd = os.open(path, flags, 0o600)
    except (OSError, ValueError):
        raise ReadBlocked('CONTROLLER_LOCK_UNAVAILABLE') from None
    locked = False
    try:
        info = os.fstat(fd)
        _plain(path)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or not os.path.samestat(info, path.lstat()):
            raise ReadBlocked('CONTROLLER_LOCK_UNAVAILABLE')
        try:
            if os.name == 'nt':
                import msvcrt
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            elif os.name == 'posix':
                import fcntl
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            else:
                raise ReadBlocked('CONTROLLER_LOCK_UNSUPPORTED')
            locked = True
        except OSError:
            raise ReadBlocked('ACTIVE_CLAIM_RECONCILE') from None
        yield
    finally:
        try:
            if locked:
                if os.name == 'nt':
                    os.lseek(fd, 0, os.SEEK_SET)
                    msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
                else:
                    fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)


def _identity(plan):
    return plan_digest(plan)


def _start(plan, grant_id):
    return dict(plan_sha256=_identity(plan), task_id=plan.task_id, attempt_id=plan.attempt_id,
                host_id=plan.host_id, revision=plan.source.revision, grant_id=grant_id)


def _claim(plan, grant_id):
    return dict(_start(plan, grant_id), claim_id=uuid4().hex)


def _valid_claim(claim, plan):
    claim_id = claim.get('claim_id')
    grant_id = claim.get('grant_id')
    return (isinstance(claim_id, str) and re.fullmatch('[a-f0-9]{32}', claim_id) is not None
            and valid_id(grant_id) and claim == dict(_start(plan, grant_id), claim_id=claim_id))


def _log_matches(log, stage, nonce):
    _plain(log)
    if (not isinstance(stage, dict) or stage.get('completion_receipt') is not True
            or type(stage.get('exit_code')) is not int
            or not isinstance(stage.get('log_sha256'), str)):
        return False
    expected = {'PASS': (0, 'CORE_TEST_COMPLETE '), 'FAIL': (1, 'CORE_TEST_FAILED ')}.get(stage.get('status'))
    if expected is None or stage['exit_code'] != expected[0]:
        return False
    digest = hashlib.sha256()
    tail = b''
    with log.open('rb') as handle:
        for chunk in iter(lambda: handle.read(65536), b''):
            digest.update(chunk)
            tail = (tail + chunk)[-256:]
    lines = tail.splitlines()
    return (digest.hexdigest() == stage['log_sha256'] and bool(lines)
            and lines[-1] == (expected[1] + nonce).encode('ascii'))


def inspect(plan, *, journal):
    """Read-only evidence reconciliation; never releases or replays an attempt."""
    if not _valid(plan):
        return 'INVALID_PLAN'
    active = Path(journal) / _ACTIVE
    try:
        if not _present(active):
            return 'NO_ACTIVE_CLAIM'
        _plain(active, True)
        claim = _read(active / 'claim.json')
        if not _valid_claim(claim, plan):
            return 'CLAIM_MISMATCH'
        attempt = Path(journal) / plan.attempt_id
        if not _present(attempt):
            return 'CLAIM_ONLY'
        _plain(attempt, True)
        start = _start(plan, claim['grant_id'])
        if _read(attempt / 'begin.json') != start:
            return 'EVIDENCE_MISMATCH'
        dispatched = _present(attempt / 'dispatch.json')
        if not _present(attempt / 'terminal.json'):
            return 'DISPATCH_UNCERTAIN' if dispatched else 'PREPARATION_UNFINISHED'
        report = _read(attempt / 'terminal.json')
        if any(report.get(k) != v for k, v in start.items()):
            return 'EVIDENCE_MISMATCH'
        if (not dispatched and report.get('status') == 'BLOCKED' and report.get('execution') == 'NOT_RUN'
                and not _present(attempt / 'regression.log') and 'stage' not in report):
            return 'NOT_RUN_RECORDED'
        if report.get('status') not in ('PASS', 'FAIL') or report.get('execution') != 'COMPLETED':
            return 'DISPATCH_UNCERTAIN' if dispatched else 'EVIDENCE_MISMATCH'
        dispatch = _read(attempt / 'dispatch.json')
        nonce = dispatch.get('nonce')
        if (not isinstance(nonce, str) or not re.fullmatch('[a-f0-9]{32}', nonce)
                or dispatch != dict(start, test_count=len(plan.tests), nonce=nonce)):
            return 'EVIDENCE_MISMATCH'
        stage = report.get('stage')
        if (not isinstance(stage, dict) or stage.get('status') != report['status']
                or stage.get('expected_tests') != len(plan.tests)
                or not _log_matches(attempt / 'regression.log', stage, nonce)):
            return 'EVIDENCE_MISMATCH'
        check_files(attempt / 'snapshot', {'files': [asdict(f) for f in plan.files]})
        return 'COMPLETED_EVIDENCE_MATCHES'
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        return 'EVIDENCE_UNAVAILABLE'


def run_coordinated(plan, *, authorize, git, journal, settled, before_dispatch=None):
    """Serialize all attempts sharing one trusted journal root, even different repos.

    The host must use this entry point exclusively and protect/retain the journal.
    settled(plan, report) must independently establish process/side-effect quiescence.
    No automatic recovery or unlock after crash, uncertain result or revoked grant.
    Completed claims are archived by atomic same-filesystem rename, not deleted.
    Not a distributed lock, malicious-code boundary or power-loss durability claim.
    """
    if not _valid(plan) or not callable(authorize) or not callable(settled):
        raise ReadBlocked('INVALID_COORDINATION_PLAN')
    grant = _permit(authorize, plan)
    root, common = _Git(git).identity(plan.source)
    journal = Path(journal).resolve(strict=True)
    if not journal.is_dir() or journal.is_relative_to(root) or root.is_relative_to(journal) or journal.is_relative_to(common):
        raise ReadBlocked('UNSAFE_JOURNAL_ROOT')
    with _controller(journal):
        return _run_locked(plan, authorize, git, journal, settled, grant, before_dispatch)


def _run_locked(plan, authorize, git, journal, settled, grant, before_dispatch):
    active = journal / _ACTIVE
    if _present(active):
        raise ReadBlocked('ACTIVE_CLAIM_RECONCILE')
    if _present(journal / plan.attempt_id):
        raise ReadBlocked('ATTEMPT_EXISTS_RECONCILE')
    try:
        active.mkdir()
    except FileExistsError:
        raise ReadBlocked('ACTIVE_CLAIM_RECONCILE') from None
    claim = _claim(plan, grant.grant_id)
    _write_once(active / 'claim.json', claim)
    if _present(journal / plan.attempt_id):
        _write_once(active / 'release.json', dict(claim, reconciliation='DUPLICATE_NOT_DISPATCHED'))
        active.rename(journal / ('.released-' + claim['claim_id']))
        raise ReadBlocked('ATTEMPT_EXISTS_RECONCILE')
    # Reuse the original grant identity throughout the primitive's own checks.
    report = run(plan, authorize=lambda p: _permit(authorize, p, grant), git=git, journal=journal, before_dispatch=before_dispatch)
    state = inspect(plan, journal=journal)
    if state not in ('COMPLETED_EVIDENCE_MATCHES', 'NOT_RUN_RECORDED'):
        return dict(report, status='UNVERIFIED', coordination='RETAINED', reconciliation=state)
    try:
        _permit(authorize, plan, grant)
        confirmed = settled(plan, report) is True
        _permit(authorize, plan, grant)
    except Exception:
        confirmed = False
    if (not confirmed or _read(active / 'claim.json') != claim
            or _read(journal / plan.attempt_id / 'terminal.json') != report
            or inspect(plan, journal=journal) != state):
        return dict(report, status='UNVERIFIED', coordination='RETAINED', reconciliation='SETTLEMENT_UNVERIFIED')
    _write_once(active / 'release.json', dict(claim, reconciliation=state,
                terminal_sha256=hashlib.sha256((journal / plan.attempt_id / 'terminal.json').read_bytes()).hexdigest()))
    archive = journal / ('.released-' + claim['claim_id'])
    if _present(archive):
        raise ReadBlocked('CLAIM_ARCHIVE_EXISTS')
    active.rename(archive)
    return dict(report, coordination='RELEASED', reconciliation=state)


@dataclass(frozen=True)
class RecoveryRequest:
    claim_id: str
    plan_sha256: str
    terminal_sha256: str
    state: str
    host_id: str


@dataclass(frozen=True)
class RecoveryObservation:
    """Independent host observation, not self-issued authority or process proof."""
    request: RecoveryRequest
    grant_id: str
    active: bool
    settled: bool


def recover_recorded(plan, *, journal, observe, finalize=None):
    """Archive an abandoned controller's exact terminal claim; never replay it.

    Only complete terminal evidence or recorded NOT_RUN is recoverable here.
    The OS lock excludes cooperating controllers, but does not prove that their
    descendants have stopped. A trusted host must independently establish
    recovery authority and quiescence, and protect the journal from other writers.
    """
    if not _valid(plan) or not callable(observe) or (finalize is not None and not callable(finalize)):
        raise ReadBlocked('INVALID_RECOVERY_PLAN')
    journal = Path(journal).resolve(strict=True)
    source_root = Path(plan.source.root).resolve()
    if not journal.is_dir() or journal.is_relative_to(source_root) or source_root.is_relative_to(journal):
        raise ReadBlocked('UNSAFE_JOURNAL_ROOT')
    active = journal / _ACTIVE
    with _controller(journal):
        state = inspect(plan, journal=journal)
        if state not in ('COMPLETED_EVIDENCE_MATCHES', 'NOT_RUN_RECORDED'):
            raise ReadBlocked('RECOVERY_EVIDENCE_NOT_COMPLETE')
        claim = _read(active / 'claim.json')
        terminal = journal / plan.attempt_id / 'terminal.json'
        _plain(terminal)
        original_status = _read(terminal)['status']
        digest = hashlib.sha256(terminal.read_bytes()).hexdigest()
        request = RecoveryRequest(claim['claim_id'], _identity(plan), digest, state, plan.host_id)

        def observation(previous=None):
            try:
                value = observe(request)
            except Exception:
                raise ReadBlocked('RECOVERY_OBSERVATION_UNAVAILABLE') from None
            if (not isinstance(value, RecoveryObservation) or value.request != request
                    or not valid_id(value.grant_id) or value.active is not True or value.settled is not True
                    or previous is not None and value != previous):
                raise ReadBlocked('RECOVERY_AUTHORITY_OR_SETTLEMENT_UNVERIFIED')
            return value

        observed = observation()
        release = dict(claim, reconciliation=state, terminal_sha256=digest)
        release_path = active / 'release.json'
        if _present(release_path) and _read(release_path) != release:
            raise ReadBlocked('RECOVERY_RELEASE_MISMATCH')
        archive = journal / ('.released-' + claim['claim_id'])
        if _present(archive):
            raise ReadBlocked('RECOVERY_ALREADY_RECORDED_RECONCILE')
        recovery_path = active / 'recovery.json'
        receipt = dict(asdict(request), recovery_grant_id=observed.grant_id)

        def check_recovery_receipt():
            try:
                if _present(recovery_path) and _read(recovery_path) != receipt:
                    raise ReadBlocked('RECOVERY_RECEIPT_MISMATCH')
            except (OSError, ValueError, TypeError, RecursionError):
                raise ReadBlocked('RECOVERY_RECEIPT_MISMATCH') from None

        check_recovery_receipt()
        observation(observed)
        if (_read(active / 'claim.json') != claim or inspect(plan, journal=journal) != state
                or hashlib.sha256(terminal.read_bytes()).hexdigest() != digest):
            raise ReadBlocked('RECOVERY_EVIDENCE_CHANGED')
        # Resume only an exact prior receipt under the same currently valid grant.
        # A partial or conflicting record stays untouched for reconciliation.
        check_recovery_receipt()
        if not _present(recovery_path):
            _write_once(recovery_path, receipt)
        if not _present(release_path):
            _write_once(release_path, release)
        elif _read(release_path) != release:
            raise ReadBlocked('RECOVERY_RELEASE_MISMATCH')
        # Retain exact receipts if final authorization is withdrawn.
        with (finalize() if finalize is not None else nullcontext()):
            if (_read(active / 'claim.json') != claim or inspect(plan, journal=journal) != state
                    or hashlib.sha256(terminal.read_bytes()).hexdigest() != digest
                    or _read(recovery_path) != receipt or _read(release_path) != release):
                raise ReadBlocked('RECOVERY_EVIDENCE_CHANGED')
            observation(observed)
            active.rename(archive)
        return dict(coordination='RELEASED', reconciliation=state, original_status=original_status,
                    claim_id=claim['claim_id'], replay='NOT_RUN')
