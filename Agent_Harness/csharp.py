"""Inspect C# paths and optional MSBuild output without running project code."""

import codecs
from collections import defaultdict
from pathlib import PurePosixPath
import re


_IGNORE = {"bin", "obj", ".build", "_build", "artifacts", "node_modules", "packages",
           "vendor", "third_party", "third-party", "generated"}
_GENERATED = (".g.cs", ".g.i.cs", ".generated.cs", ".designer.cs")
_INFRASTRUCTURE = {"program.cs", "startup.cs", "assemblyinfo.cs", "globalusings.cs"}
_SOURCE_ROOTS = {(), ("src",), ("_project", "src")}


def _test_name(stem):
    # Avoid treating production names such as HitTest or Contests as test cases.
    return (stem.endswith("Tests") or stem.casefold() in {"test", "tests"}
            or stem.casefold().endswith((".test", ".tests", "_tests", "-tests")))


def inspect_layout(names):
    """Flag likely mixing, leaving native conventions open to human review."""
    projects = defaultdict(list)
    sources = []
    for name in sorted(names):
        if not name.casefold().endswith((".cs", ".csproj")):
            continue
        path = PurePosixPath(name)
        if any(part.casefold() in _IGNORE for part in path.parts[:-1]):
            continue
        if path.suffix.casefold() == ".csproj":
            projects[path.parent].append(path.stem)
        elif not path.name.casefold().endswith(_GENERATED):
            sources.append(path)

    root = PurePosixPath(".")
    flat = defaultdict(list)
    grouped = set()
    has_src = set()
    misplaced = []
    for path in sources:
        owner = next((folder for folder in path.parents if folder in projects), root)
        if any(_test_name(part) for part in path.parts[:-1]):
            continue
        if owner in projects and all(map(_test_name, projects[owner])):
            continue
        filename = path.name.casefold()
        directories = tuple(part.casefold() for part in path.relative_to(owner).parts[:-1])
        if directories and directories in _SOURCE_ROOTS:
            has_src.add(owner)
        if _test_name(path.stem):
            misplaced.append(str(path))
        elif filename in _INFRASTRUCTURE or filename.endswith((".xaml.cs", ".axaml.cs", ".razor.cs")):
            continue
        elif directories in _SOURCE_ROOTS:
            flat[owner].append(str(path))
        else:
            grouped.add(owner)

    reasons = []
    if not sources:
        reasons.append("No C# source found. Check the selected repository and generated file exclusions.")
    if misplaced:
        reasons.append("Use a test directory or dedicated test project for: " + ", ".join(misplaced))
    for owner, paths in flat.items():
        # Keep a single self-contained implementation beside its entry point.
        outside_src = owner in has_src and PurePosixPath(paths[0]).parent == owner
        solution_root = owner == root and projects and root not in projects
        if len(paths) > 1 or owner in grouped or outside_src or solution_root:
            reasons.append("Group source by feature or review the native layout for: " + ", ".join(paths))
    return dict(status="REVIEW" if reasons else "PASS", source_files=len(sources), reasons=reasons)


_NODE = re.compile(r"^\d+>\s*")
_DIAGNOSTIC = re.compile(
    r"(?:^|:)\s*(?:warning|(?:fatal )?error|경고|(?:치명적 )?오류)\s*([A-Z]+\d+)?\s*:", re.IGNORECASE)
_SUMMARIES = (
    ("Build succeeded.", "0 Warning(s)", "0 Error(s)"),
    ("빌드했습니다.", "경고 0개", "오류 0개"),
)
_MARKER = re.compile(r"Build (?:succeeded|FAILED)\.|빌드(?:했습니다|하지 못했습니다)\."
                     r"|\d+ (?:Warning|Error)\(s\)|(?:경고|오류) \d+개", re.IGNORECASE)


def inspect_build_log(path):
    """Check a single plain MSBuild log. Never echo paths, source or diagnostic text."""
    markers = []
    diagnostics = defaultdict(set)
    try:
        with path.open("rb") as raw:
            prefix = raw.read(2)
        encoding = "utf-16" if prefix in (codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE) else "utf-8-sig"
        with path.open(encoding=encoding) as lines:
            for line in lines:
                line = _NODE.sub("", line.strip())
                if "\0" in line or "\x1b" in line:
                    return dict(status="REVIEW", reasons=["Use plain MSBuild output without terminal formatting."])
                if _MARKER.fullmatch(line):
                    markers.append(line)
                match = _DIAGNOSTIC.search(line)
                if match:
                    # MSBuild repeats diagnostics in its summary. Keep distinct fields
                    # reported at the same constructor position and with the same code.
                    code = (match[1] or "uncoded").upper()
                    diagnostics[code].add(line)
    except (OSError, UnicodeError):
        return dict(status="REVIEW", reasons=["Provide a readable UTF-8 or BOM-marked UTF-16 log."])

    reasons = []
    if tuple(markers) not in _SUMMARIES:
        reasons.append("Expected one successful English or Korean MSBuild summary with zero warnings and errors.")
    counts = {code: len(lines) for code, lines in sorted(diagnostics.items())}
    if counts:
        reasons.append("Resolve build diagnostics and rebuild: " + ", ".join(counts))
    return dict(status="REVIEW" if reasons else "PASS", diagnostics=counts, reasons=reasons)
