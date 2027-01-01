"""Local checks and explicit recovery copies for a trusted, quiescent checkout."""

import hashlib
import json
import ntpath
import os
from pathlib import Path, PureWindowsPath
import re
import stat

from .desktop import desktop_inputs, inspect_desktop
from .git_source import SourceError, blob_batch, git, git_bytes, is_git_id, resolve_commit
from .verification import regular_files, shrunk


def _root(root):
    root = Path(root).resolve(strict=True)
    if git(root, "rev-parse", "--show-toplevel").rstrip("\n") != root.as_posix():
        raise SourceError("Select the Git working tree root.")
    return root


def _regular_path(root, name, *, create=False):
    """Reject aliases, alternate streams, links and reparse points before descent."""
    path = root
    parts = name.split("/")
    for part in parts:
        reserved = ntpath.isreserved(part) if hasattr(ntpath, "isreserved") else PureWindowsPath(part).is_reserved()
        if (part in {"", ".", ".."} or part.lower() == ".git" or part.endswith((" ", "."))
                or any(x in part for x in ("\\", ":", "\0")) or reserved):
            raise SourceError("Use a literal, portable working file path.")
    for part in parts:
        path = path / part
        if create and path != root / name:
            path.mkdir(mode=0o700, exist_ok=True)
        try:
            info = path.lstat()
        except FileNotFoundError:
            return None
        expected = stat.S_ISREG if path == root / name else stat.S_ISDIR
        if not expected(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
            raise SourceError(f"Refusing linked or special path: {name!r}")
    return path


_ENTRY_DOCS = {"readme.md", "agents.md", "chatgpt.md", "quickstart.md", "contributing.md",
               "security.md", "publication.md", "evaluation.md", "changelog.md"}
_LITERALS = re.compile(
    r"""`[^`]*`|"[^"]*"|(?<!\w)'[^']*'(?!\w)|“[^”]*”|‘[^’]*’|「[^」]*」|『[^』]*』"""
    r"|\[[^][]+\]\([^)]*\)|\*\*[\w-]+(?:\s*→\s*[\w-]+)*\*\*")


def _prose_line(name, data):
    """Locate the first unquoted Hangul or Kana in an English entry document."""
    fence = ""
    prompt = False
    for number, raw in enumerate(data.decode("utf-8-sig", errors="replace").splitlines(), 1):
        line = raw.strip()
        if fence:
            if line.startswith(fence) and not line.strip(fence[0]):
                fence = ""
                continue
            if not prompt:
                continue
        elif raw.startswith(("    ", "\t")):
            continue
        elif opening := re.match(r"(`{3,}|~{3,})", line):
            fence = opening[0]
            # read_context activates the text block. It is prose even inside a fence.
            prompt = name.casefold() == "chatgpt.md" and line == "```text"
            continue
        if not line.startswith(">") and re.search(r"[가-힣ぁ-ゖァ-ヺ]", _LITERALS.sub("", line)):
            return number
    return None


def repository_language(root, blobs, *, working=None):
    """Check exact candidate or staged entries and any validated working copies."""
    selected = sorted(name for name in blobs if name.casefold() in _ENTRY_DOCS)
    if selected:
        source = "candidate" if working is None else "index"
        contents = blob_batch(root, [blobs[name] for name in selected])
        for name, data in zip(selected, contents, strict=True):
            if line := _prose_line(name, data):
                yield f"{source} {name}:{line}"
    for name, path in sorted((working or {}).items()):
        if name.casefold() in _ENTRY_DOCS and (line := _prose_line(name, path.read_bytes())):
            yield f"worktree {name}:{line}"


def audit_workspace(root, *, csharp=False, csharp_logs=(), desktop=False, design=False, desktop_interactions=False):
    """Include staged edits, staged additions and losses hidden by an unstaged copy."""
    root = _root(root)
    head = resolve_commit(root, "HEAD")
    before = regular_files(root, head)
    index = {}
    for record in git(root, "ls-files", "--stage", "-v", "-z").split("\0"):
        if not record:
            continue
        meta, path = record.split("\t", 1)
        flag, mode, oid, stage = meta.split()
        if flag != "H" or stage != "0" or not is_git_id(oid):
            raise SourceError("Review hidden index flags or unresolved entries first.")
        if mode in {"100644", "100755"}:
            index[path] = oid
    sizes = {oid: size for oid, size in before.values()}
    missing = sorted(set(index.values()) - sizes.keys())
    if missing:
        reply = git_bytes(root, "cat-file", "--batch-check", stdin=("\n".join(missing) + "\n").encode())
        lines = reply.splitlines()
        if len(lines) != len(missing):
            raise SourceError("Incomplete index inventory.")
        for oid, line in zip(missing, lines):
            fields = line.split()
            if (len(fields) != 3 or fields[:2] != [oid.encode(), b"blob"]
                    or not fields[2].isdigit() or len(fields[2]) > 20):
                raise SourceError("Missing index blob.")
            sizes[oid] = int(fields[2])
    findings = []
    files = {}
    for path in sorted(before.keys() | index.keys()):
        base = before.get(path, (None, 0))[1]
        staged = sizes.get(index.get(path), 0)
        if path not in index:
            findings.append(["INDEX_REMOVED", path])
            continue
        if shrunk(base, staged):
            findings.append(["INDEX_SHRUNK", path])
        actual = _regular_path(root, path)
        if actual is None:
            findings.append(["WORKTREE_REMOVED", path])
        elif shrunk(max(base, staged), actual.stat().st_size):
            findings.append(["WORKTREE_SHRUNK", path])
        if actual is not None:
            files[path] = actual
    changed = {name: oid for name, oid in index.items() if name not in before or oid != before[name][0]}
    findings.extend(["REPOSITORY_LANGUAGE", location]
                    for location in repository_language(root, changed, working=files))
    desktop_files = desktop_inputs(root, files, before, index, sizes)
    caption = inspect_desktop(root, before, index, desktop, desktop_files,
                              lambda name: _regular_path(root, name), _digest,
                              files=files, sizes=sizes, interactions=desktop_interactions)
    if caption is not None and caption["status"] != "PASS":
        findings.append(["DESKTOP_CONTROLS", caption["reason"]])
    # No browser, GUI toolkit or design module on ordinary non-UI work.
    checks = {}
    web = {name for name in ("index.html", "public/index.html") if name in before or name in index}
    ui_entry = any(name not in before or index.get(name) != before[name][0] for name in desktop_files)
    if (design or web or ui_entry or any(name in before or name in index or _regular_path(root, name)
                                         for name in ("Design_Reference.json", "Design_Tokens.json"))):
        from .design import inspect_design
        required = {"web"} if web else set()
        if caption is not None:
            required.add("desktop")
        checks["design"] = inspect_design(root, before, index,
                                         lambda name: _regular_path(root, name), _digest, required,
                                         web | desktop_files)
        if checks["design"]["status"] != "PASS":
            findings.append(["DESIGN", checks["design"]["reason"]])
    if csharp or any(name.casefold().endswith(".csproj") for name in index.keys() | before.keys()):
        from .csharp import inspect_layout
        names = {name for name in files if name.casefold().endswith((".cs", ".csproj"))}
        if csharp:
            others = git(root, "ls-files", "--others", "--exclude-standard", "-z",
                         "--", ":(icase)*.cs", ":(icase)*.csproj")
            extra = set(filter(None, others.split("\0")))
            names.update(name for name in extra - names if _regular_path(root, name) is not None)
            # Ignore rules can hide new sources beside a project. Only inspect the
            # immediate children of directories reached through validated paths.
            folders = {root} | {(root / name).parent for name in names if name.casefold().endswith(".csproj")}
            for folder in folders:
                for item in folder.iterdir():
                    if item.suffix.casefold() == ".cs":
                        name = item.relative_to(root).as_posix()
                        if name not in names and _regular_path(root, name) is not None:
                            names.add(name)
        checks["csharp"] = dict(inspect_layout(names), required=csharp)
        if csharp:
            findings.extend(["CSHARP_LAYOUT", reason] for reason in checks["csharp"]["reasons"])
    if csharp_logs:
        from .csharp import inspect_build_log
        reports = checks["csharp_logs"] = []
        for number, name in enumerate(csharp_logs, 1):
            path = _regular_path(root, name)
            report = (inspect_build_log(path) if path else
                      dict(status="REVIEW", reasons=["Missing log. Supply a current project-relative file."]))
            reports.append(report)
            findings.extend(["CSHARP_LOG", f"Log {number}: {reason}"] for reason in report["reasons"])
    if resolve_commit(root, "HEAD") != head:
        raise SourceError("HEAD changed during workspace review.")
    return dict(check="working_files", head=head, status="REVIEW" if findings else "PASS",
                findings=findings, tests="NOT_RUN", completion="NOT_RUN",
                **({"desktop": caption} if caption is not None else {}), **checks)


def _digest(path):
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def recovery_copy(root, folder, paths, *, restore=None, preview=False):
    """Save selected bytes or recreate missing files. Never replace an existing path."""
    if preview and restore is None:
        raise SourceError("Preview requires the original recovery receipt.")
    root = _root(root)
    folder = folder.resolve()
    if folder.is_relative_to(root) or root.is_relative_to(folder):
        raise SourceError("Use a separate private backup directory outside the checkout.")
    if not paths or len(set(p.casefold() for p in paths)) != len(paths):
        raise SourceError("Select unique file paths.")
    if restore is None:
        # gitignore exclusions apply to untracked files. Explicitly select safe bytes only.
        eligible = set(git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard").split("\0"))
        if not eligible.issuperset(paths):
            raise SourceError("Unlisted or ignored working files cannot be copied.")
        if folder.exists():
            raise FileExistsError(f"Backup destination already exists: {folder}")
    elif not folder.is_dir():
        raise SourceError("Missing recovery directory.")
    source, target = (root, folder) if restore is None else (folder, root)
    inventory, missing = {}, []
    for name in sorted(paths):
        src = _regular_path(source, name)
        if src is None:
            raise SourceError(f"Missing source: {name!r}")
        inventory[name] = _digest(src)
        current = _regular_path(target, name)
        if current is None:
            missing.append(name)
        elif restore is None or _digest(current) != inventory[name]:
            raise SourceError(f"Refusing to overwrite: {name!r}")
    digest = hashlib.sha256(json.dumps([str(root), inventory], sort_keys=True).encode()).hexdigest()
    if restore is not None and digest != restore:
        raise SourceError("Recovery files or selection differ from the original receipt.")
    if preview:
        return dict(check="recover", paths=sorted(paths), missing=missing, sha256=digest, status="PREVIEW")
    if restore is None:
        # A refused selection must leave the name available for a corrected request.
        folder.mkdir(mode=0o700)
    for name in missing:
        _regular_path(target, name, create=True)
        dest = target / name
        with (source / name).open("rb") as src, dest.open("xb") as out:
            for block in iter(lambda: src.read(1024 * 1024), b""):
                out.write(block)
            out.flush()
            os.fsync(out.fileno())
        if _digest(dest) != inventory[name]:
            raise SourceError("Copy changed during transfer. Preserve both sides for review.")
    return dict(check="recover" if restore is not None else "protect", paths=sorted(paths),
                copied=missing, sha256=digest, status="PASS")
