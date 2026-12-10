"""Read committed source without changing the checkout or remote refs."""

import os
import re
import subprocess


class SourceError(RuntimeError):
    """The requested source could not be established."""


def is_git_id(value):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{40}", value) is not None


def git_bytes(root, *args):
    try:
        result = subprocess.run(
            ["git", "--no-replace-objects", "-C", str(root), *args],
            capture_output=True,
            check=True,
            timeout=10,
            env={**os.environ, "GIT_NO_LAZY_FETCH": "1"},
        )
        return result.stdout
    except (OSError, subprocess.SubprocessError) as error:
        raise SourceError(f"Git could not complete {args[0]} for the requested source.") from error


def git(root, *args):
    try:
        return git_bytes(root, *args).decode("utf-8", errors="strict")
    except UnicodeError as error:
        raise SourceError(f"Git could not complete {args[0]} for the requested source.") from error


def resolve_commit(root, ref):
    commit = git(root, "rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}").strip()
    if not is_git_id(commit):
        raise SourceError("Expected a full GitHub commit ID.")
    return commit
