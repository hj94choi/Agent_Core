"""One opt-in, host-selected project check alongside the existing feedback hook."""
from contextlib import closing
import hashlib
import os
from pathlib import Path
import re
import sqlite3
import stat
import subprocess
import tempfile

from .feedback import _key, _location
from .feedback_scope import checked as checked_store
from .git_source import SourceError, git_bytes, resolve_commit

WARNING = "Core: project check UNVERIFIED. Review the trusted command and local evidence."
LIMIT = 256 * 1024 * 1024


def fingerprint(root):
    """Hash dirty contents and the real index entries without staging any files."""
    if Path(os.fsdecode(git_bytes(root, "rev-parse", "--show-toplevel").rstrip())).resolve() != root:
        raise SourceError("Expected the project root")
    digest = hashlib.sha256(resolve_commit(root, "HEAD").encode("ascii"))
    digest.update(git_bytes(root, "ls-files", "--stage", "-z"))
    status = git_bytes(root, "--no-optional-locks", "-c", "core.fsmonitor=false", "status",
                       "--porcelain=v1", "-z", "--no-renames", "--untracked-files=all")
    digest.update(status)
    remaining = LIMIT
    for row in status.split(b"\0"):
        if not row or row[1:2] in (b" ", b"D"):
            continue
        path = root / os.fsdecode(row[3:])
        if path.resolve(strict=True) != path or not path.is_relative_to(root):
            raise ValueError("Unsupported link")
        info = path.lstat()
        remaining -= info.st_size
        if not stat.S_ISREG(info.st_mode) or remaining < 0:
            raise ValueError("Unsupported project input")
        digest.update(str(info.st_mode).encode("ascii") + b"\0")
        with path.open("rb") as source:
            file_hash = hashlib.sha256()
            for chunk in iter(lambda: source.read(65536), b""):
                file_hash.update(chunk)
            digest.update(file_hash.digest())
    return digest.hexdigest()


def execute(command, root, timeout):
    """No shell, user input, command lines or raw project output in hook replies."""
    with tempfile.TemporaryFile() as log:
        try:
            result = subprocess.run(command, cwd=root, stdin=subprocess.DEVNULL,
                                    stdout=log, stderr=subprocess.STDOUT, timeout=timeout)
        except (OSError, subprocess.TimeoutExpired):
            return "unknown"
        if result.returncode:
            return "fail"
        log.seek(max(0, log.tell() - 65536))
        tail = log.read().decode("utf8", "replace").replace("\r", "")
    if re.search(r"(?m)^(?:FAILED|OK \([^\n]*skipped=)", tail):
        return "unknown"
    counts = re.findall(r"(?m)^CORE_CHECKS=(\d+)$", tail)
    if not counts and tail.rstrip().endswith("\nOK"):
        counts = re.findall(r"(?m)^Ran (\d+) tests? in [^\n]+$", tail)
    return "pass" if counts and all(n.strip("0") for n in counts) else "unknown"


def combine(result, status, retry):
    if status in ("pass", "idle"):
        return result
    if status == "fail" and not retry:
        reason = ("Core: the approved project check failed. Inspect the failure, fix the cause "
                  "within scope and verify it. Do not weaken the check or repeat completed effects.")
        return {**result, "decision": "block", "reason": (result.get("reason", "") + " " + reason).strip()}
    warning = "Core: project check still FAILS. Not complete." if status in ("fail", "warn") else WARNING
    return {**result, "systemMessage": (result.get("systemMessage", "") + " " + warning).strip()}


def evaluate(event, root, store, command, *, timeout=540, limited=False):
    name = event["hook_event_name"]
    if name not in ("UserPromptSubmit", "Stop", "Interrupt"):
        return "idle"
    cwd = Path(event["cwd"])
    if not cwd.is_absolute() or not cwd.resolve(strict=True).is_relative_to(root):
        return "idle"
    _location(root, store)
    session = event["session_id"]
    turn = event["turn_id"]
    if not all(isinstance(k, str) and k.strip() for k in (session, turn)):
        raise ValueError("Missing event identity")
    key = _key([str(root), session, list(command)])
    token = _key(turn)
    path = store / "project-checks.sqlite3"
    checked_store(path)
    with closing(sqlite3.connect(path, timeout=2)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE IF NOT EXISTS checks (session TEXT PRIMARY KEY, turn TEXT, "
                   "baseline TEXT, checked TEXT, result TEXT)")
        prior = db.execute("SELECT turn,baseline,checked,result FROM checks WHERE session=?", (key,)).fetchone()

        def save(baseline, checked, status):
            db.execute("INSERT OR REPLACE INTO checks VALUES (?,?,?,?,?)",
                       (key, token, baseline, checked, status))

        if name == "Interrupt" or limited:
            save(None, None, "limited")
            return "idle"
        if name == "UserPromptSubmit":
            if not prior or prior[0] != token:
                # Keep a pending failure across the host's synthetic follow-up prompt.
                pending = prior and prior[3] in ("fail", "pending")
                save(fingerprint(root), prior[2] if pending else None, "pending" if pending else "idle")
            return "idle"
        retry = event.get("stop_hook_active")
        if type(retry) is not bool or not prior:
            return "unknown"
        previous, baseline, checked, status = prior
        if previous != token and not (retry and status == "fail"):
            return "unknown"
        if status == "limited":
            return "idle"
        if status in ("running", "unknown"):
            return "unknown"
        now = fingerprint(root)
        if checked == now and status in ("pass", "fail", "pending"):
            return "warn" if status == "fail" or (retry and status == "pending") else "idle"
        if now == baseline and not (retry and status in ("fail", "pending")):
            return "idle"
        if not command or not command[0]:
            return "unknown"
        save(baseline, now, "running")
        db.commit()
        outcome = execute(command, root, timeout)
        if fingerprint(root) != now:
            outcome = "unknown"
        updated = db.execute("UPDATE checks SET result=? WHERE session=? AND turn=? AND checked=? "
                             "AND result='running'", (outcome, key, token, now))
        return outcome if updated.rowcount else "unknown"


def apply(event, root, store, command, result, *, limited=False):
    try:
        status = evaluate(event, root, store, command, limited=limited)
    except (KeyError, OSError, SourceError, ValueError, TypeError, sqlite3.Error):
        status = "unknown"
    return combine(result, status, event.get("stop_hook_active") is True)
