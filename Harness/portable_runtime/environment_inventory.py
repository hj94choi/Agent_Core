"""Read-only inventory and exact artifact checks on approved local roots.

Version observations are not package-file integrity or an execution grant.
Expected pins/hashes must come from independent project-native lock evidence.
No dependency solving, installation, network, or interpreter discovery here.
"""
import hashlib
import json
import os
from importlib import metadata
from pathlib import Path
import re
import stat
import sys
import sysconfig


class InventoryBlocked(ValueError):
    pass


def _name(value):
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9](?:[A-Za-z0-9_.-]{0,126}[A-Za-z0-9])?', value):
        raise InventoryBlocked('INVALID_PACKAGE_NAME')
    return re.sub(r'[-_.]+', '-', value).lower()


def _rows(rows):
    if type(rows) not in (tuple, list) or len(rows) > 4096:
        raise InventoryBlocked('INVALID_INVENTORY_ROWS')
    result = {}
    for row in rows:
        if type(row) not in (tuple, list) or len(row) != 2:
            raise InventoryBlocked('INVALID_INVENTORY_ROWS')
        name, version = row
        key = _name(name)
        if key in result or not isinstance(version, str) or not re.fullmatch(r'[A-Za-z0-9.!+_-]{1,128}', version):
            raise InventoryBlocked('INVALID_OR_DUPLICATE_PACKAGE')
        result[key] = version
    return result


def compare_pins(expected, observed):
    """Compare exact native-adapter version strings; no implicit pin generation."""
    wanted, actual = _rows(expected), _rows(observed)
    if wanted != actual:
        raise InventoryBlocked('INSTALLED_INVENTORY_MISMATCH')
    return hashlib.sha256(json.dumps(sorted(actual.items()), separators=(',', ':'), ensure_ascii=True).encode('ascii')).hexdigest()


def _plain(path, directory=False):
    st = path.lstat()
    if (not (stat.S_ISDIR if directory else stat.S_ISREG)(st.st_mode)
            or getattr(st, 'st_file_attributes', 0) & getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0)
            or path.resolve(strict=True) != path):
        raise InventoryBlocked('UNSAFE_INVENTORY_PATH')
    return st


def installed_pins(roots, *, limit=4096):
    """Read explicit local site-package roots; no package imports or implicit search."""
    if type(limit) is not int or not 1 <= limit <= 4096 or type(roots) not in (tuple, list) or not 1 <= len(roots) <= 2:
        raise InventoryBlocked('INVALID_INVENTORY_SCOPE')
    rows, count = [], 0
    try:
        for root in dict.fromkeys(Path(p) for p in roots):
            _plain(root, True)
            for path in root.iterdir():
                count += 1
                if count > limit:
                    raise InventoryBlocked('INVENTORY_LIMIT')
                if path.name.lower().endswith(('.egg-info', '.egg', '.egg-link')):
                    raise InventoryBlocked('LEGACY_METADATA_UNSUPPORTED')
                if not path.name.lower().endswith('.dist-info'):
                    continue
                _plain(path, True)
                meta = path / 'METADATA'
                if _plain(meta).st_size > 1024 * 1024:
                    raise InventoryBlocked('METADATA_LIMIT')
                # Explicit path, not importlib.metadata's environment-wide discovery.
                msg = metadata.PathDistribution(path).metadata
                names, versions = msg.get_all('Name', []), msg.get_all('Version', [])
                if len(names) != 1 or len(versions) != 1:
                    raise InventoryBlocked('INVALID_PACKAGE_METADATA')
                rows.append((names[0], versions[0]))
        return tuple(sorted(_rows(rows).items()))
    except (OSError, RuntimeError, UnicodeError) as exc:
        raise InventoryBlocked('INVENTORY_UNVERIFIED') from exc


def current_venv_pins():
    """Call only inside an already trusted, running interpreter; not a sandbox."""
    if sys.prefix == sys.base_prefix:
        raise InventoryBlocked('ISOLATED_VENV_REQUIRED')
    root = Path(sys.prefix)
    try:
        _plain(root, True)
        cfg = root / 'pyvenv.cfg'
        if _plain(cfg).st_size > 16384:
            raise InventoryBlocked('VENV_CONFIG_LIMIT')
        flags = [v.strip().lower() for line in cfg.read_text(encoding='utf-8').splitlines()
                 for k, sep, v in [line.partition('=')] if sep and k.strip().lower() == 'include-system-site-packages']
        if flags != ['false']:
            raise InventoryBlocked('SYSTEM_SITE_PACKAGES_NOT_EXCLUDED')
        roots = tuple(dict.fromkeys(Path(sysconfig.get_path(k)) for k in ('purelib', 'platlib')))
        if any(not p.is_relative_to(root) for p in roots):
            raise InventoryBlocked('SITE_PACKAGES_OUTSIDE_VENV')
        return installed_pins(roots)
    except (OSError, RuntimeError, UnicodeError) as exc:
        raise InventoryBlocked('VENV_INVENTORY_UNVERIFIED') from exc


