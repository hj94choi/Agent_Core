"""Offline release checks for the Windows CPython Standard Library installer."""

from contextlib import ExitStack
import ctypes as c
from ctypes import wintypes as w
from hashlib import sha256
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
from uuid import UUID


# Prefixes of the read-only provider structures used by the Windows trust API.
class _File(c.Structure):
    _fields_ = [("size", w.DWORD), ("path", w.LPCWSTR), ("handle", w.HANDLE), ("subject", w.LPVOID)]


class _Trust(c.Structure):
    _fields_ = [
        ("size", w.DWORD), ("policy", w.LPVOID), ("sip", w.LPVOID),
        ("ui", w.DWORD), ("revocation", w.DWORD), ("choice", w.DWORD),
        ("file", c.POINTER(_File)), ("action", w.DWORD), ("state", w.HANDLE),
        ("url", w.LPCWSTR), ("flags", w.DWORD), ("context", w.DWORD), ("settings", w.LPVOID),
    ]


class _Signer(c.Structure):
    _fields_ = [("size", w.DWORD), ("time", w.FILETIME), ("count", w.DWORD)]


class _Context(c.Structure):
    _fields_ = [("encoding", w.DWORD), ("encoded", w.LPVOID), ("length", w.DWORD)]


class _Certificate(c.Structure):
    _fields_ = [("size", w.DWORD), ("context", c.POINTER(_Context))]


def _signer(path):
    """Read the actual verified signer, not independent file metadata."""
    trust = c.WinDLL("wintrust.dll", winmode=0x800)  # LOAD_LIBRARY_SEARCH_SYSTEM32
    crypt = c.WinDLL("crypt32.dll", winmode=0x800)
    verify = trust.WinVerifyTrust
    verify.argtypes = [w.HWND, w.LPVOID, c.POINTER(_Trust)]
    verify.restype = w.LONG
    provider = trust.WTHelperProvDataFromStateData
    provider.argtypes = [w.HANDLE]
    provider.restype = w.LPVOID
    signer = trust.WTHelperGetProvSignerFromChain
    signer.argtypes = [w.LPVOID, w.DWORD, w.BOOL, w.DWORD]
    signer.restype = c.POINTER(_Signer)
    cert = trust.WTHelperGetProvCertFromChain
    cert.argtypes = [c.POINTER(_Signer), w.DWORD]
    cert.restype = c.POINTER(_Certificate)
    name = crypt.CertGetNameStringW
    name.argtypes = [c.POINTER(_Context), w.DWORD, w.DWORD, w.LPCSTR, w.LPWSTR, w.DWORD]
    name.restype = w.DWORD

    policy = UUID("00aac56b-cd44-11d0-8cc2-00c04fc295ee").bytes_le
    file = _File(c.sizeof(_File), str(path))
    # No UI, verify file and retain provider state. Cache-only URL retrieval,
    # revocation through the chain excluding root, no MD2 or MD4.
    data = _Trust(c.sizeof(_Trust), None, None, 2, 0, 1, c.pointer(file), 1, None, None, 0x3080)
    try:
        if verify(-1, policy, c.byref(data)) != 0 or not data.state:
            raise ValueError("Untrusted Windows signature")
        chain = provider(data.state)
        signed = chain and signer(chain, 0, False, 0)
        if not signed or signed.contents.count < 2:
            raise ValueError("Missing verified signing chain")
        identities = []
        for i in range(signed.contents.count):
            record = cert(signed, i)
            if not record or not record.contents.context:
                raise ValueError("Missing signing certificate")
            ctx = record.contents.context
            org = c.create_unicode_buffer(256)
            if not name(ctx, 3, 0, b"2.5.4.10", org, len(org)):  # CERT_NAME_ATTR_TYPE, organization
                raise ValueError("Missing publisher identity")
            encoded = c.string_at(ctx.contents.encoded, ctx.contents.length)
            identities.append((org.value, sha256(encoded).hexdigest()))
        return identities
    finally:
        if data.state:
            data.action = 2  # WTD_STATEACTION_CLOSE
            verify(-1, policy, c.byref(data))


def _read_msi(package, release):
    """Read only. Never start an installation, apply transforms or follow external media."""
    msi = c.WinDLL("msi.dll", winmode=0x800)
    with ExitStack() as cleanup:
        def check(code):
            if code:
                raise ValueError(f"Windows Installer read failed ({code})")

        def handle(function, *args):
            result = w.UINT()
            check(function(*args, c.byref(result)))
            cleanup.callback(msi.MsiCloseHandle, result)
            return result

        db = handle(msi.MsiOpenDatabaseW, str(package), None)  # MSIDBOPEN_READONLY

        def row(sql):
            view = handle(msi.MsiDatabaseOpenViewW, db, sql)
            check(msi.MsiViewExecute(view, 0))
            record = handle(msi.MsiViewFetch, view)
            extra = w.UINT()
            code = msi.MsiViewFetch(view, c.byref(extra))
            if not code:
                msi.MsiCloseHandle(extra)
            if code != 259:  # ERROR_NO_MORE_ITEMS
                raise ValueError("Ambiguous installer contents")
            return record

        def field(sql):
            size = w.DWORD(256)
            text = c.create_unicode_buffer(size.value)
            check(msi.MsiRecordGetStringW(row(sql), 1, text, c.byref(size)))
            return text.value

        product = field("SELECT `Value` FROM `Property` WHERE `Property`='ProductName'")
        media = field("SELECT `Cabinet` FROM `Media`")
        if product != f"Python {release} Standard Library (64-bit)" or media != "#cab1.cab":
            raise ValueError("Unexpected Python release or external cabinet")
        stream = row("SELECT `Data` FROM `_Streams` WHERE `Name`='cab1.cab'")
        length = msi.MsiRecordDataSize(stream, 1)
        if not 0 < length <= 16 * 1024 * 1024:
            raise ValueError("Invalid cabinet length")
        buf = c.create_string_buffer(length)
        size = w.DWORD(length)
        check(msi.MsiRecordReadStream(stream, 1, buf, c.byref(size)))
        if size.value != length:
            raise ValueError("Short cabinet read")
        return buf.raw


