"""Fixed-schema JSONL events; no raw prompt, target path or tool output."""
from datetime import datetime, timezone
import json
import re
from uuid import uuid4

from .policy import Decision, matches_metadata, valid_sha

_REASONS = {"INVALID_INPUT", "UNKNOWN_ACTION", "EXCLUDED_TARGET", "MISSING_EVIDENCE", "OUT_OF_SCOPE", "STALE_SOURCE", "UNSAFE_PATH", "APPROVAL_REQUIRED", "STALE_APPROVAL", "MUTATION_DISABLED", "METADATA_ONLY", "INVALID_GRANT", "STALE_GRANT"}
_TRIGGERS = {"owner_request", "self_review", "regression_test"}
_ACTIONS = {"inspect_metadata", "edit", "merge", "delete"}


def record(stream, *, task_id, trigger, action, decision, policy_version=None, policy_sha=None, request=None):
    """Append one event to a trusted caller-owned stream; propagate write failures.

    Task IDs must be generated UUID hex; policy identity is supplied by the
    trusted caller or absent. This does not authenticate metadata or approvals.
    """
    if not isinstance(task_id, str) or not re.fullmatch(r"[a-f0-9]{32}", task_id):
        raise ValueError("invalid task id")
    if not isinstance(trigger, str) or trigger not in _TRIGGERS:
        raise ValueError("invalid trigger")
    if not isinstance(decision, Decision) or not isinstance(decision.reason, str) or decision.reason not in _REASONS or type(decision.allowed) is not bool:
        raise ValueError("invalid decision")
    if decision.allowed != (decision.reason == "METADATA_ONLY"):
        raise ValueError("inconsistent decision")
    if decision.allowed and (not matches_metadata(decision, request)
                             or request.task_id != task_id or request.action != action):
        raise ValueError("metadata decision requires the matching request")
    if (policy_version is None) != (policy_sha is None):
        raise ValueError("incomplete policy identity")
    if policy_version is not None and (not isinstance(policy_version, str) or not re.fullmatch(r"[0-9]{1,6}\.[0-9]{1,6}\.[0-9]{1,6}", policy_version) or not valid_sha(policy_sha)):
        raise ValueError("invalid policy identity")
    event = {
        "schema_version": 1, "task_id": task_id, "event_id": uuid4().hex,
        "timestamp": datetime.now(timezone.utc).isoformat(), "trigger": trigger,
        "actor": "policy_guard", "policy_version": policy_version, "policy_sha": policy_sha,
        "task_state": "PREFLIGHT", "action": action if isinstance(action, str) and action in _ACTIONS else "unknown",
        "outcome": "ALLOW_METADATA" if decision.allowed else "DENY", "reason_code": decision.reason,
    }
    line = json.dumps(event, ensure_ascii=True, separators=(",", ":")) + "\n"
    if stream.write(line) != len(line):
        raise OSError("incomplete trace write")
    stream.flush()
    return event
