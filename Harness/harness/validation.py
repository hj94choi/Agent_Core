"""Evaluate supplied inspection evidence; never collect or execute checks."""
from dataclasses import dataclass
import hashlib
from .policy import (Request, _valid_authority, evaluate, metadata_request,
                     safe_path, safe_target, valid_id, valid_sha)

CHECKS = frozenset(('ENTRY_POINT', 'VERSION_IDENTITY', 'DOC_LINK', 'RETIRED_REFERENCE', 'BRANCH_NAME', 'VERIFICATION_STATE', 'EVIDENCE_IDENTITY', 'PATH_EXCLUSION'))
STATES = frozenset(('PASS', 'FAIL', 'INFRA_ERROR', 'CONFIG_ERROR', 'NOT_RUN', 'UNVERIFIED', 'BLOCKED'))


@dataclass(frozen=True)
class Gate:
    status: str
    reason: str
    request: Request | None = None
    evidence: tuple = ()
    standards: tuple = ()


def _has_text(value):
    return isinstance(value, str) and bool(value.strip())


def verification_identity(standards, required):
    """Canonical identity of the caller's expected checks and standard revisions."""
    if (not isinstance(standards, dict) or not standards
            or not all(_has_text(k) and valid_sha(v) for k, v in standards.items())
            or not isinstance(required, dict) or not required):
        raise ValueError('invalid verification identity')
    for key, refs in required.items():
        if (not isinstance(key, tuple) or len(key) != 2 or not isinstance(key[0], str)
                or key[0] not in CHECKS or not _has_text(key[1])
                or not isinstance(refs, tuple) or not refs or not all(map(_has_text, refs))):
            raise ValueError('invalid verification requirement')
    evidence = tuple(sorted((key[0], key[1], tuple(sorted(set(refs)))) for key, refs in required.items()))
    return evidence, tuple(sorted(standards.items()))


def assess(report, *, repository, snapshot, standards, required, request=None):
    """Required is a trusted mapping of (check_id, subject) to evidence refs.

    Evidence refs are supplied by the caller, not authenticated by this function.
    A dirty snapshot is not reusable; this initial consumer accepts clean Git only.
    """
    blocked = lambda reason: Gate('BLOCKED', reason)
    if not isinstance(report, dict) or type(report.get('schema_version')) is not int or report['schema_version'] != 1:
        return blocked('INVALID_REPORT')
    if not _has_text(repository) or not valid_sha(snapshot) or not isinstance(standards, dict) or not standards:
        return blocked('MISSING_IDENTITY')
    if not all(_has_text(name) and valid_sha(revision) for name, revision in standards.items()):
        return blocked('MISSING_IDENTITY')
    if request is not None and (not metadata_request(request)
                                or (request.target, request.source_sha) != (repository, snapshot)):
        return blocked('REQUEST_MISMATCH')
    observed = report.get('snapshot')
    if (report.get('repository') != repository or observed != {'id': snapshot, 'dirty': False}
            or not isinstance(observed, dict) or observed.get('dirty') is not False or report.get('standards') != standards):
        return blocked('IDENTITY_MISMATCH')
    if not isinstance(required, dict) or not required or not isinstance(report.get('results'), list):
        return blocked('MISSING_REQUIREMENTS')
    seen = {}
    for row in report['results']:
        if not isinstance(row, dict):
            return blocked('INVALID_RESULT')
        check, subject = row.get('check_id'), row.get('subject')
        status, applies, requirement = row.get('status'), row.get('applicability'), row.get('requirement')
        if not all(isinstance(x, str) for x in (check, subject, status, applies, requirement)):
            return blocked('INVALID_RESULT')
        if check not in CHECKS or not subject.strip() or status not in STATES or status == 'BLOCKED' or applies not in ('APPLICABLE', 'EXCLUDED', 'UNKNOWN') or requirement not in ('REQUIRED', 'ADVISORY'):
            return blocked('INVALID_RESULT')
        if (applies == 'EXCLUDED' and status != 'NOT_RUN') or (applies == 'UNKNOWN' and status != 'UNVERIFIED'):
            return blocked('INVALID_RESULT')
        if (not _has_text(row.get('reason_code')) or not _has_text(row.get('message'))
                or 'exception_ref' not in row
                or (row['exception_ref'] is not None and not _has_text(row['exception_ref']))):
            return blocked('INVALID_RESULT')
        refs = row.get('evidence')
        if not isinstance(refs, list) or not all(map(_has_text, refs)) or (status == 'PASS' and not refs):
            return blocked('INVALID_EVIDENCE')
        key = (check, subject)
        if key in seen:
            return blocked('DUPLICATE_RESULT')
        seen[key] = row
    if any(row['requirement'] == 'REQUIRED' and key not in required for key, row in seen.items()):
        return blocked('UNDECLARED_REQUIREMENT')
    for key, refs in required.items():
        if not isinstance(refs, tuple) or not refs or not all(map(_has_text, refs)):
            return blocked('MISSING_EVIDENCE')
        row = seen.get(key)
        if not row or row['requirement'] != 'REQUIRED' or row['applicability'] != 'APPLICABLE' or row['status'] != 'PASS':
            return blocked('REQUIRED_CHECK_NOT_PASS')
        if not set(refs).issubset(row['evidence']) or row.get('exception_ref') is not None:
            return blocked('EVIDENCE_MISMATCH')
    evidence, revisions = verification_identity(standards, required)
    return Gate('PASS', 'SUPPLIED_REQUIRED_EVIDENCE_MATCHES', request, evidence, revisions)


