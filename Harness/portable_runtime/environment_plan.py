"""Read-only Python environment selection pilot; never launches or restores an environment.

A consumer supplies a native version-constraint evaluator and trusted, bounded local
observations. Matching identifiers is not proof of package integrity, authorization,
or build success. The controller must re-observe before use.
"""
from dataclasses import dataclass
import re
from importlib.machinery import EXTENSION_SUFFIXES
import struct
import sys
import sysconfig


def _digest(value):
    return isinstance(value, str) and re.fullmatch(r'[0-9a-f]{64}', value) is not None


def _token(value):
    return isinstance(value, str) and re.fullmatch(r'[A-Za-z0-9_.-]{1,128}', value) is not None


@dataclass(frozen=True)
class Runtime:
    implementation: str
    version: tuple
    abi: str
    platform: str
    bits: int

    def valid(self):
        return (all(_token(x) for x in (self.implementation, self.abi, self.platform))
                and type(self.version) is tuple and len(self.version) == 3
                and all(type(x) is int and 0 <= x <= 999 for x in self.version)
                and type(self.bits) is int and self.bits in (32, 64))


def current_runtime():
    """Observe only the running interpreter; do not scan PATH or launch candidates."""
    if sys.version_info.releaselevel != 'final':
        raise ValueError('PRERELEASE_RUNTIME_UNSUPPORTED')
    abi = sysconfig.get_config_var('SOABI')
    if not abi and sys.platform == 'win32':
        # Windows CPython may expose the ABI only in its qualified extension suffix.
        tags = {suffix[1:-4] for suffix in EXTENSION_SUFFIXES
                if re.fullmatch(r'\.cp[0-9]{2,4}[a-z]*-win_[A-Za-z0-9_]+\.pyd', suffix)}
        if len(tags) == 1:
            abi = tags.pop()
    if not abi:
        raise ValueError('RUNTIME_ABI_UNVERIFIED')
    result = Runtime(sys.implementation.name, tuple(sys.version_info[:3]), abi,
                     sysconfig.get_platform(), struct.calcsize('P') * 8)
    if not result.valid():
        raise ValueError('RUNTIME_IDENTITY_UNVERIFIED')
    return result


@dataclass(frozen=True)
class Candidate:
    slot: str  # opaque, host-local identifier; not an executable path
    host: str
    runtime: Runtime
    project_sha256: str | None = None
    inputs_sha256: str | None = None
    inventory_sha256: str | None = None
    state: str = 'UNKNOWN'  # controller observation: BASE, PREPARED, INVALID, UNKNOWN

    def valid(self):
        return (_token(self.slot) and _token(self.host) and type(self.runtime) is Runtime
                and self.runtime.valid() and self.state in ('BASE', 'PREPARED', 'INVALID', 'UNKNOWN')
                and all(x is None or _digest(x) for x in
                        (self.project_sha256, self.inputs_sha256, self.inventory_sha256)))


@dataclass(frozen=True)
class Decision:
    status: str
    reason: str
    slot: str | None = None
    execution: str = 'NOT_RUN'
    authority: str = 'UNVERIFIED'


def plan(*, host, project_sha256, inputs_sha256, expected_inventory, candidates,
         compatible, explicit=None):
    """Select from trusted ordered observations; no filesystem writes or subprocesses.

    inputs binds exact lock/build/toolchain inputs. expected_inventory maps each
    eligible exact runtime to a separately established expected installed inventory
    digest, not a hash of a requirements file. An adapter must establish the actual
    project-native compatibility and observed state/inventory; missing evidence blocks.
    Explicit selection never falls back to another slot. A restore plan is not approval.
    """
    blocked = lambda reason: Decision('BLOCKED', reason)
    if (not _token(host) or not _digest(project_sha256) or not _digest(inputs_sha256)
            or not callable(compatible) or type(candidates) not in (list, tuple)
            or len(candidates) > 64 or type(expected_inventory) is not dict
            or len(expected_inventory) > 64
            or any(type(k) is not Runtime or not k.valid() or not _digest(v)
                   for k, v in expected_inventory.items())
            or (explicit is not None and not _token(explicit))):
        return blocked('INVALID_PLAN_INPUT')
    if any(type(c) is not Candidate or not c.valid() for c in candidates):
        return blocked('INVALID_OBSERVATION')
    if len({c.slot for c in candidates}) != len(candidates):
        return blocked('AMBIGUOUS_SLOT')
    chosen = [c for c in candidates if explicit is None or c.slot == explicit]
    if not chosen:
        return blocked('EXPLICIT_SLOT_MISSING' if explicit else 'NO_RUNTIME_OBSERVED')
    if any(c.host != host for c in chosen):
        return blocked('OBSERVATION_HOST_MISMATCH')
    if any(c.state == 'UNKNOWN' for c in chosen):
        return blocked('OBSERVATION_UNVERIFIED')
    restore = None
    for c in chosen:
        try:
            allowed = compatible(c.runtime)
        except (ValueError, TypeError, RuntimeError):
            return blocked('COMPATIBILITY_UNVERIFIED')
        if type(allowed) is not bool:
            return blocked('COMPATIBILITY_UNVERIFIED')
        if not allowed:
            if explicit is not None:
                return blocked('EXPLICIT_RUNTIME_INCOMPATIBLE')
            continue
        if c.state == 'INVALID':
            if explicit is not None:
                return blocked('EXPLICIT_ENVIRONMENT_INVALID')
            continue
        expected = expected_inventory.get(c.runtime)
        if expected is None:
            if explicit is not None:
                return blocked('EXPECTED_INVENTORY_MISSING')
            continue
        if c.state == 'PREPARED':
            if (c.project_sha256 == project_sha256 and c.inputs_sha256 == inputs_sha256
                    and c.inventory_sha256 == expected):
                return Decision('REUSE_CANDIDATE', 'OBSERVED_IDENTITIES_MATCH', c.slot)
            if explicit is not None:
                return blocked('EXPLICIT_ENVIRONMENT_MISMATCH')
        elif c.state == 'BASE' and restore is None:
            restore = c.slot
    if restore is not None:
        return Decision('RESTORE_PLAN_ONLY', 'SEPARATE_ENVIRONMENT_REQUIRED', restore)
    return blocked('NO_COMPATIBLE_PREPARED_OR_BASE_RUNTIME')
