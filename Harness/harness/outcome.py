"""Translate a declared outcome and observed stages into the existing Validation gate.

Caller-supplied evidence is not authenticated; no tool dispatch or release authority.
"""
import json
import re
import sys

from .policy import valid_id, valid_sha, safe_target
from .validation import Gate, assess

# Each profile fixes the minimum evidence for the named claim, not the full release policy.
PROFILES = {
    'branch_finalization': (('branch_classification', 'GIT_REF_INSPECTION'),
                            ('branch_disposition', 'GIT_REF_INSPECTION')),
    'source_review': (('source_review', 'SOURCE_INSPECTION'),),
    'build': (('candidate_build', 'BUILD_EXECUTION'),),
    'unit_regression': (('regression', 'UNIT_EXECUTION'),),
    'official_publication': (
        ('contract_regression', 'PROJECT_REGRESSION'),
        ('contract_build', 'PROJECT_BUILD_EXECUTION'),
        ('candidate_startup', 'TARGET_EXECUTION'),
        ('publish', 'PROJECT_PUBLICATION'),
        ('artifact_identity', 'ARTIFACT_INSPECTION')),
    'runtime': (('candidate_startup', 'TARGET_EXECUTION'),
                ('requested_behavior', 'TARGET_EXECUTION')),
    'self_update': tuple((stage, 'TARGET_EXECUTION') for stage in (
        'baseline_startup', 'remote_fetch', 'source_transition', 'dependency_prepare',
        'regression', 'candidate_build', 'candidate_startup', 'publish', 'relaunch',
        'version_and_state')),
}


def _task_branch(value):
    return (isinstance(value, str) and len(value) <= 120
            and re.fullmatch(r'(feature|fix|maintenance)/[a-z0-9]+(?:-[a-z0-9]+)*',
                             value, re.ASCII) is not None)


def _nonblank(value):
    return isinstance(value, str) and bool(value.strip()) and len(value) <= 256


def plan_evidence_disposition(plan, observation):
    """Classify supplied retention observations; never grant or execute removal."""
    def result(state, reason):
        return dict(disposition=state, reason=reason, scope='SUPPLIED_RETENTION_METADATA_ONLY')

    if not isinstance(plan, dict) or not isinstance(observation, dict):
        return result('RETAIN', 'RETENTION_INPUT_UNKNOWN')
    identity = plan.get('identity')
    keys = {'evidence_ref', 'storage_ref', 'sha256', 'source_sha', 'attempt_id', 'host_id'}
    if (not isinstance(identity, dict) or set(identity) != keys
            or not all(_nonblank(identity[k]) for k in ('evidence_ref', 'storage_ref'))
            or not isinstance(identity['sha256'], str)
            or re.fullmatch(r'[0-9a-f]{64}', identity['sha256']) is None
            or not valid_sha(identity['source_sha']) or not valid_id(identity['attempt_id'])
            or not valid_id(identity['host_id']) or observation.get('identity') != identity
            or observation.get('identity_current') is not True):
        return result('RETAIN', 'EVIDENCE_IDENTITY_UNVERIFIED')
    if observation.get('scope_allowed') is False:
        return result('BLOCKED', 'RETENTION_SCOPE_DENIED')
    protected = ('active_claim', 'legal_or_security_hold', 'required_for_acceptance',
                 'required_for_recovery', 'live_reference', 'unique_required_content')
    if any(observation.get(k) is True for k in protected):
        return result('KEEP', 'EVIDENCE_STILL_REQUIRED')
    if (not all(observation.get(k) is False for k in protected)
            or not all(observation.get(k) is True for k in
                       ('scope_allowed', 'owned', 'references_checked', 'retention_reviewed'))
            or not _nonblank(observation.get('review_ref'))):
        return result('RETAIN', 'RETENTION_PREREQUISITES_UNVERIFIED')
    reason = observation.get('cleanup_reason')
    if reason not in ('redundant', 'superseded', 'temporary'):
        return result('RETAIN', 'CLEANUP_PURPOSE_UNVERIFIED')
    if reason == 'redundant':
        replacement = observation.get('replacement')
        if not isinstance(replacement, dict):
            return result('RETAIN', 'REPLACEMENT_UNVERIFIED')
        other = replacement.get('identity')
        if (not isinstance(other, dict) or set(other) != keys
                or not _nonblank(other['storage_ref']) or other['storage_ref'] == identity['storage_ref']
                or any(other[k] != identity[k] for k in keys - {'storage_ref'})
                or replacement.get('readback_verified') is not True
                or replacement.get('retained') is not True
                or replacement.get('accessible') is not True
                or not _nonblank(replacement.get('readback_ref'))):
            return result('RETAIN', 'REPLACEMENT_UNVERIFIED')
    recovery = observation.get('recovery_required')
    if (type(recovery) is not bool or (recovery and
            (observation.get('recovery_verified') is not True
             or not _nonblank(observation.get('recovery_ref'))))):
        return result('RETAIN', 'RECOVERY_UNVERIFIED')
    return result('CLEANUP_CANDIDATE', 'RETENTION_REVIEW_MATCHES')


