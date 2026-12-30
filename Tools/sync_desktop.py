"""Refresh the per-user desktop verifier from a reviewed, local Git mirror."""

import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory


REF = "refs/agent-core/verified"
FIXED = ("Tools/core.py", "Engineering_Standards/Design_Tokens.json", "LICENSE", "NOTICE")
MANIFEST = "Revision.json"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def git(mirror, *args, data=b""):
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_ALLOW_PROTOCOL="",
               GIT_NO_LAZY_FETCH="1", GIT_OPTIONAL_LOCKS="0", GIT_NO_REPLACE_OBJECTS="1")
    result = subprocess.run(["git", "--git-dir", str(mirror), *args], input=data,
                            capture_output=True, env=env, timeout=60)
    if args[0] == "merge-base" and result.returncode == 1:
        raise ValueError("Refusing older or unrelated history (git merge-base).")
    require(result.returncode == 0, f"Local Git check failed ({args[0]}). Check the verified mirror and history.")
    return result.stdout


def check_ref(mirror, commit):
    require(git(mirror, "rev-parse", "--verify", REF).strip() == commit.encode(),
            f"{REF} does not match the reviewed commit.")


def check_id(commit):
    require(isinstance(commit, str) and re.fullmatch("[a-f0-9]{40}", commit),
            "Supply the full reviewed Git commit ID.")


def directory(path):
    info = path.lstat()
    require(not stat.S_ISLNK(info.st_mode) and
            not getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT,
            f"Link or reparse point at {path.name}.")
    if stat.S_ISDIR(info.st_mode):
        return True
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, f"Unsafe file at {path.name}.")
    return False


def exists(path):
    try:
        path.lstat()
    except FileNotFoundError:
        return False
    return True


def snapshot(mirror, commit):
    check_id(commit)
    require(git(mirror, "cat-file", "-t", commit).strip() == b"commit", "Expected a Git commit.")
    tree = git(mirror, "rev-parse", commit + "^{tree}").decode("ascii").strip()
    listing = git(mirror, "ls-tree", "-r", "-z", commit, "--", "Agent_Harness", *FIXED)
    objects, names = {}, {}
    for entry in listing.split(b"\0")[:-1]:
        meta, name = entry.decode("ascii").split("\t", 1)
        mode, kind, oid = meta.split()
        require(kind == "blob" and mode in ("100644", "100755"), f"Unsafe Git mode for {name}.")
        require(name in FIXED or name.startswith("Agent_Harness/"), "Unexpected Git path.")
        parts = name.split("/")
        for i, part in enumerate(parts, 1):
            require(re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_.-]*", part) and not part.endswith(".")
                    and not re.fullmatch(r"(?i)con|prn|aux|nul|com[0-9]|lpt[0-9]", part.split(".")[0]),
                    f"Unsafe Git path {name}.")
            path = "/".join(parts[:i])
            item = (path, i == len(parts))
            require(names.setdefault(path.lower(), item) == item, f"Path collision at {path}.")
        require(name not in objects, "Duplicate Git path.")
        objects[name] = oid.encode()
    required = {*FIXED, "Agent_Harness/__init__.py", "Agent_Harness/desktop.py",
                "Agent_Harness/desktop_interactions.py"}
    require(required <= objects.keys(), "Incomplete desktop verifier in the reviewed commit.")

    # Read unfiltered bytes in a single batch. Checkout settings must never rewrite them.
    stream = io.BytesIO(git(mirror, "cat-file", "--batch", data=b"\n".join(objects.values()) + b"\n"))
    files = {}
    for name, oid in objects.items():
        actual, kind, size = stream.readline().split()
        require((actual, kind) == (oid, b"blob") and size.isdigit(), f"Invalid Git blob for {name}.")
        files[name] = stream.read(int(size))
        require(stream.read(1) == b"\n", f"Incomplete Git blob for {name}.")
    hashes = {name: hashlib.sha256(data).hexdigest() for name, data in files.items()}
    return {"commit": commit, "tree": tree, "sha256": hashes}, files


