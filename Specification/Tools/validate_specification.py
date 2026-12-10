#!/usr/bin/env python3
"""Validate the canonical Agent Operations Specification with Python."""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

CANONICAL_FILE = "SPECIFICATION.md"
CANONICAL_TITLE = "Agent Operations Specification"

# Strict SemVer numeric triplet: no leading zeroes in any component.
VERSION_PATTERN = r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)"
VERSION = re.compile(rf"^VERSION=({VERSION_PATTERN})$")
READABLE_VERSION = re.compile(rf"^\*\*Version:\*\* ({VERSION_PATTERN})$")
SECTION = re.compile(r"^## ([1-9][0-9]*)\. (.+) \[([A-Z]{3})\]$")
CONTENTS_ENTRY = re.compile(r"^([1-9][0-9]*)\. \[([^\]]+)\]\(#([a-z0-9-]+)\)$")
LEGACY_RULE = re.compile(r"^([A-Z]{3}-[0-9]{3}) (.+)$")
RULE_HEADING = re.compile(r"^### ([A-Z]{3}-[0-9]{3}) — ([^\s].*)$")
REFERENCE = re.compile(r"(?<![A-Z0-9-])[A-Z]{3}-\d{3}(?![0-9-])")
RETIREMENT = re.compile(r"^RETIRED_ID=([A-Z]{3}-[0-9]{3})$")


