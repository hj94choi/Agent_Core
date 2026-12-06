"""Select AOS rule sections from supplied, identity-matched canonical text."""
import hashlib
import re
from dataclasses import dataclass
from .policy import valid_sha

_COMMON = frozenset(('CAN', 'GOV', 'MEM', 'CTX', 'RSP', 'VER', 'AUT', 'RSK', 'FIN', 'FBK'))
_ENGINEERING = ('COD',)
_SPECIAL = {
    'explain': (), 'code': _ENGINEERING, 'ui': _ENGINEERING,
    'build': _ENGINEERING, 'performance': _ENGINEERING,
    'diagnose': ('DIA',), 'image': ('VIS',), 'numeric': ('NUM',),
    'audit': ('USR', 'COD', 'DIA', 'VIS', 'NUM'),
}


@dataclass(frozen=True)
class Context:
    version: str
    blob_sha: str
    sections: tuple[tuple[str, str], ...]


def verified_version(text, expected_blob):
    """Extract the unique version from exact supplied canonical Git blob bytes."""
    if not isinstance(text, str) or not valid_sha(expected_blob):
        raise ValueError('invalid context input')
    if len(text) > 200_000:
        raise ValueError('context limit')
    data = text.encode('utf-8')
    digest = hashlib.sha1(b'blob ' + str(len(data)).encode() + b'\0' + data).hexdigest()
    if digest != expected_blob:
        raise ValueError('context identity mismatch')
    version = re.findall(r'^\*\*Version:\*\* ([0-9]+\.[0-9]+\.[0-9]+)$', text, re.M)
    if len(version) != 1:
        raise ValueError('invalid canonical structure')
    return version[0]


def select(text, expected_blob, kind, *, user_context=False):
    """No retrieval/cache/network; expected identity must come from trusted Git evidence."""
    if not isinstance(kind, str) or kind not in _SPECIAL or type(user_context) is not bool:
        raise ValueError('invalid context input')
    version = verified_version(text, expected_blob)
    parts = list(re.finditer(r'^### ([A-Z]{3}-[0-9]{3}) — .+$', text, re.M))
    if not parts or len({m[1] for m in parts}) != len(parts):
        raise ValueError('invalid canonical structure')
    wanted = _COMMON | set(_SPECIAL[kind])
    if user_context:
        wanted |= {'USR'}
    if not wanted.issubset({m[1].split('-')[0] for m in parts}):
        raise ValueError('required rule category missing')
    sections = []
    for i, match in enumerate(parts):
        rule = match[1]
        if rule[:3] not in wanted:
            continue
        start = match.start()
        end = parts[i + 1].start() if i + 1 < len(parts) else len(text)
        # The rule starts with '### ', so only a later line can start '## '.
        # Search the original text rather than allocating and scanning a slice
        # with the regular expression for each selected rule.
        boundary = text.find('\n## ', start, end)
        if boundary != -1:
            end = boundary
        sections.append((rule, text[start:end].strip()))
    return Context(version, expected_blob, tuple(sections))
