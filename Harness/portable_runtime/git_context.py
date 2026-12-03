"""Read approved documents at exact local Git refs; no fetch, execution or mutation."""
from dataclasses import dataclass, field
import hashlib
import os
from pathlib import Path
import re
import subprocess

from context_plan import Profile, Source, discover
from harness.policy import safe_target, valid_id, valid_sha

_MAX_BLOB = 200_000
_REF = re.compile(r'refs/(?:heads|remotes/origin)/[A-Za-z0-9][A-Za-z0-9_/-]{0,119}\Z', re.ASCII)


@dataclass(frozen=True)
class Binding:
    alias: str
    root: str
    origin: str
    ref: str
    revision: str


@dataclass(frozen=True)
class ReadRequest:
    task_id: str
    kind: str
    target: str | None
    sources: tuple[Source, ...]
    bindings: tuple[Binding, ...]
    private_context: bool


@dataclass(frozen=True)
class Approval:
    """Observation from the trusted host authority adapter, not a signed grant."""
    request: ReadRequest
    grant_id: str
    active: bool


@dataclass(frozen=True)
class Document:
    source: Source
    revision: str
    ref: str
    blob: str
    sha256: str
    content: str = field(repr=False)


class ReadBlocked(RuntimeError):
    """No partial document set is returned; reason contains no private paths."""


def _require(condition, reason):
    if not condition:
        raise ReadBlocked(reason)


def _binding(b):
    return (isinstance(b, Binding) and safe_target(b.alias)
            and isinstance(b.root, str) and bool(b.root) and '\x00' not in b.root
            and Path(b.root).is_absolute()
            and isinstance(b.origin, str) and 0 < len(b.origin) <= 512
            and all(32 < ord(c) < 127 for c in b.origin)
            and isinstance(b.ref, str) and _REF.fullmatch(b.ref) is not None
            and all(p and not p.endswith('.lock') for p in b.ref.split('/'))
            and valid_sha(b.revision))


def _approval(authorize, request, previous=None):
    try:
        current = authorize(request)
    except Exception:
        raise ReadBlocked('AUTHORITY_UNAVAILABLE') from None
    _require(isinstance(current, Approval) and current.active is True
             and current.request == request and valid_id(current.grant_id)
             and (previous is None or previous == current), 'AUTHORITY_CHANGED_OR_DENIED')
    return current