def parse_retired_ids(source: str) -> set[str]:
    """Parse the complete retirement register and fail on corrupted entries."""
    result: set[str] = set()
    for line_number, raw in enumerate(source.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        match = RETIREMENT.fullmatch(line)
        if not match:
            raise ValueError(f"invalid retired ID at line {line_number}")
        if match[1] in result:
            raise ValueError(f"duplicate retired ID: {match[1]}")
        result.add(match[1])
    return result


def retired_ids(root: Path) -> set[str]:
    register = root / "RETIRED_IDS.txt"
    if not register.is_file():
        raise ValueError("missing required ID history: RETIRED_IDS.txt")
    return parse_retired_ids(register.read_text(encoding="utf-8"))


def section_anchor(number: int, label: str, code: str) -> str:
    """Match the GitHub Markdown heading anchor used for numbered sections."""
    value = f"{number}. {label} [{code}]".lower()
    value = re.sub(r"[^\w\s-]", "", value)
    return re.sub(r"\s+", "-", value.strip())


def inspect(
    source: str, *, allow_legacy: bool = False,
) -> tuple[tuple[int, int, int] | None, dict[str, str], list[str]]:
    """Parse the human-readable specification and check its navigation structure.

    Flat (pre-0.1) rules and pre-0.2 Markdown VERSION headers may be read as
    historical baselines. Only rule paragraph bodies are normative.
    """
    issues: list[str] = []
    if "\r" in source:
        issues.append("non-LF line ending")
    if not source.endswith("\n"):
        issues.append("missing final LF")
    lines = source.splitlines()
    title = lines[0] if lines else ""
    markdown = title == "# " + CANONICAL_TITLE
    legacy = title == CANONICAL_TITLE
    if not markdown and not legacy:
        issues.append("invalid title/header")
    if legacy and not allow_legacy:
        issues.append("legacy one-line rules are not accepted in current source")

    second = lines[1] if len(lines) > 1 else ""
    version_match = READABLE_VERSION.fullmatch(second) if markdown else None
    if version_match is None and (allow_legacy or legacy):
        version_match = VERSION.fullmatch(second)
    if not version_match:
        issues.append("invalid Version: MAJOR.MINOR.PATCH (no leading zeros)")

    section: str | None = None
    records: dict[str, str] = {}
    sections: list[tuple[int, str, str]] = []
    seen_codes: set[str] = set()
    contents_seen = False
    in_contents = False
    contents_lines: list[str] = []
    active_id: str | None = None
    body_lines: list[str] = []

    def record(rule_id: str, body: str, number: int) -> None:
        if section != rule_id[:3]:
            issues.append(f"line {number}: {rule_id} in wrong section")
        if rule_id in records:
            issues.append(f"line {number}: duplicate ID {rule_id}")
        records[rule_id] = body
        if not body:
            issues.append(f"line {number}: empty {rule_id}")

    def finish(number: int) -> None:
        nonlocal active_id, body_lines
        if active_id is not None:
            record(active_id, " ".join(body_lines).strip(), number)
            active_id, body_lines = None, []

    for line_number, line in enumerate(lines, 1):
        if line_number > 2 and line.lstrip().startswith(("**Version:**", "VERSION=")):
            issues.append(f"line {line_number}: extra version declaration")
        if markdown and line == "## Contents":
            finish(line_number)
            if contents_seen:
                issues.append("duplicate Contents heading")
            if sections:
                issues.append("Contents must precede rule sections")
            contents_seen = True
            in_contents = True
            continue
        group = SECTION.fullmatch(line)
        if group:
            finish(line_number)
            in_contents = False
            number = int(group[1])
            label, code = group[2], group[3]
            if number != len(sections) + 1:
                issues.append(f"line {line_number}: section numbering must be consecutive")
            if code in seen_codes:
                issues.append(f"line {line_number}: duplicate section code {code}")
            seen_codes.add(code)
            sections.append((number, label, code))
            section = code
            continue
        if line.startswith("## "):
            finish(line_number)
            issues.append(f"line {line_number}: invalid section format")
            continue
        if markdown and in_contents:
            if line.strip():
                contents_lines.append(line.strip())
            continue
        if markdown:
            heading = RULE_HEADING.fullmatch(line)
            if heading:
                finish(line_number)
                active_id = heading[1]
                body_lines = []
                continue
            if line.startswith("###"):
                finish(line_number)
                issues.append(f"line {line_number}: invalid rule heading")
                continue
            if active_id is not None:
                if line.strip():
                    body_lines.append(line.strip())
            elif section is not None and line.strip():
                issues.append(f"line {line_number}: text outside a numbered rule")
        elif legacy:
            match = LEGACY_RULE.fullmatch(line)
            if match:
                record(match[1], match[2].strip(), line_number)
            elif re.match(r"^[A-Z]{3}-\d{3}(?:\s|$)", line):
                issues.append(f"line {line_number}: invalid rule format")
    finish(len(lines))

    if markdown:
        if not contents_seen:
            issues.append("missing Contents heading")
        if len(contents_lines) != len(sections):
            issues.append("Contents entry count differs from section count")
        for i, entry in enumerate(contents_lines):
            match = CONTENTS_ENTRY.fullmatch(entry)
            if not match:
                issues.append(f"invalid Contents entry {i + 1}")
                continue
            if i >= len(sections):
                issues.append(f"unexpected Contents entry {i + 1}")
                continue
            number, label, code = sections[i]
            expected_label = f"{label} ({code})"
            expected_anchor = section_anchor(number, label, code)
            if (int(match[1]) != number or match[2] != expected_label
                    or match[3] != expected_anchor):
                issues.append(f"Contents entry {i + 1} does not match section")
    if not sections or not records:
        issues.append("no sections or rules")
    for rule_id, body in records.items():
        for ref in REFERENCE.findall(body):
            if ref not in records:
                issues.append(f"{rule_id}: unresolved reference {ref}")
    version = tuple(map(int, version_match.group(1).split("."))) if version_match else None
    return version, records, issues


def validate(
    source: str, retired: set[str], previous: str | None = None,
    *, previous_retired: set[str] | None = None,
) -> list[str]:
    version, records, issues = inspect(source)
    reused = sorted(set(records) & retired)
    if reused:
        issues.append("retired ID reused: " + ", ".join(reused))
    if previous_retired is not None:
        missing_retirements = sorted(previous_retired - retired)
        if missing_retirements:
            issues.append("removed retired ID: " + ", ".join(missing_retirements))
    if previous is not None:
        old_version, old_records, old_issues = inspect(previous, allow_legacy=True)
        if old_issues:
            issues.append("baseline invalid: " + "; ".join(old_issues))
        changed = source != previous or (
            previous_retired is not None and previous_retired != retired
        )
        if changed and version is not None and old_version is not None and version <= old_version:
            issues.append("changed specification requires a higher VERSION")
        unexpected_deletions = sorted(set(old_records) - set(records) - retired)
        if unexpected_deletions:
            issues.append("unrecorded removed ID: " + ", ".join(unexpected_deletions))
    return issues


def _baseline_prefix(root: Path) -> str:
    """Accept the original standalone root or the exact Core Specification component."""
    done = subprocess.run(
        ["git", "--no-replace-objects", "rev-parse", "--show-toplevel"],
        cwd=root, capture_output=True, check=False,
    )
    if done.returncode:
        raise RuntimeError("cannot verify Git repository root")
    top = Path(done.stdout.decode("utf-8").strip()).resolve()
    actual = root.resolve()
    if actual == top:
        return ""
    if actual == top / "Specification":
        return "Specification/"
    raise RuntimeError("validation root is not the Git repository root or Specification component")


def _head_commit(root: Path) -> str:
    done = subprocess.run(
        ["git", "--no-replace-objects", "rev-parse", "--verify", "HEAD^{commit}"],
        cwd=root, capture_output=True, check=False,
    )
    if done.returncode:
        raise RuntimeError("cannot verify HEAD commit")
    return done.stdout.decode("ascii").strip()


def resolve_baseline(root: Path, ref: str | None, *, integration: bool = False,
                     _head: str | None = None) -> str | None:
    """Resolve one exact ancestor; only a real root may omit it for integration."""
    if ref is None and not integration:
        return None  # Explicitly structural validation, not integration evidence.

    def git(*args: str) -> bytes:
        done = subprocess.run(["git", "--no-replace-objects", *args], cwd=root,
                              capture_output=True, check=False)
        if done.returncode:
            raise RuntimeError(f"cannot verify Git {' '.join(args)}")
        return done.stdout

    _baseline_prefix(root)
    head = _head if _head is not None else _head_commit(root)
    if ref is None:
        # A shallow clone may hide parents from rev-list/HEAD^, but the raw
        # commit header still records them. Do not infer root from a failed lookup.
        header, separator, _ = git("cat-file", "commit", head).partition(b"\n\n")
        if not separator or not header.startswith(b"tree "):
            raise RuntimeError("cannot verify HEAD commit header")
        if any(line.startswith(b"parent ") for line in header.splitlines()):
            raise RuntimeError("integration requires an explicit --base-ref for a non-root commit")
        return None
    if not ref.strip():
        raise ValueError("empty Git baseline reference")
    baseline = git("rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}").decode("ascii").strip()
    if integration and baseline == head:
        raise RuntimeError("integration baseline must precede HEAD")
    git("merge-base", "--is-ancestor", baseline, head)
    return baseline


def get_git_baseline(root: Path, ref: str, path: str = CANONICAL_FILE) -> str:
    done = subprocess.run(
        ["git", "--no-replace-objects", "show", f"{ref}:{_baseline_prefix(root)}{path}"],
        cwd=root, capture_output=True, check=False,
    )
    if done.returncode:
        raise RuntimeError(f"cannot read Git baseline at {ref}:{path}")
    return done.stdout.decode("utf-8")


def main(argv: list[str] | None = None) -> int:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    cli.add_argument("--base-ref", help="Compare with a verified ancestor commit (HEAD allowed for uncommitted edits)")
    cli.add_argument("--integration", action="store_true", help="Require an explicit prior baseline except for a verified initial root")
    args = cli.parse_args(argv)
    root = args.root.resolve()
    try:
        # Preserve CRLF so inspect() can detect unintended newline changes.
        with (root / CANONICAL_FILE).open("r", encoding="utf-8", newline="") as handle:
            source = handle.read()
        head = _head_commit(root) if args.integration else None
        base_ref = resolve_baseline(root, args.base_ref, integration=args.integration, _head=head)
        if head is not None:
            committed_source = get_git_baseline(root, head)
            committed_register = get_git_baseline(root, head, "RETIRED_IDS.txt")
            if source != committed_source or (root / "RETIRED_IDS.txt").read_bytes() != committed_register.encode("utf-8"):
                raise RuntimeError("integration inputs differ from HEAD; use worktree mode for edits")
            source = committed_source
        baseline = get_git_baseline(root, base_ref) if base_ref else None
        prior_history = parse_retired_ids(
            get_git_baseline(root, base_ref, "RETIRED_IDS.txt")
        ) if base_ref else None
        history = parse_retired_ids(committed_register) if head is not None else retired_ids(root)
    except (OSError, ValueError, RuntimeError, UnicodeError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1
    errors = validate(source, history, baseline, previous_retired=prior_history)
    if errors:
        for item in errors:
            print(f"FAIL: {item}", file=sys.stderr)
        return 1
    if head is not None:
        try:
            if _head_commit(root) != head:
                raise RuntimeError("HEAD changed during integration validation")
        except (OSError, RuntimeError, UnicodeError) as exc:
            print(f"FAIL: {exc}", file=sys.stderr)
            return 1
        print(f"Validated HEAD: {head}")
    version, records, _ = inspect(source)
    print(f"PASS: Agent Operations Specification v{'.'.join(map(str, version))} / {len(records)} unique rules / references OK")
    print(f"Baseline: {base_ref}" if base_ref else
          "Baseline: verified initial root" if args.integration else "Baseline: NOT_RUN (structure only)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
