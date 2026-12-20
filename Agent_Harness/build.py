"""Opt-in for trusted, dedicated build checkouts. Never install or run a package."""

import hashlib
import json
from pathlib import Path
import re
import subprocess
from urllib.parse import urlsplit

from .git_source import SourceError, git, is_git_id, resolve_commit
from .verification import require_checkout


def _run(directory, *args):
    try:
        subprocess.run(["git", "--no-replace-objects", "-C", str(directory), *args],
                       check=True, stdin=subprocess.DEVNULL, capture_output=True, timeout=120)
    except (OSError, subprocess.SubprocessError) as error:
        raise SourceError(f"Build checkout {args[0]} failed. Inspect the stage before retry.") from error


def _inspect(root, remote, branch, commit):
    if (root.is_symlink() or not (root / ".git").is_dir() or (root / ".git").is_symlink()
            or any(getattr(p.lstat(), "st_file_attributes", 0) & 0x400 for p in (root, root / ".git"))
            or git(root, "rev-parse", "--show-toplevel").rstrip("\n") != root.resolve().as_posix()
            or git(root, "remote", "get-url", "--all", "origin").rstrip("\n") != remote
            or git(root, "symbolic-ref", "HEAD").strip() != "refs/heads/" + branch):
        raise SourceError("Use the original dedicated build checkout and verified origin.")
    require_checkout(root, commit)
    if git(root, "ls-files", "--others", "-z"):
        raise SourceError("Preserve untracked and ignored files outside the build stage.")


def sync_stage(root, remote, branch, target, *, previous=None, tip_only=False):
    """Clone a trusted branch or advance a clean, exclusive stage to a known tip.

    The caller verifies authority, repository identity and the current target independently.
    Use only with trusted Git settings and no submodules, LFS or version-from-tag needs.
    """
    root = Path(root).absolute()
    if (not is_git_id(target) or (previous is not None and not is_git_id(previous))
            or not isinstance(branch, str) or not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_./-]*", branch)
            or not isinstance(remote, str) or not remote.startswith(("file:///", "https://"))
            or any(ord(c) < 33 for c in remote) or type(tip_only) is not bool):
        raise SourceError("Expected a trusted remote, branch and exact revision.")
    try:
        url = urlsplit(remote)
        if (url.username is not None or url.query or url.fragment or "\\" in remote
                or (url.scheme == "https" and not url.hostname)):
            raise ValueError
    except ValueError as error:
        raise SourceError("Use an approved credential-free origin.") from error
    _run(root.parent, "check-ref-format", "refs/heads/" + branch)
    if previous is None:
        root.mkdir(mode=0o700)
        options = ["--depth=1"] if tip_only else []
        _run(root.parent, "clone", "--single-branch", "--no-tags", "--no-checkout",
             "--no-hardlinks", *options, "--branch", branch, "--", remote, str(root.absolute()))
        if resolve_commit(root, "HEAD") != target:
            raise SourceError("Branch moved before initial checkout.")
        _run(root, "checkout", "--no-recurse-submodules", branch, "--")
        result = "CLONED"
    else:
        _inspect(root, remote, branch, previous)
        if previous == target:
            return "UNCHANGED"
        _run(root, "fetch", "--no-tags", "--no-recurse-submodules", "origin", "refs/heads/" + branch)
        if resolve_commit(root, "FETCH_HEAD") != target:
            raise SourceError("Fetched tip differs from reviewed target.")
        _inspect(root, remote, branch, previous)
        _run(root, "merge-base", "--is-ancestor", previous, target)
        _run(root, "merge", "--ff-only", "--no-edit", "--no-autostash", target)
        result = "UPDATED"
    _inspect(root, remote, branch, target)
    return result


def package_key(root, commit, *, toolchain, dependencies, settings, environment):
    """Project supplies complete, reviewed fingerprints including architecture and external inputs."""
    if not is_git_id(commit) or not all(isinstance(v, str) and v.strip() for v in
                                       (toolchain, dependencies, settings, environment)):
        raise SourceError("Incomplete packaging fingerprint.")
    require_checkout(root, commit)
    if git(root, "ls-files", "--others", "-z"):
        raise SourceError("Use a clean, isolated package source.")
    inputs = ["package-v1", commit, toolchain, dependencies, settings, environment]
    return hashlib.sha256(json.dumps(inputs).encode()).hexdigest()


def reusable_package(path, key, *, verified_key, verified_sha256):
    """Compare a single output with a trusted successful build receipt. A miss requires rebuilding."""
    if (not isinstance(key, str) or not re.fullmatch("[a-f0-9]{64}", key) or key != verified_key
            or not isinstance(verified_sha256, str) or not re.fullmatch("[a-f0-9]{64}", verified_sha256)):
        return False
    path = Path(path)
    try:
        if path.is_symlink() or not path.is_file() or not path.stat().st_size:
            return False
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
        return digest.hexdigest() == verified_sha256
    except OSError:
        return False
