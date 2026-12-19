"""Deterministic source and regression checks for the Core CLI and CI."""

from collections import defaultdict, deque
from difflib import SequenceMatcher
import hashlib
import json
import re
import secrets
from pathlib import Path, PurePosixPath
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from .context import INSTRUCTION_LIMIT, SPECIFICATION, read_context
from .git_source import SourceError, blob_batch, git, git_bytes, resolve_commit
from .unittest_runner import cases, run_suite


VALIDATOR = "Specification/Tools/validate_specification.py"


def regular_files(root, commit):
    files = {}
    for record in git(root, "ls-tree", "-rlz", "--full-tree", commit).split("\0"):
        if not record:
            continue
        metadata, path = record.split("\t", 1)
        mode, _, object_id, size = metadata.split()
        if mode in {"100644", "100755"}:
            files[path] = (object_id, int(size))
    return files


def _kind(path):
    suffix = PurePosixPath(path).suffix.lower()
    return ".py" if suffix == ".pyw" else suffix


def python_files(root, commit):
    return {p: item for p, item in regular_files(root, commit).items() if _kind(p) == ".py"}


def shrunk(old, new):
    return (old > 0 and new == 0) or (old >= 300 and new * 2 < old)


def reviewed_renames(root, before, after, moves):
    """Validate explicit one-to-one move review against exact committed content."""
    reviewed = {}
    destinations = set()
    for old, new in moves:
        if (old not in before or old in after or new not in after or new in before
                or old in reviewed or new in destinations or _kind(old) != _kind(new)):
            raise SourceError("Reviewed move must pair unique removed and added Python paths or matching file types.")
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
    """Compatibility entry point for callers explicitly requesting Python only."""
    return audit_files(root, base_ref, ref, reviewed_moves=reviewed_moves, python_only=True)


def audit_files(root, base_ref, ref, *, reviewed_moves=(), python_only=False):
    base = resolve_commit(root, base_ref)
    candidate = resolve_commit(root, ref)
    inventory = python_files if python_only else regular_files
    before = inventory(root, base)
    after = inventory(root, candidate)
    if reviewed_moves and (base_ref != base or ref != candidate):
        raise SourceError("Reviewed moves require exact baseline and candidate commit IDs.")
    reviewed = reviewed_renames(root, before, after, reviewed_moves)
    reviewed_destinations = {new for new, _ in reviewed.values()}
    added_paths = defaultdict(deque)
    for path in sorted(after.keys() - before.keys() - reviewed_destinations):
        added_paths[_kind(path), after[path][0]].append(path)
    findings = []
    notes = []
    for path, (object_id, old_size) in sorted(before.items()):
        label = json.dumps(path, ensure_ascii=True)
        if path not in after:
            if path in reviewed:
                notes.append(reviewed[path][1])
            elif added_paths.get((_kind(path), object_id)):
                new = added_paths[_kind(path), object_id].popleft()
                notes.append(f"IDENTICAL_MOVE {label} -> {json.dumps(new)} ({object_id})")
            else:
                findings.append(f"REMOVED {label}")
        elif shrunk(old_size, after[path][1]):
            findings.append(f"SHRUNK {label} ({old_size} -> {after[path][1]} bytes)")

    status = "REVIEW" if findings else "PASS"
    label = "Python" if python_only else "Tracked regular"
    summary = f"{status} {base}..{candidate} | {label} files {len(before)} -> {len(after)} | {label} source-loss check"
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


def check_execution_inputs(root, commit, *, sources=None):
    """Compare tracked executable inputs, allowing only normal CRLF checkout conversion."""
    sources = python_files(root, commit) if sources is None else sources
    inputs = {path: blob for path, (blob, _) in sources.items()}
    for record in git(root, "ls-tree", "-rz", commit, "--", SPECIFICATION,
                      "Specification/RETIRED_IDS.txt").split("\0"):
        if record:
            metadata, path = record.split("\t", 1)
            inputs[path] = metadata.split()[2]
    remaining = list(inputs)
    while remaining:
        batch, size = [], 0
        while remaining and len(batch) < 128 and size < 4 * 1024 * 1024:
            path = remaining.pop()
            batch.append(path)
            size += sources.get(path, (None, 0))[1]
        blobs = blob_batch(root, [inputs[p] for p in batch])
        for path, expected in zip(batch, blobs, strict=True):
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
        _, code = run_suite(tests, [test.id() for test in cases(tests)])
        if code:
            print(f"FAIL mandatory tests in {directory}", file=sys.stderr)
            success = False
    return success