def unique_fields(items):
    result = dict(items)
    require(len(result) == len(items), "Duplicate field in Revision.json.")
    return result


def inspect_copy(root, mirror, expected=None):
    def inventory(folder):
        for path in folder.iterdir():
            name = path.relative_to(root).as_posix()
            if directory(path):
                yield name + "/"
                yield from inventory(path)
            else:
                yield name

    require(directory(root), f"Expected a directory at {root.name}.")
    paths = set(inventory(root))
    require(MANIFEST in paths, "Missing Revision.json.")
    record = json.loads((root / MANIFEST).read_bytes(), object_pairs_hook=unique_fields)
    require(isinstance(record, dict), "Invalid Revision.json.")
    manifest, files = expected or snapshot(mirror, record.get("commit"))
    require(record == manifest, "Revision.json differs from the original Git revision.")
    folders = {p.as_posix() + "/" for name in files for p in Path(name).parents if p != Path(".")}
    require(paths == folders | files.keys() | {MANIFEST}, "Missing or extra desktop verifier paths.")
    for name, data in files.items():
        require((root / name).read_bytes() == data, f"Modified desktop verifier file {name}.")
    return manifest, files


def install(root, current, mirror, old, new):
    manifest, files = new
    commit = manifest["commit"]
    with TemporaryDirectory(prefix=".desktop-stage-", dir=root) as work:
        stage = Path(work) / "verifier"
        for name, data in files.items():
            path = stage / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        (stage / MANIFEST).write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")
        inspect_copy(stage, mirror, new)
        if old:
            inspect_copy(current, mirror, old)
        check_ref(mirror, commit)

        # Keep the original intact. Only move it back if the new installation fails.
        suffix = Path(work).name.removeprefix(".desktop-stage-")
        previous = root / f"desktop-previous-{suffix}"
        require(not exists(previous), "Previous copy name collision.")
        moved = installed = False
        try:
            if old:
                current.rename(previous)
                moved = True
                inspect_copy(previous, mirror, old)
            require(not exists(current), "Desktop target appeared during refresh.")
            check_ref(mirror, commit)
            stage.rename(current)
            installed = True
            inspect_copy(current, mirror, new)
            check_ref(mirror, commit)
        except BaseException:
            if installed:
                current.rename(stage)
            if moved:
                require(not exists(current), f"Target occupied. Original preserved at {previous.name}.")
                previous.rename(current)
            raise
        return f"UPDATED {commit} previous={previous.name}" if moved else f"INSTALLED {commit}"


def refresh(commit, apply=False):
    check_id(commit)
    home = Path.home()
    root = home / ".codex" / "agent-core"
    current, mirror = root / "desktop-current", root / "repository.git"
    for folder in (home, root.parent, root, mirror):
        require(directory(folder), f"Expected a directory at {folder.name}.")
    require(git(mirror, "rev-parse", "--is-bare-repository").strip() == b"true",
            "Expected a preconfigured bare repository.git.")
    check_ref(mirror, commit)
    new = snapshot(mirror, commit)
    old = inspect_copy(current, mirror) if exists(current) else None
    if old and old[0]["commit"] != commit:
        git(mirror, "merge-base", "--is-ancestor", old[0]["commit"], commit)
    check_ref(mirror, commit)
    if old == new:
        return f"CURRENT {commit}"
    if not apply:
        return f"WOULD_UPDATE {commit}" if old else f"WOULD_INSTALL {commit}"
    lock = root / ".desktop-refresh.lock"
    lock.mkdir()
    try:
        return install(root, current, mirror, old, new)
    finally:
        lock.rmdir()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--commit", required=True, help="Full reviewed commit matching " + REF)
    parser.add_argument("--apply", action="store_true", help="Install after validation (default is dry run)")
    args = parser.parse_args(argv)
    try:
        require(sys.version_info >= (3, 12), "Python 3.12 or later is required.")
        print(refresh(args.commit, args.apply))
        return 0
    except (OSError, ValueError, subprocess.SubprocessError, RecursionError) as error:
        print(f"Desktop refresh failed. {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
