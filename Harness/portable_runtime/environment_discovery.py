"""Bounded, read-only discovery of project-owned Python environment candidates.

The caller supplies trusted local roots and the project's directory convention.
Discovery never runs a candidate, proves dependency compatibility, or authorizes
use/restoration. Re-observe identity and trust before a subsequent probe.
"""
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
import re
import stat


class DiscoveryBlocked(ValueError):
    pass


@dataclass(frozen=True)
class Discovery:
    candidates: tuple[Path, ...]
    incomplete: int
    execution: str = 'NOT_RUN'


_NAME = re.compile(r'cpython-(\d{1,3})\.(\d{1,3})\.(\d{1,3})-[A-Za-z0-9_-]{1,64}\Z')
_SEGMENT = re.compile(r'[A-Za-z0-9_.-]{1,128}\Z')
_RESERVED = re.compile(r'(?:CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9])(?:\..*)?\Z', re.I)


def _parts(value):
    if not isinstance(value, str) or not value or len(value) > 1024:
        raise DiscoveryBlocked('INVALID_RELATIVE_PATH')
    parts = value.split('/')
    if len(parts) > 12 or any(p.endswith('.') or _RESERVED.fullmatch(p)
                               or not _SEGMENT.fullmatch(p) for p in parts):
        raise DiscoveryBlocked('INVALID_RELATIVE_PATH')
    return PurePosixPath(value).parts


def _plain(path, directory):
    try:
        info = path.lstat()
        if (stat.S_ISLNK(info.st_mode)
                or getattr(info, 'st_file_attributes', 0) & getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0)
                or path.resolve(strict=True) != path):
            raise DiscoveryBlocked('UNSAFE_ENVIRONMENT_PATH')
        if not (stat.S_ISDIR if directory else stat.S_ISREG)(info.st_mode):
            raise DiscoveryBlocked('UNEXPECTED_PATH_TYPE')
        return True
    except FileNotFoundError:
        return False
    except (OSError, RuntimeError) as exc:
        raise DiscoveryBlocked('DISCOVERY_UNVERIFIED') from exc


def _walk(root, parts, directory=True):
    path = root
    for i, part in enumerate(parts):
        path = path / part
        if not _plain(path, directory or i < len(parts) - 1):
            return None
    return path


def discover_prepared(root, *, fixed=(), versioned=None, windows=False, limit=64):
    """Return only structurally present slots; names are hints, not runtime proof.

    A missing slot is normal; an incomplete slot is counted and preserved. Unsafe
    paths or an oversized inventory block discovery instead of silently truncating.
    Non-Windows symlink-based venv launchers require a separate trusted observer.
    """
    if (type(limit) is not int or not 1 <= limit <= 64 or type(windows) is not bool
            or type(fixed) not in (tuple, list) or len(fixed) > limit):
        raise DiscoveryBlocked('INVALID_DISCOVERY_CONTRACT')
    fixed_parts = [_parts(p) for p in fixed]
    group_parts = _parts(versioned) if versioned is not None else None
    root = Path(root)
    if not root.is_absolute() or not _plain(root, True):
        raise DiscoveryBlocked('PROJECT_ROOT_UNVERIFIED')
    slots = list(fixed_parts)
    if group_parts is not None:
        group = _walk(root, group_parts)
        if group is not None:
            entries = []
            try:
                for count, path in enumerate(group.iterdir(), 1):
                    if count > limit:
                        raise DiscoveryBlocked('ENVIRONMENT_INVENTORY_LIMIT')
                    match = _NAME.fullmatch(path.name)
                    if match:
                        entries.append((tuple(map(int, match.groups())), path.name))
            except OSError as exc:
                raise DiscoveryBlocked('DISCOVERY_UNVERIFIED') from exc
            slots.extend((*group_parts, name) for _, name in sorted(entries, reverse=True))
    slots = list(dict.fromkeys(slots))
    if len(slots) > limit:
        raise DiscoveryBlocked('ENVIRONMENT_INVENTORY_LIMIT')
    candidates, incomplete = [], 0
    launcher = ('Scripts', 'python.exe') if windows else ('bin', 'python')
    for parts in slots:
        folder = _walk(root, parts)
        if folder is None:
            continue
        cfg = _walk(folder, ('pyvenv.cfg',), False)
        exe = _walk(folder, launcher, False)
        if cfg is None or exe is None:
            incomplete += 1
        elif exe not in candidates:
            candidates.append(exe)
    return Discovery(tuple(candidates), incomplete)