class _Git:
    def __init__(self, executable):
        _require(isinstance(executable, str) and Path(executable).is_absolute()
                 and Path(executable).is_file()
                 and (os.name != 'nt' or Path(executable).suffix.lower() == '.exe'), 'GIT_UNAVAILABLE')
        self.executable = executable
        allowed = {'PATH', 'SYSTEMROOT', 'WINDIR', 'COMSPEC', 'PATHEXT', 'LANG', 'LC_ALL', 'LC_CTYPE'}
        self.env = {k: v for k, v in os.environ.items() if k.upper() in allowed}
        self.env.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull,
                        GIT_ALLOW_PROTOCOL='', GIT_NO_LAZY_FETCH='1', GIT_TERMINAL_PROMPT='0',
                        GIT_OPTIONAL_LOCKS='0', GIT_NO_REPLACE_OBJECTS='1')

    def run(self, root, *args, limit=4096):
        try:
            p = subprocess.run([self.executable, '--no-pager', '--no-replace-objects',
                                '--literal-pathspecs', '-c', 'protocol.allow=never', '-C', str(root), *args],
                               env=self.env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                               stderr=subprocess.DEVNULL, timeout=15, check=False)
        except (OSError, subprocess.SubprocessError):
            raise ReadBlocked('GIT_READ_UNAVAILABLE') from None
        _require(p.returncode == 0 and len(p.stdout) <= limit, 'GIT_READ_FAILED')
        return p.stdout

    def identity(self, binding, *, require_current_ref=True):
        try:
            root = Path(binding.root).resolve(strict=True)
            top = Path(os.fsdecode(self.run(root, 'rev-parse', '--show-toplevel').rstrip(b'\r\n'))).resolve(strict=True)
            common = Path(os.fsdecode(self.run(root, 'rev-parse', '--path-format=absolute',
                                                '--git-common-dir').rstrip(b'\r\n'))).resolve(strict=True)
        except (OSError, ValueError, RuntimeError) as exc:
            if isinstance(exc, ReadBlocked):
                raise
            raise ReadBlocked('REPOSITORY_UNAVAILABLE') from None
        _require(root == top and common.is_dir(), 'REPOSITORY_ROOT_MISMATCH')
        _require(self.run(root, 'rev-parse', '--show-object-format').strip() == b'sha1', 'UNSUPPORTED_OBJECT_FORMAT')
        origin = self.run(root, 'config', '--local', '--no-includes', '--null', '--get-all', 'remote.origin.url')
        _require(origin == binding.origin.encode('ascii') + b'\0', 'ORIGIN_MISMATCH')
        if require_current_ref:
            self.ref(root, binding)
        else:
            _require(self.run(root, 'cat-file', '-t', binding.revision).strip() == b'commit',
                     'ORIGINAL_COMMIT_UNAVAILABLE')
        return root, common

    def ref(self, root, binding):
        ref = self.run(root, 'rev-parse', '--verify', binding.ref + '^{commit}').strip()
        _require(ref == binding.revision.encode('ascii'), 'LOCAL_REF_CHANGED')

    def blob(self, root, binding, source):
        path = source.path.encode('ascii')
        entry = self.run(root, 'ls-tree', '-z', '--full-tree', binding.revision, '--', source.path)
        match = re.fullmatch(rb'100644 blob ([a-f0-9]{40})\t' + re.escape(path) + rb'\x00', entry)
        _require(match is not None, 'NOT_A_REGULAR_TRACKED_DOCUMENT')
        blob = match[1].decode('ascii')
        size = self.run(root, 'cat-file', '-s', blob).strip()
        _require(re.fullmatch(rb'[0-9]{1,8}', size) is not None and int(size) <= _MAX_BLOB,
                 'DOCUMENT_SIZE_LIMIT')
        raw = self.run(root, 'cat-file', 'blob', blob, limit=_MAX_BLOB)
        digest = hashlib.sha1(b'blob ' + str(len(raw)).encode('ascii') + b'\0' + raw).hexdigest()
        _require(len(raw) == int(size) and digest == blob and b'\0' not in raw, 'DOCUMENT_IDENTITY_MISMATCH')
        try:
            content = raw.decode('utf-8')
        except UnicodeError:
            raise ReadBlocked('DOCUMENT_NOT_UTF8') from None
        return Document(source, binding.revision, binding.ref, blob, hashlib.sha256(raw).hexdigest(), content)


def read_context(profile: Profile, kind, *, task_id, bindings, allowed_sources,
                 authorize, git, target=None, user_context=False):
    """Read exact committed text from trusted host-configured local clones.

    Only a trusted host may supply the executable, bindings and authority callback.
    The callback must independently observe current authority, never echo this request.
    Local origin/ref checks do not authenticate the server or prove remote freshness.
    No network fetch, working-tree read, candidate code execution or mutation occurs.
    The host must protect Git metadata/executable and serialize conflicting changes;
    repeated checks are not an atomic authorization or filesystem lock.
    """
    sources = discover(profile, kind, allowed_sources=allowed_sources, target=target, user_context=user_context)
    _require(valid_id(task_id) and isinstance(bindings, tuple) and 0 < len(bindings) <= 64
             and all(map(_binding, bindings)) and callable(authorize), 'INVALID_READ_BINDINGS')
    by_alias = {b.alias: b for b in bindings}
    _require(len(by_alias) == len(bindings) and set(by_alias) == {s.repository for s in sources},
             'BINDING_SCOPE_MISMATCH')
    request = ReadRequest(task_id, kind, target, sources, bindings, user_context)
    grant = _approval(authorize, request)
    reader = _Git(git)
    identities = {b.alias: reader.identity(b) for b in bindings}
    _require(len({common for _, common in identities.values()}) == len(bindings), 'REPOSITORY_ALIAS_COLLISION')
    documents = []
    for source in sources:
        _approval(authorize, request, grant)
        b = by_alias[source.repository]
        root, _ = identities[b.alias]
        reader.ref(root, b)
        documents.append(reader.blob(root, b, source))
    _approval(authorize, request, grant)
    for b in bindings:
        _require(reader.identity(b) == identities[b.alias], 'REPOSITORY_IDENTITY_CHANGED')
    _approval(authorize, request, grant)
    return tuple(documents)