_MERGE_STAGES = frozenset(('authority', 'remote-refs', 'scope', 'repository-controls', 'recovery'))


def merge_requirements(request, authority, attempt_id, planned_refs):
    """Bind predeclared evidence to an exact merge task; no authority is issued."""
    if (not isinstance(request, Request) or request.action != 'merge'
            or not valid_id(request.task_id) or not safe_target(request.target)
            or not valid_sha(request.source_sha) or not valid_sha(request.change_sha)
            or request.source_sha == request.change_sha or not valid_id(attempt_id)
            or not isinstance(request.paths, tuple) or not request.paths
            or not all(map(safe_path, request.paths)) or len(set(request.paths)) != len(request.paths)
            or not _valid_authority(authority)):
        raise ValueError('invalid merge identity')
    if (not isinstance(planned_refs, dict) or len(planned_refs) > 64
            or not all(isinstance(k, str) for k in planned_refs)
            or not _MERGE_STAGES.issubset(planned_refs)
            or not set(planned_refs) - _MERGE_STAGES
            or not all(k in _MERGE_STAGES or (k.startswith('mandatory-') and valid_id(k[10:]))
                       for k in planned_refs)
            or not all(_has_text(v) and len(v) <= 256 for v in planned_refs.values())
            or len(set(planned_refs.values())) != len(planned_refs)):
        raise ValueError('invalid merge evidence plan')
    paths_sha = hashlib.sha256('\n'.join(sorted(request.paths)).encode('ascii')).hexdigest()
    prefix = ':'.join(('merge', request.task_id, request.target, authority.host_id,
                       attempt_id, request.source_sha, request.change_sha, authority.grant_sha,
                       paths_sha))
    standards = {'AOS': authority.policy_sha, 'Engineering_Standards': authority.standards_sha,
                 'Owner_Grant': authority.grant_sha}
    required = {('VERIFICATION_STATE', prefix + ':' + stage): (ref,)
                for stage, ref in planned_refs.items()}
    return standards, required


def assess_merge_preflight(scope, request, *, standing, observed, attempt_id, planned_refs, report):
    """Assess supplied merge evidence through the common gate; dispatch stays blocked.

    The trusted caller must select every applicable mandatory check before observing
    results. This cannot authenticate grant origin, remote refs or evidence, nor
    replace a project's acceptance gates. Even matching evidence grants no write.
    """
    if not isinstance(request, Request) or request.action != 'merge':
        return Gate('BLOCKED', 'INVALID_MERGE_REQUEST')
    decision = evaluate(scope, request, standing=standing, observed=observed)
    if decision.allowed or decision.reason != 'MUTATION_DISABLED':
        return Gate('BLOCKED', decision.reason)
    try:
        standards, required = merge_requirements(request, standing.identity, attempt_id, planned_refs)
    except (TypeError, ValueError, AttributeError):
        return Gate('BLOCKED', 'INVALID_MERGE_PLAN')
    inspection = Request(request.task_id, request.target, request.change_sha,
                         'inspect_metadata', request.paths)
    gate = assess(report, repository=request.target, snapshot=request.change_sha,
                  standards=standards, required=required, request=inspection)
    if gate.status != 'PASS':
        return gate
    # Unlike the generic inspection gate, no extra rows or references are accepted.
    if (len(report['results']) != len(required)
            or any(row['evidence'] != list(required[(row['check_id'], row['subject'])])
                   for row in report['results'])):
        return Gate('BLOCKED', 'MERGE_EVIDENCE_MISMATCH')
    return Gate('BLOCKED', 'MERGE_EVIDENCE_MATCHES_MUTATION_DISABLED',
                evidence=gate.evidence, standards=gate.standards)