def _publisher(file):
    chain = _signer(file)
    # Microsoft identity-verified code signing. Permit leaf renewal only
    # under the reviewed issuer and root, with an exact publisher identity.
    if (len(chain) != 4 or chain[0][0] != "Python Software Foundation"
            or chain[1][1] != "7ee1f718cae6b4d25d10115a367d84b7704e06bd6f8b498825fd42c852574be9"
            or chain[-1][1] != "5367f20c7ade0e2bca790915056d086b720c33c1fa2a2661acf787e3292e1270"):
        raise ValueError("Unexpected Python publisher or trust chain")
    return chain[0][1]


def _regular(path, limit):
    info = path.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
            or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
            or not 0 < info.st_size <= limit or path.resolve(strict=True) != path):
        raise ValueError("Invalid release file")
    with path.open("rb") as file:
        if not os.path.samestat(info, os.fstat(file.fileno())):
            raise ValueError("Changed release file")
        data = file.read(limit + 1)
    if len(data) != info.st_size:
        raise ValueError("Unstable release file")
    return data


def _local(path):
    path = Path(path)
    if (not path.is_absolute() or path.drive.startswith("\\")
            or path.resolve(strict=True) != path or not path.is_dir()):
        raise ValueError("Expected a resolved local directory")
    return path


def _installer(cache, version):
    major, minor, patch = version
    suffix = f"v{major}.{minor}.{patch * 1000 + 150}.0"
    guid = r"\{[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\}"
    pattern = re.compile(guid + re.escape(suffix), re.IGNORECASE | re.ASCII)
    matches = []
    for entry in _local(cache).iterdir():
        if pattern.fullmatch(entry.name):
            package = _local(entry) / "lib.msi"
            if package.is_file():
                matches.append(package)
    if len(matches) != 1:
        raise ValueError("Expected one cached Standard Library installer")
    return matches[0]


def _extract(work, package, release):
    cabinet = work / "library.cab"
    cabinet.write_bytes(_read_msi(package, release))
    system = c.create_unicode_buffer(1024)
    n = c.WinDLL("kernel32.dll", winmode=0x800).GetSystemDirectoryW(system, len(system))
    if not 0 < n < len(system):
        raise OSError("System directory unavailable")
    expand = _local(system.value) / "expand.exe"
    subprocess.run([expand, cabinet, "-F:unicodedata.pyd", work], check=True,
                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                   creationflags=subprocess.CREATE_NO_WINDOW, cwd=work, timeout=4)
    return work / "unicodedata.pyd"


def verified_unicode_digest(runner, *, cache_root):
    """Derive an ephemeral SHA-256 from an independently signed local release.

    The trusted host gates supported interpreter upgrades and supplies its
    private runner and fixed installer cache. No project input or persistent
    trust writes. Use the result with stage_unicode_extension before launch.
    """
    import sysconfig

    if (sys.platform != "win32" or sys.implementation.name != "cpython"
            or sys.version_info.releaselevel != "final" or sys.maxsize != 2**63 - 1
            or hasattr(sys, "gettotalrefcount") or sysconfig.get_platform() != "win-amd64"
            or sysconfig.get_config_var("Py_GIL_DISABLED")):
        raise ValueError("Expected a release build of Windows CPython x64")
    version = sys.version_info[:3]
    exe = Path(sys.executable).resolve(strict=True)
    if exe.name.lower() != "python.exe":
        raise ValueError("Unexpected interpreter")
    return _release_digest(runner, exe, _installer(cache_root, version), version)


def _release_digest(runner, exe, source, version):
    publisher = _publisher(exe)
    with tempfile.TemporaryDirectory(dir=_local(runner)) as tmp:
        work = Path(tmp)
        package = work / "lib.msi"
        snapshot = _regular(source, 16 * 1024 * 1024)
        with package.open("xb") as file:
            if file.write(snapshot) != len(snapshot):
                raise OSError("Short installer snapshot")
        if _publisher(package) != publisher:
            raise ValueError("Installer signer differs from interpreter")
        reference = _extract(work, package, ".".join(map(str, version)))
        if _regular(package, 16 * 1024 * 1024) != snapshot:
            raise ValueError("Installer changed during extraction")
        expected = _regular(reference, 4 * 1024 * 1024)
        if _publisher(reference) != publisher:
            raise ValueError("Extension signer differs from interpreter")
        if _regular(reference, 4 * 1024 * 1024) != expected:
            raise ValueError("Reference changed during verification")
        return sha256(expected).hexdigest()