def verify_core(root, base_ref, ref, *, reviewed_moves=()):
    baseline = resolve_commit(root, base_ref)
    commit = resolve_commit(root, ref)
    require_checkout(root, commit)
    if reviewed_moves and (base_ref != baseline or ref != commit):
        raise SourceError("Reviewed moves require exact baseline and candidate commit IDs.")
    summary, status = audit_files(root, baseline, commit, reviewed_moves=reviewed_moves)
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


def _unique_fields(pairs):
    record = dict(pairs)
    if len(record) != len(pairs):
        raise ValueError("Duplicate receipt field")
    return record


_COUNTERS = {"FAIL": "failures", "ERROR": "errors", "SKIP": "skips",
             "EXPECTED_FAILURE": "expected_failures", "UNEXPECTED_SUCCESS": "unexpected_successes"}


def _names(values):
    return (isinstance(values, (list, tuple)) and all(
        isinstance(name, str) and re.fullmatch(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*", name)
        for name in values))


def _valid_report(report, expected, required):
    ids, outcomes = report.get("test_ids"), report.get("outcomes")
    if (not isinstance(ids, list) or not _names(ids) or len(set(ids)) != len(ids)
            or not isinstance(outcomes, dict) or len(outcomes) != expected
            or not _names(list(outcomes)) or not set(required).issubset(outcomes)
            or report.get("stage") not in ("tests", "fixture")
            or type(report.get("tests")) is not int or len(ids) != report["tests"]
            or {name for name, value in outcomes.items() if value != "NOT_RUN"} != set(ids)):
        return False
    values = list(outcomes.values())
    if not all(isinstance(v, str) and (v in _COUNTERS or v in ("PASS", "NOT_RUN", "UNVERIFIED"))
               for v in values):
        return False
    # Multiple failing subtests can contribute to the same test ID.
    for label, key in _COUNTERS.items():
        if type(report.get(key)) is not int or report[key] < values.count(label):
            return False
    return True


ROLE_NAMES = ("function", "future", "performance", "design")


def read_role_review(path, digest, base, commit, changed, required):
    """Bind an independently pinned review to the audited change before test imports."""
    if not path.is_file():
        raise SourceError("Expected a regular role review file.")
    with path.open("rb") as source:
        data = source.read(1_048_577)
    if len(data) > 1_048_576 or hashlib.sha256(data).hexdigest() != digest:
        raise SourceError("Role review exceeds 1 MiB or differs from the pinned SHA-256.")
    try:
        plan = json.loads(data.decode("utf-8-sig"), object_pairs_hook=_unique_fields)
    except (ValueError, RecursionError) as error:
        raise SourceError("Expected one role review JSON object.") from error
    if (not isinstance(plan, dict) or set(plan) != {"base", "commit", "changed_paths", "goal", "findings"}
            or plan["base"] != base or plan["commit"] != commit or not changed
            or plan["changed_paths"] != list(changed)
            or not isinstance(plan["goal"], str) or not plan["goal"].strip()
            or not isinstance(plan["findings"], list)):
        raise SourceError("Expected a role review for the exact goal, commits and changed paths.")

    fields = {"id", "role", "reviewed_by", "mandatory", "conflict_open", "decision", "rationale", "proof"}
    available = set(required)
    seen, used, findings = set(), set(), []
    for index, row in enumerate(plan["findings"], 1):
        if (not isinstance(row, dict) or set(row) != fields
                or not isinstance(row["id"], str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", row["id"])
                or row["id"] in seen or row["role"] not in ROLE_NAMES
                or row["reviewed_by"] not in ROLE_NAMES or row["role"] == row["reviewed_by"]
                or row["conflict_open"] is not False or type(row["mandatory"]) is not bool
                or row["decision"] not in ("accepted", "rejected", "deferred")
                or row["mandatory"] and row["decision"] != "accepted"
                or not isinstance(row["rationale"], str) or not row["rationale"].strip()):
            raise SourceError(f"Invalid or unresolved cross-role finding at position {index}.")
        proof = row["proof"]
        if (not _names(proof) or bool(proof) != (row["decision"] == "accepted")
                or len(set(proof)) != len(proof) or used.intersection(proof)
                or not available.issuperset(proof)):
            raise SourceError(f"Expected distinct, explicitly required unit IDs for finding {index}.")
        seen.add(row["id"])
        used.update(proof)
        findings.append({key: row[key] for key in ("id", "role", "reviewed_by", "decision", "proof")})
    if (not used or {f["role"] for f in findings} != set(ROLE_NAMES)
            or {f["reviewed_by"] for f in findings} != set(ROLE_NAMES)):
        raise SourceError("All four roles must contribute and review, with at least one tested finding.")
    return {"sha256": digest, "findings": findings, "provenance": "UNVERIFIED"}


def baseline_outcomes(path, base):
    """Read one reviewed audit receipt. It may add obligations, never satisfy them."""
    prior, digest = baseline_receipt(path)
    return checked_outcomes(prior, base), digest


def baseline_receipt(path):
    with path.open("rb") as source:
        data = source.read(1_048_577)
    if len(data) > 1_048_576:
        raise SourceError("Baseline receipt exceeds 1 MiB.")
    try:
        prior = json.loads(data.decode("utf-8-sig"), object_pairs_hook=_unique_fields)
    except (ValueError, RecursionError) as error:
        raise SourceError("Expected one baseline JSON receipt.") from error
    return prior, hashlib.sha256(data).hexdigest()


def checked_outcomes(prior, base):
    """Validate a complete scoped result before comparison or goal review."""
    if (not isinstance(prior, dict) or prior.get("check") != "scoped_unittest"
            or prior.get("commit") != base or prior.get("completion") != "NOT_RUN"
            or prior.get("stage") != "tests" or prior.get("status") not in ("PASS", "FAIL")
            or type(prior.get("exit")) is not int or type(prior.get("expected_tests")) is not int):
        raise SourceError("Expected a scoped test receipt for the reviewed baseline.")
    outcomes = prior.get("outcomes")
    required = prior.get("required_tests")
    if (not _names(required) or len(set(required)) != len(required)
            or not outcomes or not _valid_report(prior, prior["expected_tests"], required)
            or any(v in ("UNVERIFIED", "NOT_RUN") for v in outcomes.values())):
        raise SourceError("Baseline test inventory is incomplete.")
    passed = all(value == "PASS" for value in outcomes.values())
    if (passed == any(prior[k] for k in _COUNTERS.values())
            or (prior["status"], prior["exit"]) != (("PASS", 0) if passed else ("FAIL", 1))):
        raise SourceError("Baseline outcomes disagree with the reported result.")
    return outcomes


def compare_outcomes(before, receipt):
    """Report lost coverage separately from observed changes in test results."""
    if "outcomes" not in receipt or receipt["status"] == "UNVERIFIED":
        return {"missing": receipt["missing"]} if receipt.get("missing") else {}
    after = receipt["outcomes"]
    return {
        "added": sorted(after.keys() - before.keys()),
        "regressed": sorted(k for k, v in before.items()
                            if v == "PASS" and after[k] in ("FAIL", "ERROR")),
        "recovered": sorted(k for k, v in before.items()
                            if v in ("FAIL", "ERROR") and after[k] == "PASS"),
        "still_failing": sorted(k for k, v in before.items()
                                if v in ("FAIL", "ERROR") and after[k] in ("FAIL", "ERROR")),
        "unconfirmed": sorted(k for k, v in after.items() if v not in ("PASS", "FAIL", "ERROR")),
    }


def project_receipt(child, request, commit):
    """Check the isolated runner's output against the independent request."""
    expected = request["expected"]
    required = request["required"]
    summary = dict(commit=commit, exit=child.returncode, expected_tests=expected,
                   required_tests=list(required))

    def invalid():
        result = dict(summary, status="UNVERIFIED", reason="No matching child test receipt")
        if child.returncode:
            result.update(stage="child", exit_hex=f"0x{child.returncode & 0xffffffff:08X}")
        return result, 2

    try:
        receipt = json.loads(child.stdout, object_pairs_hook=_unique_fields)
    except (ValueError, RecursionError):
        return invalid()
    if not isinstance(receipt, dict) or receipt.pop("token", None) != request["token"]:
        return invalid()
    code = child.returncode
    if "reason" in receipt:
        if (set(receipt) == {"reason"} and code == 2
                and receipt["reason"] in ("discovery", "overlap", "untracked_test", "inconsistent_events")):
            if receipt["reason"] == "inconsistent_events":
                return dict(summary, **receipt, status="UNVERIFIED", stage="tests"), 2
            return dict(summary, **receipt, status="UNVERIFIED", tests=0, stage="selection"), 2
        if set(receipt) != {"reason", "missing", "discovered"} or code != 1:
            return invalid()
        missing, count = receipt["missing"], receipt["discovered"]
        if (type(count) is not int or count < 0 or not isinstance(missing, list)
                or any(name not in required for name in missing)
                or receipt["reason"] != ("missing_required" if missing else "count")
                or not missing and count == expected):
            return invalid()
        return dict(summary, **receipt, status="FAIL", tests=0, stage="selection"), 1

    if (set(receipt) != set(_COUNTERS.values()) | {"tests", "test_ids", "outcomes", "stage"}
            or not _valid_report(receipt, expected, required)):
        return invalid()
    problems = any(receipt[k] for k in _COUNTERS.values())
    if code == 1 and problems:
        return dict(summary, **receipt, status="FAIL"), 1
    complete = (not problems and receipt["stage"] == "tests" and receipt["tests"] == expected
                and all(value == "PASS" for value in receipt["outcomes"].values()))
    if code != 0 or not complete:
        # A child can write a complete report and then fail during shutdown.
        # Its provisional successes must not become proof for individual findings.
        receipt["outcomes"] = {name: "UNVERIFIED" if value == "PASS" else value
                               for name, value in receipt["outcomes"].items()}
        if code != 0:
            receipt["exit_hex"] = f"0x{code & 0xffffffff:08X}"
        if complete:
            receipt["stage"] = "process_exit"
        reason = "nonzero_after_receipt" if complete else "incomplete_outcomes"
        return dict(summary, **receipt, status="UNVERIFIED", reason=reason), 2
    return dict(summary, **receipt, status="PASS"), 0


def verify_project_unittest(root, commit, selectors, expected_tests, *, required_tests=()):
    """Run reviewed, finite project tests. Imports execute code before selection."""
    if (resolve_commit(root, commit) != commit or type(expected_tests) is not int
            or expected_tests < 1 or not selectors or not _names(selectors) or len(selectors) > 128
            or not _names(required_tests) or len(set(required_tests)) != len(required_tests)):
        raise SourceError("Unit verification requires an exact commit, valid test IDs and a positive count.")
    require_checkout(root, commit)
    check_checkout_paths(root, commit)
    sources = python_files(root, commit)
    check_execution_inputs(root, commit, sources=sources)
    request = dict(token=secrets.token_hex(16), selectors=selectors, expected=expected_tests,
                   required=required_tests, sources=list(sources))
    runner = Path(__file__).resolve().with_name("unittest_runner.py")
    # -B suppresses writes but can still load stale ignored bytecode.
    with TemporaryDirectory() as cache:
        child = subprocess.run(
            [sys.executable, "-I", "-B", "-X", f"pycache_prefix={cache}", str(runner)],
            cwd=root, input=json.dumps(request).encode("ascii"), stdout=subprocess.PIPE)
    require_checkout(root, commit)
    check_checkout_paths(root, commit)
    check_execution_inputs(root, commit)
    return project_receipt(child, request, commit)
