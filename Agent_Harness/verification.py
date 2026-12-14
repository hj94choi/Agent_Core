"""Deterministic source and regression checks for the Core CLI and CI."""

from collections import defaultdict, deque
from difflib import SequenceMatcher
import json
import re
from pathlib import Path, PurePosixPath
import subprocess
import sys
import unittest

from .context import INSTRUCTION_LIMIT, SPECIFICATION, read_context
from .git_source import SourceError, git, git_bytes, resolve_commit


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


def reviewed_renames(root, before, after, moves):
    """Validate explicit one-to-one move review against exact committed content."""
    reviewed = {}
    destinations = set()
    for old, new in moves:
        if (old not in before or old in after or new not in after or new in before
                or old in reviewed or new in destinations):
            raise SourceError("Reviewed move must pair unique removed and added Python paths.")
        old_blob, old_size = before[old]
        new_blob, new_size = after[new]
        if old_blob == new_blob:
            raise SourceError("Byte-identical moves do not need explicit review.")
        if not old_size or max(old_size, new_size) > 262144 or new_size * 10 < old_size * 9:
            raise SourceError("Reviewed move exceeds comparison bounds or loses too much source.")
        # Match ordered, exact byte segments, including whitespace; do not normalize code.
        # This is a bounded loss check, not a substitute for reviewing the actual diff.
        pattern = rb"\w+|[^\w\s]|\s+"
        original = re.findall(pattern, git_bytes(root, "cat-file", "blob", old_blob))
        replacement = re.findall(pattern, git_bytes(root, "cat-file", "blob", new_blob))
        if max(len(original), len(replacement)) > 10000:
            raise SourceError("Reviewed move exceeds segment comparison bounds.")
        retained = sum(sum(map(len, original[i:i + n])) for i, _, n in
                       SequenceMatcher(None, original, replacement, autojunk=False).get_matching_blocks())
        if retained * 10 < old_size * 9:
            raise SourceError("Reviewed move retains less than 90% of original source bytes.")
        reviewed[old] = (new, f"REVIEWED_MOVE {json.dumps(old)} -> {json.dumps(new)} "
                              f"({old_blob} -> {new_blob}; retained {retained}/{old_size} bytes)")
        destinations.add(new)
    return reviewed


def audit_python(root, base_ref, ref, *, reviewed_moves=()):
    base = resolve_commit(root, base_ref)
    candidate = resolve_commit(root, ref)
    before = python_files(root, base)
    after = python_files(root, candidate)
    if reviewed_moves and (base_ref != base or ref != candidate):
        raise SourceError("Reviewed moves require exact baseline and candidate commit IDs.")
    reviewed = reviewed_renames(root, before, after, reviewed_moves)
    reviewed_destinations = {new for new, _ in reviewed.values()}
    added_paths = defaultdict(deque)
    for path in sorted(after.keys() - before.keys() - reviewed_destinations):
        added_paths[after[path][0]].append(path)
    findings = []
    notes = []
    for path, (object_id, old_size) in sorted(before.items()):
        label = json.dumps(path, ensure_ascii=True)
        if path not in after:
            if path in reviewed:
                notes.append(reviewed[path][1])
            elif added_paths.get(object_id):
                new = added_paths[object_id].popleft()
                notes.append(f"IDENTICAL_MOVE {label} -> {json.dumps(new)} ({object_id})")
            else:
                findings.append(f"REMOVED {label}")
        elif old_size >= 300 and after[path][1] * 2 < old_size:
            findings.append(f"SHRUNK {label} ({old_size} -> {after[path][1]} bytes)")

    status = "REVIEW" if findings else "PASS"
    summary = f"{status} {base}..{candidate} | Python files {len(before)} -> {len(after)} | Python source-loss check"
    return ("\n".join((summary, *notes, *findings)) + "\n", int(bool(findings)))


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
    for entry in git(root, "ls-files", "-v", "-z").split("\0"):
        if entry and (entry[0].islower() or entry[0] == "S"):
            raise SourceError(f"Verification refuses hidden index flags (assume-unchanged/skip-worktree): {entry[2:]}")


def check_checkout_paths(root, commit):
    """Check actual on-disk spelling of tracked paths, even on case-insensitive hosts."""
    entries = git(root, "ls-tree", "-r", "--name-only", "-z", "--full-tree", commit).split("\0")
    cache = {}
    for entry in filter(None, entries):
        current = Path(root)
        for component in PurePosixPath(entry).parts:
            if current not in cache:
                cache[current] = {item.name: item for item in current.iterdir()}
            names = cache[current]
            matches = sorted(name for name in names if name.casefold() == component.casefold())
            if matches != [component]:
                raise SourceError(f"Checkout path spelling mismatch at {entry}: expected {component!r}, found {matches!r}.")
            current = names[component]
            stat = current.lstat()
            if current.is_symlink() or getattr(stat, "st_file_attributes", 0) & 0x400:
                raise SourceError(f"Checkout path is a link or reparse point: {entry}.")
        if not current.is_file():
            raise SourceError(f"Checkout path is not a regular file: {entry}.")
    return f"PASS checkout path spelling {commit} | {sum(bool(p) for p in entries)} tracked paths"