def _branch_disposition(plan, seen):
    """Check supplied, task-bound ref evidence; never authorize or execute deletion."""
    classification = seen['branch_classification']
    disposition = seen['branch_disposition']
    state = classification.get('classification')
    if state not in ('ACTIVE', 'MERGED', 'RETAINED', 'ABANDONED_CANDIDATE', 'UNKNOWN'):
        return 'INVALID_BRANCH_CLASSIFICATION'
    if disposition.get('disposition') == 'DELETED_VERIFIED':
        flags = ('authorized', 'required_checks_pass', 'temporary', 'integration_verified',
                 'recovery_verified', 'unprotected_verified', 'no_open_pr_verified',
                 'lease_verified', 'remote_absent')
        if (state != 'MERGED' or not all(disposition.get(k) is True for k in flags)
                or disposition.get('checked_tip_sha') != plan['branch_tip_sha']
                or not _nonblank(disposition.get('authorization_ref'))
                or not _nonblank(disposition.get('recovery_ref'))):
            return 'UNVERIFIED_BRANCH_DELETION'
    elif disposition.get('disposition') == 'RETAINED':
        if (disposition.get('remote_absent') is not False
                or disposition.get('observed_tip_sha') != plan['branch_tip_sha']
                or not _nonblank(disposition.get('retention_reason'))
                or not _nonblank(disposition.get('next_action'))):
            return 'UNVERIFIED_BRANCH_RETENTION'
    else:
        return 'UNKNOWN_BRANCH_DISPOSITION'
    return None


def _subject(plan, stage):
    parts = [plan['claim'], plan['host_id'], plan['attempt_id'],
             plan.get('baseline_sha') or '-', plan['candidate_sha']]
    if plan['claim'] == 'official_publication':
        contract = plan.get('contract_sha')
        if not valid_sha(contract):
            raise ValueError('invalid project build contract identity')
        parts.append(contract)
    if plan['claim'] == 'branch_finalization':
        if not _task_branch(plan.get('branch')) or not valid_sha(plan.get('branch_tip_sha')):
            raise ValueError('invalid task branch identity')
        parts.extend((plan['branch'], plan['branch_tip_sha']))
    return ':'.join((*parts, stage))


def outcome_requirements(plan):
    """Bind fixed claim stages to evidence references declared in the trusted plan."""
    claim = plan['claim']
    refs = plan.get('evidence_refs')
    profile = dict(PROFILES[claim])
    if (not isinstance(refs, dict) or set(refs) != set(profile)
            or not all(isinstance(v, str) and v.strip() and len(v) <= 256 for v in refs.values())
            or len(set(refs.values())) != len(refs)):
        raise ValueError('invalid planned evidence references')
    return {('VERIFICATION_STATE', _subject(plan, stage)): (refs[stage],)
            for stage in profile}


