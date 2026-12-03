"""Classify supplied failure evidence and propose bounded next steps only."""
from dataclasses import dataclass
from .policy import valid_sha

CAUSES = {'noncompliance': 'REGRESSION_TEST', 'rule_gap': 'PROPOSE_RULE_REVIEW', 'project_specific': 'PROPOSE_PROJECT_REVIEW', 'environment': 'DIAGNOSE_ENVIRONMENT'}


@dataclass(frozen=True)
class Feedback:
    next_step: str
    retry_allowed: bool


def propose(*, cause, evidence_sha, previous_condition, current_condition, attempts, limit):
    if not isinstance(cause, str) or cause not in CAUSES or not valid_sha(evidence_sha):
        return Feedback('COLLECT_EVIDENCE', False)
    if type(attempts) is not int or type(limit) is not int or not 1 <= limit <= 5 or not 0 <= attempts < limit:
        return Feedback('STOP', False)
    changed = valid_sha(previous_condition) and valid_sha(current_condition) and previous_condition != current_condition
    return Feedback(CAUSES[cause], bool(changed and cause == 'noncompliance'))