def check_execution_inputs(root, commit):
    """Compare tracked executable inputs, allowing only normal CRLF checkout conversion."""
    inputs = {path: blob for path, (blob, _) in python_files(root, commit).items()}
    for record in git(root, "ls-tree", "-rz", commit, "--", SPECIFICATION,
                      "Specification/RETIRED_IDS.txt").split("\0"):
        if record:
            metadata, path = record.split("\t", 1)
            inputs[path] = metadata.split()[2]
    for path, blob in inputs.items():
        expected = git_bytes(root, "cat-file", "blob", blob)
        actual = (root / path).read_bytes()
        if actual != expected and actual.replace(b"\r\n", b"\n") != expected:
            raise SourceError(f"Verification input differs from committed source: {path}")
    return f"PASS committed execution inputs {commit} | {len(inputs)} files"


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
    success = True
    for directory in ("Specification/Tests", "Tools/Tests"):
        print(f"Running {directory}", flush=True)
        tests = unittest.TestLoader().discover(str(root / directory))
        results = unittest.TextTestRunner().run(tests)
        if results.testsRun == 0 or results.skipped or not results.wasSuccessful():
            print(f"FAIL mandatory tests in {directory}", file=sys.stderr)
            success = False
    return success


def verify_core(root, base_ref, ref, *, reviewed_moves=()):
    baseline = resolve_commit(root, base_ref)
    commit = resolve_commit(root, ref)
    require_checkout(root, commit)
    if reviewed_moves and (base_ref != baseline or ref != commit):
        raise SourceError("Reviewed moves require exact baseline and candidate commit IDs.")
    summary, status = audit_python(root, baseline, commit, reviewed_moves=reviewed_moves)
    print(summary, end="", flush=True)
    if status:
        return status
    print(check_checkout_paths(root, commit), flush=True)
    print(check_execution_inputs(root, commit), flush=True)
    print(check_context(root, read_context(root, commit)), flush=True)
    if not run_checks(root, baseline):
        return 1
    require_checkout(root, commit)
    check_checkout_paths(root, commit)
    check_execution_inputs(root, commit)
    print(f"PASS Agent Core verification {baseline}..{commit}")
    return 0


def verify_project_unittest(root, commit, selectors, expected_tests):
    """Run explicitly selected finite unit tests, not GUI/build or release acceptance.

    A clean exact checkout and an actual child receipt are required. This is not
    a sandbox or a proof against a malicious test suite; use reviewed local tests.
    """
    import secrets
    if (resolve_commit(root, commit) != commit or type(expected_tests) is not int
            or expected_tests < 1 or not isinstance(selectors, (list, tuple))
            or not selectors or len(selectors) > 128
            or any(not isinstance(name, str) or not re.fullmatch(
                r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*", name) for name in selectors)):
        raise SourceError("Unit verification requires an exact commit, named tests and positive expected count.")
    require_checkout(root, commit)
    check_checkout_paths(root, commit)
    check_execution_inputs(root, commit)
    token = secrets.token_hex(16)
    runner = """import json, sys, unittest, pathlib
receipt_stream = sys.stdout
sys.stdout = sys.stderr
token, expected, *selectors = sys.argv[1:]
sys.path.insert(0, str(pathlib.Path.cwd()))
suite = unittest.TestLoader().loadTestsFromNames(selectors)
def cases(group):
    for item in group:
        if isinstance(item, unittest.TestSuite):
            yield from cases(item)
        else:
            yield item
planned = [case.id() for case in cases(suite)]
if len(planned) != len(set(planned)):
    print("Overlapping unittest selectors", file=sys.stderr)
    raise SystemExit(2)
observed = []
class Result(unittest.TextTestResult):
    def startTest(self, case):
        observed.append(case.id())
        super().startTest(case)

result = unittest.TextTestRunner(stream=sys.stderr, verbosity=2, resultclass=Result).run(suite)
if sorted(observed) != sorted(planned):
    raise SystemExit(2)
receipt = dict(test_ids=observed, token=token, tests=result.testsRun, failures=len(result.failures),
               errors=len(result.errors), skips=len(result.skipped),
               expected_failures=len(result.expectedFailures),
               unexpected_successes=len(result.unexpectedSuccesses))
print(json.dumps(receipt), file=receipt_stream, flush=True)
raise SystemExit(0 if result.wasSuccessful() and result.testsRun == int(expected)
                 and not result.skipped and not result.expectedFailures else 1)
"""
    child = subprocess.run([sys.executable, "-I", "-B", "-c", runner, token,
                            str(expected_tests), *selectors], cwd=root,
                           stdout=subprocess.PIPE, text=True, encoding="utf-8",
                           errors="strict")
    require_checkout(root, commit)
    check_checkout_paths(root, commit)
    check_execution_inputs(root, commit)
    keys = {"tests", "failures", "errors", "skips", "expected_failures", "unexpected_successes"}
    try:
        receipt = json.loads(child.stdout)
        if (not isinstance(receipt, dict) or set(receipt) != keys | {"token", "test_ids"}
                or receipt["token"] != token
                or not isinstance(receipt["test_ids"], list)
                or any(not isinstance(x, str) or not x for x in receipt["test_ids"])
                or len(set(receipt["test_ids"])) != len(receipt["test_ids"])
                or len(receipt["test_ids"]) != receipt["tests"]
                or any(type(receipt[k]) is not int or receipt[k] < 0 for k in keys)):
            raise ValueError("Invalid child receipt")
    except (ValueError, TypeError):
        return {"status": "UNVERIFIED", "commit": commit, "exit": child.returncode,
                "expected_tests": expected_tests, "reason": "No matching child test receipt"}, 2
    passed = (child.returncode == 0 and receipt["tests"] == expected_tests
              and not any(receipt[k] for k in keys - {"tests"}))
    receipt.pop("token")
    return {"status": "PASS" if passed else "FAIL", "commit": commit,
            "exit": child.returncode, "expected_tests": expected_tests, **receipt}, int(not passed)
