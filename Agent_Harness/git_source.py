"""Read committed source without changing the checkout or remote refs."""

import os
import re


class SourceError(RuntimeError):
    """The requested source could not be established."""


def is_git_id(value):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{40}", value) is not None


def git_bytes(root, *args, stdin=None):
    import subprocess

    try:
        result = subprocess.run(
            ["git", "--no-replace-objects", "-C", str(root), *args],
            capture_output=True,
            input=stdin,
            check=True,
            timeout=10,
            env={**os.environ, "GIT_NO_LAZY_FETCH": "1"},
        )
        return result.stdout
    except (OSError, subprocess.SubprocessError) as error:
        raise SourceError(f"Git could not complete {args[0]} for the requested source.") from error


def blob_batch(root, ids):
    """One process for a bounded set of exact objects. Never split binary data by line."""
    if not ids or not all(is_git_id(oid) for oid in ids):
        raise SourceError("Expected exact Git object IDs.")
    data = git_bytes(root, "cat-file", "--batch", stdin=("\n".join(ids) + "\n").encode("ascii"))
    offset = 0
    for oid in ids:
        end = data.find(b"\n", offset)
        fields = data[offset:end].split()
        if (end < 0 or len(fields) != 3 or fields[:2] != [oid.encode("ascii"), b"blob"]
                or not fields[2].isdigit() or len(fields[2]) > 20):
            raise SourceError("Missing or invalid Git blob in batch.")
        start = end + 1
        offset = start + int(fields[2])
        if data[offset:offset + 1] != b"\n":
            raise SourceError("Incomplete Git blob in batch.")
        yield data[start:offset]
        offset += 1
    if offset != len(data):
        raise SourceError("Unexpected Git batch output.")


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


def check_change_scope(root, base, candidate, allowed_paths):
    """Compare exact committed paths; this does not prove behavior inside allowed files."""
    if not is_git_id(base) or not is_git_id(candidate):
        raise SourceError("Scope checks require exact baseline and candidate commit IDs.")
    if resolve_commit(root, base) != base or resolve_commit(root, candidate) != candidate:
        raise SourceError("Scope check could not establish the requested commits.")
    if not isinstance(allowed_paths, (list, tuple)) or not allowed_paths:
        raise SourceError("Scope checks require a nonempty list of exact allowed paths.")
    for path in allowed_paths:
        if (not isinstance(path, str) or "\\" in path or "\0" in path
                or any(part in {"", ".", ".."} for part in path.split("/"))):
            raise SourceError("Scope check requires literal repository-relative file paths.")
    allowed = set(allowed_paths)
    # Disable rename detection so deletion and destination are checked separately.
    # Do not let repository diff configuration hide changed submodule pointers.
    records = git(root, "diff-tree", "--no-commit-id", "-r", "--name-only", "-z",
                  "--no-renames", "--ignore-submodules=none", "--no-relative", base, candidate, "--")
    changed = tuple(sorted(filter(None, records.split("\0"))))
    return changed, tuple(path for path in changed if path not in allowed)
