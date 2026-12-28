"""Stage the Unicode dependency of the feedback checks in a private Windows runner."""

from hashlib import sha256
import os
from pathlib import Path
import stat
import sys


def stage_unicode_extension(runner, *, expected_sha256):
    """Copy the reviewed CPython extension into a fresh host-owned runner.

    The host supplies the expected digest independently of the project and
    discards the entire temporary runner if preparation fails. No search path
    is added. The only source is the active interpreter's Windows DLLs folder.
    """
    runner = Path(runner)
    if not runner.is_absolute() or runner.resolve(strict=True) != runner or not runner.is_dir():
        raise ValueError("Expected a resolved private runner directory")

    source = Path(sys.executable).resolve(strict=True).parent / "DLLs" / "unicodedata.pyd"
    info = source.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
            or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
            or source.resolve(strict=True) != source):
        raise ValueError("Expected a regular interpreter extension")
    with source.open("rb") as stream:
        if not os.path.samestat(info, os.fstat(stream.fileno())):
            raise ValueError("Unicode extension changed during preparation")
        limit = 4 * 1024 * 1024
        data = stream.read(limit + 1)
    if not 0 < len(data) <= limit or sha256(data).hexdigest() != expected_sha256:
        raise ValueError("Unverified Unicode extension")

    target = runner / source.name
    with target.open("xb") as output:
        if output.write(data) != len(data):
            raise OSError("Incomplete Unicode extension")
    return target
