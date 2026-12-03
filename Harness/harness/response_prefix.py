"""Render/check an opted-in prefix from separate, caller-observed identities.

No authentication of caller evidence or interception of hosted chat responses.
"""
import re
from string import Formatter

from .context import verified_version

_FIELDS = ('version', 'model', 'memory', 'git', 'lookup')


def _text(value, limit=80):
    return (isinstance(value, str) and 0 < len(value) <= limit
            and value == value.strip() and value.isprintable()
            and not any(c in value for c in '|[]{}'))


def _sha(value):
    return isinstance(value, str) and re.fullmatch('[0-9a-f]{40}', value) is not None


def _compact_fields(data):
    """Determine required fields from supplied status, not from the draft."""
    lookup, git, memory = (data.get(k) for k in ('lookup', 'git', 'memory'))
    if (lookup not in ('Live', 'Cached', 'Stale', 'Unknown')
            or git not in ('Unchanged', 'Updated', 'Blocked', 'Unknown')
            or memory not in ('MEMORY_ON', 'MEMORY_OFF', 'MEMORY_UNKNOWN')):
        raise ValueError('INVALID_COMPACT_STATUS')
    return (('version', 'model', 'lookup')
            + (() if git == 'Unchanged' else ('git',))
            + (() if memory == 'MEMORY_ON' else ('memory',)))


def render_prefix(data):
    """Return a prefix from independent inputs; never trust an expected string."""
    if not isinstance(data, dict):
        raise ValueError('INVALID_PREFIX_INPUT')
    version = data.get('specification_version')
    observed = data.get('specification_commit')
    expected = data.get('expected_specification_commit')
    compact = data.get('compact', False)
    if type(compact) is not bool:
        raise ValueError('INVALID_PREFIX_MODE')
    fields = _compact_fields(data) if compact else _FIELDS
    lookup = data.get('lookup')
    blob = data.get('specification_blob')
    source = data.get('specification_text')
    if compact and lookup == 'Unknown':
        if any(v is not None for v in (version, observed, blob, source)) or (expected is not None and not _sha(expected)):
            raise ValueError('UNKNOWN_SPECIFICATION_CONFLICT')
        version = 'UNKNOWN'
    else:
        if not all(_sha(v) for v in (observed, blob)) or (expected is not None and not _sha(expected)):
            raise ValueError('SPECIFICATION_IDENTITY_MISSING')
        if (not compact or lookup == 'Live') and observed != expected:
            raise ValueError('STALE_SPECIFICATION_IDENTITY')
        if compact and lookup == 'Cached' and expected not in (None, observed):
            raise ValueError('STALE_SPECIFICATION_IDENTITY')
        if not isinstance(version, str) or not re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+', version):
            raise ValueError('INVALID_SPECIFICATION_VERSION')
        if verified_version(source, blob) != version:
            raise ValueError('SPECIFICATION_VERSION_MISMATCH')
    model = data.get('model')
    if model is None:
        model = 'UNKNOWN'
    elif not _text(model) or not _text(data.get('model_ref'), 256):
        raise ValueError('MODEL_IDENTITY_UNVERIFIED')
    values = dict(version=version, model=model, **{k: data.get(k) for k in _FIELDS[2:]})
    if not all(_text(v) for v in values.values()):
        raise ValueError('INVALID_PREFIX_FIELD')
    template = data.get('template')
    if not isinstance(template, str) or not template.isprintable() or len(template) > 256:
        raise ValueError('INVALID_PREFIX_TEMPLATE')
    parts = list(Formatter().parse(template))
    if (tuple(field for _, field, _, _ in parts if field is not None) != fields
            or any(spec or conversion is not None for _, field, spec, conversion in parts if field is not None)):
        raise ValueError('INVALID_PREFIX_TEMPLATE')
    result = template.format(**values)
    if len(result) > 256:
        raise ValueError('INVALID_PREFIX_TEMPLATE')
    return result


def check_response_identity(data):
    """Compare against a generated prefix, not another caller-written prefix."""
    try:
        expected = render_prefix(data)
    except ValueError:
        return 'UNVERIFIED', 'PREFIX_IDENTITY_UNVERIFIED'
    actual = data.get('actual_prefix')
    if not isinstance(actual, str) or len(actual) > 256:
        return 'UNVERIFIED', 'PREFIX_EVIDENCE_MISSING'
    if actual != expected:
        return 'FAIL', 'PREFIX_IDENTITY_MISMATCH'
    return 'PASS', 'SUPPLIED_PREFIX_IDENTITIES_MATCH'
