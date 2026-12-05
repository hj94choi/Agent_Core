"""Private portable context-planning pilot; no I/O or authority is granted."""
from dataclasses import dataclass
from harness.context import _SPECIAL
from harness.policy import safe_path, safe_target


_STANDARDS = {
    'code': ('DEVELOPMENT.md',),
    'ui': ('DEVELOPMENT.md', 'UI_STANDARD.md'),
    'build': ('BUILD.md', 'VERSIONING.md'),
    'performance': ('DEVELOPMENT.md', 'PERFORMANCE.md'),
    'audit': ('REPOSITORY_GOVERNANCE.md', 'INSPECTION_CONTRACT.md'),
    'diagnose': ('DEVELOPMENT.md',),
}


@dataclass(frozen=True)
class Profile:
    """Trusted host aliases and relative paths, not remote URLs or grants."""
    canonical: tuple[str, str]
    standards_repo: str
    standards_prefix: str
    projects: tuple[tuple[str, tuple[str, ...]], ...]
    private_context: tuple[str, str] | None = None


@dataclass(frozen=True)
class Source:
    repository: str
    path: str
    reason: str


def _pair(pair):
    return (isinstance(pair, tuple) and len(pair) == 2
            and safe_target(pair[0]) and safe_path(pair[1]))


def _profile(profile):
    if (not isinstance(profile, Profile) or not _pair(profile.canonical)
            or not safe_target(profile.standards_repo)
            or not isinstance(profile.standards_prefix, str)
            or (profile.standards_prefix and not safe_path(profile.standards_prefix))
            or not isinstance(profile.projects, tuple) or len(profile.projects) > 64):
        raise ValueError('invalid source profile')
    projects = {}
    for entry in profile.projects:
        if (not isinstance(entry, tuple) or len(entry) != 2 or not safe_target(entry[0])
                or not isinstance(entry[1], tuple) or not 1 <= len(entry[1]) <= 16
                or not all(map(safe_path, entry[1]))
                or len({p.casefold() for p in entry[1]}) != len(entry[1])
                or entry[0].casefold() in {p.casefold() for p in projects}):
            raise ValueError('invalid project bindings')
        projects[entry[0]] = entry[1]
    aliases = (profile.canonical[0], profile.standards_repo, *projects)
    if len(set(aliases)) != len({a.casefold() for a in aliases}):
        raise ValueError('ambiguous repository aliases')
    if profile.private_context is not None:
        if (not _pair(profile.private_context)
                or profile.private_context[0].casefold() in {a.casefold() for a in aliases}):
            raise ValueError('private source must have a separate alias')
    return projects


def discover(profile, kind, *, allowed_sources, target=None, user_context=False):
    """Return exact candidate reads; missing required scope blocks the plan.

    The host must independently authenticate the profile, scope, aliases and
    current source identities before any read. This function opens nothing.
    """
    projects = _profile(profile)
    if (not isinstance(kind, str) or kind not in _SPECIAL
            or type(user_context) is not bool or not isinstance(allowed_sources, tuple)
            or not 1 <= len(allowed_sources) <= 256 or not all(map(_pair, allowed_sources))
            or len({(r.casefold(), p.casefold()) for r, p in allowed_sources}) != len(allowed_sources)):
        raise ValueError('invalid task scope')
    if target is not None and (not safe_target(target) or target not in projects):
        raise ValueError('excluded or unapproved project')
    if target is None and kind in ('code', 'ui', 'build', 'performance'):
        raise ValueError('project target required')
    sources = [Source(*profile.canonical, 'canonical_policy')]
    if target is not None:
        for name in ('README.md', *_STANDARDS.get(kind, ())):
            path = '/'.join(filter(None, (profile.standards_prefix, name)))
            sources.append(Source(profile.standards_repo, path,
                                  'standard_map' if name == 'README.md' else 'task_standard'))
        sources.extend(Source(target, path, 'project_context') for path in projects[target])
    if user_context:
        if profile.private_context is None:
            raise ValueError('private context not configured')
        sources.append(Source(*profile.private_context, 'relevant_approved_context'))
    unique = {}
    for source in sources:
        pair = (source.repository, source.path)
        if not _pair(pair) or pair not in allowed_sources:
            raise ValueError('required source outside file scope')
        unique.setdefault(pair, source)
    return tuple(unique.values())


@dataclass(frozen=True)
class HookResult:
    event: str
    sources: tuple[Source, ...]


def dispatch(event, profile, kind, *, allowed_sources, target=None, user_context=False):
    """Explicit synchronous planning hook; no I/O or implicit host interception."""
    if event not in ('PreTask', 'OnContextGap'):
        raise ValueError('unsupported hook')
    return HookResult(event, discover(profile, kind, allowed_sources=allowed_sources,
                                      target=target, user_context=user_context))