def verify_artifact(root, filename, expected_sha256, *, max_bytes=256*1024*1024):
    """Verify one independently pinned cache object; no claim of wheel compatibility.

    Approved quiescent roots only. Stat checks detect common drift, not atomic
    exclusion against concurrent untrusted writers. Revalidate before actual use.
    """
    if (not isinstance(filename, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,199}', filename)
            or filename.endswith('.') or re.fullmatch(r'(?:CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9])(?:\..*)?', filename, re.I)
            or not isinstance(expected_sha256, str) or not re.fullmatch(r'[0-9a-f]{64}', expected_sha256)
            or type(max_bytes) is not int or not 1 <= max_bytes <= 256*1024*1024):
        raise InventoryBlocked('INVALID_ARTIFACT_CONTRACT')
    try:
        root = Path(root)
        _plain(root, True)
        path = root / filename
        before = _plain(path)
        h, count = hashlib.sha256(), 0
        if before.st_size > max_bytes:
            raise InventoryBlocked('ARTIFACT_SIZE_LIMIT')
        def identity(info):
            # Windows path and handle stat can report different ctime values.
            stamp = getattr(info, 'st_birthtime_ns', None) if os.name == 'nt' else info.st_ctime_ns
            return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, stamp

        def unchanged(first, last):
            # Compare ctime only between samples from the same stat API.
            return identity(first) == identity(last) and first.st_ctime_ns == last.st_ctime_ns

        with path.open('rb') as stream:
            opened = os.fstat(stream.fileno())
            if identity(opened) != identity(before):
                raise InventoryBlocked('ARTIFACT_CHANGED')
            for block in iter(lambda: stream.read(65536), b''):
                count += len(block)
                if count > max_bytes:
                    raise InventoryBlocked('ARTIFACT_SIZE_LIMIT')
                h.update(block)
            if not unchanged(opened, os.fstat(stream.fileno())):
                raise InventoryBlocked('ARTIFACT_CHANGED')
        after = _plain(path)
        if not unchanged(before, after) or count != before.st_size:
            raise InventoryBlocked('ARTIFACT_CHANGED')
        if h.hexdigest() != expected_sha256:
            raise InventoryBlocked('ARTIFACT_HASH_MISMATCH')
        return h.hexdigest()
    except FileNotFoundError as exc:
        raise InventoryBlocked('OFFLINE_ARTIFACT_MISSING') from exc
    except (OSError, RuntimeError) as exc:
        raise InventoryBlocked('ARTIFACT_UNVERIFIED') from exc


def verify_offline_artifacts(root, expected_pins, artifacts, *, compatible):
    """Preflight a complete native-lock projection, without installing anything.

    The trusted caller supplies independently established target-specific pins
    (including all needed transitive dependencies), and selected wheel records
    (name, version, filename, SHA-256, maximum bytes). The native compatibility
    predicate must assess the filename for the exact eligible target runtime;
    neither filenames nor caller-provided pins establish that trust here.
    Only listed files are checked; never use an unrestricted directory search
    for subsequent installation. Recheck under the existing host authority.
    """
    wanted = _rows(expected_pins)
    if (type(artifacts) not in (tuple, list) or len(artifacts) > 128
            or not callable(compatible)):
        raise InventoryBlocked('INVALID_OFFLINE_CONTRACT')
    rows, files, seen, total = [], [], set(), 0
    for row in artifacts:
        if type(row) not in (tuple, list) or len(row) != 5:
            raise InventoryBlocked('INVALID_OFFLINE_ARTIFACT')
        name, version, filename, digest, maximum = row
        if (not isinstance(filename, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,195}\.whl', filename)
                or re.fullmatch(r'(?:CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9])(?:\..*)?', filename, re.I)
                or filename.casefold() in seen
                or not isinstance(digest, str) or not re.fullmatch(r'[0-9a-f]{64}', digest)
                or type(maximum) is not int or not 1 <= maximum <= 256*1024*1024):
            raise InventoryBlocked('INVALID_OFFLINE_ARTIFACT')
        total += maximum
        if total > 2*1024*1024*1024:
            raise InventoryBlocked('OFFLINE_ARTIFACT_BUDGET')
        seen.add(filename.casefold())
        rows.append((name, version))
        files.append((filename, digest, maximum))
    # Require exact normalized package coverage before reading any cache data.
    inventory = compare_pins(tuple(wanted.items()), rows)
    for name, version, filename, _, _ in artifacts:
        try:
            eligible = compatible(_name(name), version, filename)
        except (ValueError, TypeError, RuntimeError, OSError) as exc:
            raise InventoryBlocked('WHEEL_COMPATIBILITY_UNVERIFIED') from exc
        if type(eligible) is not bool:
            raise InventoryBlocked('WHEEL_COMPATIBILITY_UNVERIFIED')
        if not eligible:
            raise InventoryBlocked('WHEEL_INCOMPATIBLE')
    for filename, digest, maximum in files:
        verify_artifact(root, filename, digest, max_bytes=maximum)
    return dict(status='CACHE_MATCHES_EXPECTATIONS', inventory_sha256=inventory,
                artifacts=tuple(sorted(files)), execution='NOT_RUN', authority='UNVERIFIED')
