"""Deterministic source and regression checks for the Core CLI and CI."""

from collections import Counter
import json
from pathlib import PurePosixPath
import subprocess
import sys
import unittest

from .context import INSTRUCTION_LIMIT, read_context
from .git_source import SourceError, git, resolve_commit


VALIDATOR = "Specification/Tools/validate_specification.py"


def python_files(root, commit):
    files = {}
    for record in git(root, "ls-tree", "-rlz", "--full-tree", commit).split("\0"):
        if not record:
            continue
        metadata, path = record.split("\t", 1)
        mode, _, object_id, size = metadata.split()
        if mode in {"100644", "100755"} and PurePosixPath(path).suffix.lower() in {".py", ".pyw"}:
            files[path] = (object_id, int(size))
    return files


def audit_python(root, base_ref, ref):
    base = resolve_commit(root, base_ref)
    candidate = resolve_commit(root, ref)
    before = python_files(root, base)
    after = python_files(root, candidate)
    added_objects = Counter(after[path][0] for path in after.keys() - before.keys())
    findings = []
    for path, (object_id, old_size) in sorted(before.items()):
        label = json.dumps(path, ensure_ascii=True)
        if path not in after:
            if added_objects[object_id]:
                added_objects[object_id] -= 1
            else:
                findings.append(f"REMOVED {label}")
        elif old_size >= 300 and after[path][1] * 2 < old_size:
            findings.append(f"SHRUNK {label} ({old_size} -> {after[path][1]} bytes)")

    status = "REVIEW" if findings else "PASS"
    summary = f"{status} {base}..{candidate} | Python files {len(before)} -> {len(after)}"
    return ("\n".join((summary, *findings)) + "\n", int(bool(findings)))


def check_context(root, context):
    commit, version, instructions, _ = context
    try:
        object_type = git(root, "cat-file", "-t", f"{commit}:{VALIDATOR}").strip()
    except SourceError as error:
        raise SourceError(f"The committed maintainer validator is unavailable at {VALIDATOR}.") from error
    if object_type != "blob":
        raise SourceError(f"The committed maintainer validator is not a file at {VALIDATOR}.")
    return f"PASS {commit} | AOS {version} | custom instructions {len(instructions)}/{INSTRUCTION_LIMIT} chars"


def require_checkout(root, commit):
    if resolve_commit(root, "HEAD") != commit or git(root, "status", "--porcelain").strip():
        raise SourceError("Verification requires a clean checkout of the candidate commit.")


def run_checks(root, baseline):
    print("Running Specification integration", flush=True)
    try:
        result = subprocess.run(
            [sys.executable, "-B", "Tools/validate_specification.py", "--integration", "--base-ref", baseline],
            cwd=root / "Specification",
            timeout=120,
        )
    except subprocess.TimeoutExpired as error:
        raise SourceError("Specification integration timed out.") from error
    if result.returncode:
        print(f"FAIL Specification integration (exit {result.returncode})", file=sys.stderr)
        return False
    for directory in ("Specification/Tests", "Tools/Tests"):
        print(f"Running {directory}", flush=True)
        tests = unittest.TestLoader().discover(str(root / directory))
        results = unittest.TextTestRunner().run(tests)
        if results.testsRun == 0 or results.skipped or not results.wasSuccessful():
            print(f"FAIL mandatory tests in {directory}", file=sys.stderr)
            return False
    return True


def verify_core(root, base_ref, ref):
    baseline = resolve_commit(root, base_ref)
    commit = resolve_commit(root, ref)
    require_checkout(root, commit)
    summary, status = audit_python(root, baseline, commit)
    print(summary, end="", flush=True)
    if status:
        return status
    print(check_context(root, read_context(root, commit)), flush=True)
    if not run_checks(root, baseline):
        return 1
    require_checkout(root, commit)
    print(f"PASS Agent Core verification {baseline}..{commit}")
    return 0
