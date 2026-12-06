"""Pure metadata preflight; never opens paths or dispatches tools."""
from dataclasses import dataclass
import re

_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}\Z", re.ASCII)
_SHA = re.compile(r"[a-f0-9]{40}\Z", re.ASCII)
_PART = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,79}\Z", re.ASCII)
_EXCLUDED = {"restricted"}
_EXCLUDED_PREFIXES = ("restrictedproject", "privatecontext")
_DENIED = {"config", "log", "logs", "state", "reports", "backup", "output", "venv", "node_modules", "credentials", "secrets", "private", "token", "password", "key", "keys", "id_rsa", "id_ed25519"}
_DEVICES = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)), *(f"lpt{i}" for i in range(1, 10))}
_READ = {"inspect_metadata"}
_MUTATE = {"edit", "merge", "delete"}
_STANDING_ACTIONS = frozenset(("edit", "merge"))


def valid_id(value):
    return isinstance(value, str) and _ID.fullmatch(value) is not None


def valid_sha(value):
    return isinstance(value, str) and _SHA.fullmatch(value) is not None


def _excluded_name(value):
    name = re.sub(r"[^a-z0-9]", "", value.lower())
    return name in _EXCLUDED or name.startswith(_EXCLUDED_PREFIXES)


def safe_target(value):
    return valid_id(value) and not _excluded_name(value)


def safe_path(value):
    if not isinstance(value, str) or not value or len(value) > 240:
        return False
    parts = value.split("/")
    for index, part in enumerate(parts):
        # Permit only the standard Git control filenames as leaves, not hidden
        # directories. Exact scope, exclusions and host authority still apply.
        if index == len(parts) - 1 and part in (".gitignore", ".gitattributes"):
            continue
        if not _PART.fullmatch(part) or part.endswith(".") or _excluded_name(part):
            return False
        name = part.lower()
        stem = name.split(".", 1)[0]
        tokens = set(re.split(r"[._-]+", name))
        if stem in _DENIED or stem in _DEVICES or tokens & _DENIED:
            return False
        if name.endswith((".pem", ".pfx", ".key", ".env", ".log")):
            return False
    return True


@dataclass(frozen=True)
class Scope:
    task_id: str
    target: str
    source_sha: str
    paths: tuple[str, ...]


@dataclass(frozen=True)
class Request:
    task_id: str
    target: str
    source_sha: str
    action: str
    paths: tuple[str, ...]
    change_sha: str | None = None


@dataclass(frozen=True)
class Approval:
    request: Request


@dataclass(frozen=True)
class AuthorityIdentity:
    grant_sha: str
    policy_sha: str
    standards_sha: str
    host_id: str


@dataclass(frozen=True)
class StandingGrant:
    """Caller-supplied bounded grant metadata, not an authenticated Owner grant."""
    identity: AuthorityIdentity
    target: str
    actions: tuple[str, ...]
    paths: tuple[str, ...]
    active: bool


@dataclass(frozen=True)
class GrantObservation:
    """Current authority and exact task observed by a trusted caller."""
    identity: AuthorityIdentity
    request: Request
    routine: bool


@dataclass(frozen=True)
class Decision:
    allowed: bool
    reason: str
    request: Request | None = None


def metadata_request(request):
    """Check a complete lexical read request, not authority or filesystem state."""
    return (isinstance(request, Request) and valid_id(request.task_id)
            and safe_target(request.target) and valid_sha(request.source_sha)
            and request.action == "inspect_metadata" and request.change_sha is None
            and isinstance(request.paths, tuple) and bool(request.paths)
            and all(map(safe_path, request.paths)))


def matches_metadata(decision, request):
    return (isinstance(decision, Decision) and decision.allowed is True
            and decision.reason == "METADATA_ONLY" and metadata_request(request)
            and decision.request == request)


def _valid_authority(identity):
    return (isinstance(identity, AuthorityIdentity) and valid_id(identity.host_id)
            and all(map(valid_sha, (identity.grant_sha, identity.policy_sha, identity.standards_sha))))


def _standing_reason(request, grant, observed):
    """Fail closed on malformed/stale supplied metadata; never grant write authority."""
    if observed is None:
        return "MISSING_EVIDENCE"
    if (not isinstance(grant, StandingGrant) or not isinstance(observed, GrantObservation)
            or not _valid_authority(grant.identity) or not _valid_authority(observed.identity)
            or not isinstance(observed.request, Request) or not safe_target(grant.target)
            or type(grant.active) is not bool or type(observed.routine) is not bool
            or not isinstance(grant.actions, tuple) or not grant.actions
            or not all(isinstance(a, str) and a in _STANDING_ACTIONS for a in grant.actions)
            or len(set(grant.actions)) != len(grant.actions)
            or not isinstance(grant.paths, tuple) or not grant.paths
            or not all(map(safe_path, grant.paths)) or len(set(grant.paths)) != len(grant.paths)):
        return "INVALID_GRANT"
    if grant.identity != observed.identity:
        return "STALE_GRANT"
    if observed.request != request:
        return "STALE_APPROVAL"
    if not grant.active or not observed.routine or request.action not in _STANDING_ACTIONS:
        return "APPROVAL_REQUIRED"
    if (request.target != grant.target or request.action not in grant.actions
            or not set(request.paths).issubset(grant.paths)):
        return "OUT_OF_SCOPE"
    # No authenticated grant reader, mutation adapter or outcome gate is enabled.
    return "MUTATION_DISABLED"


def evaluate(scope: Scope, request: Request, approval: Approval | None = None, *,
             standing: StandingGrant | None = None, observed: GrantObservation | None = None) -> Decision:
    """Evaluate trusted caller-supplied metadata, not filesystem or approval authenticity."""
    def deny(reason):
        return Decision(False, reason)

    if not isinstance(scope, Scope) or not isinstance(request, Request):
        return deny("INVALID_INPUT")
    if not isinstance(request.action, str) or request.action not in _READ | _MUTATE:
        return deny("UNKNOWN_ACTION")
    if not safe_target(scope.target) or not safe_target(request.target):
        return deny("EXCLUDED_TARGET")
    if not valid_id(scope.task_id) or not valid_id(request.task_id):
        return deny("INVALID_INPUT")
    if not valid_sha(scope.source_sha) or not valid_sha(request.source_sha):
        return deny("MISSING_EVIDENCE")
    if (scope.task_id, scope.target) != (request.task_id, request.target):
        return deny("OUT_OF_SCOPE")
    if scope.source_sha != request.source_sha:
        return deny("STALE_SOURCE")
    for paths in (scope.paths, request.paths):
        if not isinstance(paths, tuple) or not paths or not all(map(safe_path, paths)):
            return deny("UNSAFE_PATH")
    if not set(request.paths).issubset(scope.paths):
        return deny("OUT_OF_SCOPE")
    if standing is None and observed is not None:
        return deny("INVALID_INPUT")
    if standing is not None and (approval is not None or request.action not in _MUTATE):
        return deny("INVALID_INPUT")
    if request.action in _MUTATE:
        if not valid_sha(request.change_sha):
            return deny("MISSING_EVIDENCE")
        if standing is not None:
            return deny(_standing_reason(request, standing, observed))
        if approval is None:
            return deny("APPROVAL_REQUIRED")
        if not isinstance(approval, Approval) or approval.request != request:
            return deny("STALE_APPROVAL")
        return deny("MUTATION_DISABLED")
    if request.change_sha is not None:
        return deny("INVALID_INPUT")
    return Decision(True, "METADATA_ONLY", request)
