"""Export chat guidance, audit Python changes, and verify Agent Core."""

import argparse
from collections import Counter
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1]
GUIDE = "CHATGPT.md"
SPECIFICATION = "Specification/SPECIFICATION.md"
VALIDATOR = "Specification/tools/validate_protocol.py"
SPECIFICATION_URL = f"https://github.com/hj94choi/Agent_Core/blob/main/{SPECIFICATION}"
INSTRUCTION_LIMIT = 1500


class ContextError(RuntimeError):
    """A source could not be read or did not satisfy the export contract."""


def git(root, *args):
    try:
        result = subprocess.run(
            ["git", "--no-replace-objects", "-C", str(root), *args],
            capture_output=True,
            check=True,
            timeout=10,
            env={**os.environ, "GIT_NO_LAZY_FETCH": "1"},
        )
    except (OSError, subprocess.SubprocessError) as error:
        raise ContextError(f"Git could not complete {args[0]} for the requested source.") from error
    return result.stdout.decode("utf-8", errors="strict")


def resolve_commit(root, ref):
    commit = git(root, "rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}").strip()
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ContextError("Expected a full GitHub commit ID.")
    return commit


def read_context(root, ref):
    commit = resolve_commit(root, ref)
    guide = git(root, "show", f"{commit}:{GUIDE}")
    specification = git(root, "show", f"{commit}:{SPECIFICATION}")
    blocks = re.findall(r"^```text\n(.*?)^```[ \t]*$", guide, flags=re.MULTILINE | re.DOTALL)
    if len(blocks) != 1:
        raise ContextError("The chat guide must contain exactly one text instruction block.")
    instructions = blocks[0].strip()
    if len(instructions) > INSTRUCTION_LIMIT or SPECIFICATION_URL not in instructions.split():
        raise ContextError("The instructions must fit 1,500 characters and include the canonical URL.")
    versions = re.findall(r"^\*\*Version:\*\* (\d+\.\d+\.\d+)$", specification, flags=re.MULTILINE)
    if len(versions) != 1:
        raise ContextError("The committed specification must declare one version.")
    return commit, versions[0], instructions, specification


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
    except ContextError as error:
        raise ContextError(f"The committed maintainer validator is unavailable at {VALIDATOR}.") from error
    if object_type != "blob":
        raise ContextError(f"The committed maintainer validator is not a file at {VALIDATOR}.")
    return f"PASS {commit} | AOS {version} | custom instructions {len(instructions)}/{INSTRUCTION_LIMIT} chars"


def require_checkout(root, commit):
    if resolve_commit(root, "HEAD") != commit or git(root, "status", "--porcelain").strip():
        raise ContextError("Verification requires a clean checkout of the candidate commit.")


def run_checks(root, baseline):
    print("Running Specification integration", flush=True)
    try:
        result = subprocess.run(
            [sys.executable, "-B", "tools/validate_protocol.py", "--integration", "--base-ref", baseline],
            cwd=root / "Specification",
            timeout=120,
        )
    except subprocess.TimeoutExpired as error:
        raise ContextError("Specification integration timed out.") from error
    if result.returncode:
        print(f"FAIL Specification integration (exit {result.returncode})", file=sys.stderr)
        return False
    for directory in ("Specification/tests", "tools/tests"):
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


def main(argv=None, *, root=ROOT):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("instructions", "snapshot", "check", "audit", "verify"))
    parser.add_argument("--ref", default="HEAD", help="Local Git ref or commit to read (default: HEAD)")
    parser.add_argument("--base-ref", help="Reviewed comparison baseline for audit or verify")
    parser.add_argument("--repo", type=Path, help="Audit a different local Git repository")
    parser.add_argument("--output", type=Path, help="Write to a new file instead of stdout")
    args = parser.parse_args(argv)
    if args.mode not in {"instructions", "snapshot"} and args.output:
        parser.error("--output is only for instructions and snapshot")
    if (args.mode in {"audit", "verify"}) != bool(args.base_ref):
        parser.error("--base-ref is required for audit and verify only")
    if args.mode != "audit" and args.repo:
        parser.error("--repo is only for audit")
    try:
        if args.mode == "verify":
            return verify_core(root, args.base_ref, args.ref)
        if args.mode == "audit":
            output, status = audit_python(args.repo or root, args.base_ref, args.ref)
            sys.stdout.buffer.write(output.encode("utf-8"))
            return status
        context = read_context(root, args.ref)
        commit, version, instructions, specification = context
        if args.mode == "check":
            output = check_context(root, context) + "\n"
        elif args.mode == "snapshot":
            output = (
                f"# Agent Core conversation snapshot\n\n"
                f"- Local source commit: `{commit}`\n"
                f"- Specification version: `{version}`\n"
                f"- [Current public specification]({SPECIFICATION_URL})\n\n"
                "Use for an authorized offline read. The snapshot does not establish current GitHub state.\n\n"
                f"## Custom instructions\n\n```text\n{instructions}\n```\n\n"
                f"## Committed specification\n\n{specification}"
            )
        else:
            output = instructions + "\n"
        if args.output:
            with args.output.open("xb") as destination:
                destination.write(output.encode("utf-8"))
        else:
            sys.stdout.buffer.write(output.encode("utf-8"))
    except (ContextError, OSError, UnicodeError) as error:
        print(f"Agent Core: {error}", file=sys.stderr)
        return 2 if args.mode in {"audit", "verify"} else 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