def assess_outcome(plan, report, *, request=None):
    """Assess only this declared claim, attempt, source pair and host.

    Plan is trusted caller input, created before verification. Report rows must
    reference actual observed evidence; source/fixture evidence cannot substitute.
    """
    def blocked(reason):
        return Gate('BLOCKED', reason)

    if not isinstance(plan, dict) or not isinstance(report, dict):
        return blocked('INVALID_OUTCOME_INPUT')
    claim = plan.get('claim')
    if not isinstance(claim, str) or claim not in PROFILES:
        return blocked('UNKNOWN_OUTCOME')
    repo, candidate, baseline = (plan.get(k) for k in ('repository', 'candidate_sha', 'baseline_sha'))
    host, attempt = (plan.get(k) for k in ('host_id', 'attempt_id'))
    if (not safe_target(repo) or not valid_sha(candidate) or not valid_id(host)
            or not valid_id(attempt) or (baseline is not None and not valid_sha(baseline))
            or (claim == 'self_update' and (not valid_sha(baseline) or baseline == candidate))):
        return blocked('INVALID_OUTCOME_IDENTITY')
    identity = {k: plan.get(k) for k in ('claim', 'repository', 'candidate_sha', 'baseline_sha', 'host_id', 'attempt_id')}
    if claim == 'official_publication':
        if not valid_sha(plan.get('contract_sha')):
            return blocked('INVALID_BUILD_CONTRACT')
        identity['contract_sha'] = plan['contract_sha']
    if claim == 'branch_finalization':
        if not _task_branch(plan.get('branch')) or not valid_sha(plan.get('branch_tip_sha')):
            return blocked('INVALID_BRANCH_IDENTITY')
        identity.update(branch=plan['branch'], branch_tip_sha=plan['branch_tip_sha'])
    if report.get('identity') != identity or report.get('standards') != plan.get('standards'):
        return blocked('OUTCOME_IDENTITY_MISMATCH')
    try:
        required = outcome_requirements(plan)
    except (KeyError, ValueError, TypeError):
        return blocked('INVALID_OUTCOME_REQUIREMENTS')
    stages = report.get('stages')
    if not isinstance(stages, list):
        return blocked('MISSING_STAGE_EVIDENCE')
    profile = dict(PROFILES[claim])
    seen = {}
    for row in stages:
        if not isinstance(row, dict):
            return blocked('INVALID_STAGE')
        name = row.get('stage')
        if not isinstance(name, str) or name not in profile or name in seen:
            return blocked('INVALID_OR_DUPLICATE_STAGE')
        seen[name] = row
    # Failures must not be hidden by missing later steps. No Owner approval override.
    if any(row.get('status') == 'FAIL' and row.get('identity') == identity
           and row.get('kind') == profile[name]
           and isinstance(row.get('evidence_ref'), str) and row['evidence_ref'].strip()
           for name, row in seen.items()):
        return blocked('OUTCOME_STAGE_FAILED')
    results = []
    for stage, kind in PROFILES[claim]:
        row = seen.get(stage)
        if row is None:
            return blocked('MISSING_STAGE_EVIDENCE')
        if row.get('identity') != identity or row.get('kind') != kind:
            return blocked('STAGE_EVIDENCE_MISMATCH')
        if row.get('status') != 'PASS':
            return blocked('OUTCOME_STAGE_NOT_PASS')
        evidence = row.get('evidence_ref')
        if not isinstance(evidence, str) or not evidence.strip() or len(evidence) > 256:
            return blocked('MISSING_STAGE_EVIDENCE')
        # Bind each requirement to the intended host, source pair, attempt and stage.
        subject = _subject(plan, stage)
        key = ('VERIFICATION_STATE', subject)
        if required[key] != (evidence,):
            return blocked('STAGE_EVIDENCE_MISMATCH')
        results.append(dict(check_id=key[0], subject=subject, status='PASS',
                            applicability='APPLICABLE', requirement='REQUIRED',
                            evidence=[evidence], reason_code='OUTCOME_STAGE_OBSERVED',
                            message='Caller-supplied stage evidence', exception_ref=None))
    if claim == 'branch_finalization':
        reason = _branch_disposition(plan, seen)
        if reason:
            return blocked(reason)
    standards = plan.get('standards')
    return assess(dict(schema_version=1, repository=repo,
                       snapshot={'id': candidate, 'dirty': report.get('dirty')},
                       standards=standards, results=results), repository=repo,
                  snapshot=candidate, standards=standards, required=required, request=request)


def main():
    """Explicit evidence intake; not an automatic response interception hook."""
    try:
        raw = sys.stdin.read(262145)
        if len(raw) > 262144:
            raise ValueError('input limit')
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError('invalid envelope')
        gate = assess_outcome(data.get('plan'), data.get('report'))
    except (ValueError, TypeError, RecursionError):
        print(json.dumps({'gate': 'BLOCKED', 'reason': 'INVALID_INPUT'}))
        return 2
    print(json.dumps({'gate': gate.status, 'reason': gate.reason,
                      'scope': 'SUPPLIED_OUTCOME_EVIDENCE_ONLY'}))
    return 0 if gate.status == 'PASS' else 1


if __name__ == '__main__':
    raise SystemExit(main())
