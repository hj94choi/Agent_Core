"""Optional, local project observations. No model, network, policy or test execution."""

from collections import defaultdict
import hashlib
import json
from pathlib import Path
import platform
import sqlite3
from contextlib import closing
from statistics import median

from .git_source import SourceError, is_git_id
from .verification import checked_outcomes

# Only stable categories enter the local summary. Keep originals in their project.
CATEGORIES = {
    "workspace": "Inspect staged and working files before editing.",
    "source": "Review removed or reduced files and their callers.",
    "scope": "Reconcile the approved paths and actual changes.",
    "test": "Recheck previously failing cases and the full required inventory.",
    "test_exit": "Check the child exit and final receipt before using test results.",
    "coverage": "Reconcile selected tests, required IDs and skipped cases.",
    "build": "Check the exact build inputs and staged artifact.",
    "update": "Exercise the installed revision, retained staging and locked output.",
    "recovery": "Preview conflicts and verify restored bytes.",
    "interaction": "Replay the affected user path and focus transitions.",
    "performance": "Compare the same workload on the same host.",
    "tool": "Check the response, actual effect and recovery route.",
    "correction": "Recheck the original constraints and the corrected result.",
}
STATES = ("PASS", "FAIL", "REVIEW", "UNVERIFIED", "BLOCKED", "NOT_RUN")
ORIGINS = ("local", "native", "reported", "simulation")


def _key(value):
    data = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(data.encode("ascii")).hexdigest()


def _count(value):
    return value is None or type(value) is int and 0 <= value <= 2**53 - 1


def observation(project, source, category, status, *, proof, origin, workload,
                elapsed_ms=None, interventions=None, symptoms=()):
    """One already-observed milestone. Use a stable receipt identity, never a read time."""
    if (not is_git_id(source) or category not in CATEGORIES or status not in STATES
            or origin not in ORIGINS or not _count(elapsed_ms) or not _count(interventions)
            or not isinstance(symptoms, (list, tuple)) or not all(isinstance(s, str) and s for s in symptoms)
            or not all(isinstance(s, str) and s.strip() for s in (proof, workload))):
        raise SourceError("Invalid project observation.")
    root = Path(project).resolve(strict=True)
    if not root.is_dir():
        raise SourceError("Expected a project folder.")
    scope = _key([str(root), platform.system(), platform.machine(), platform.node(),
                  platform.python_version(), origin, category, workload])
    return dict(project=_key(str(root)), scope=scope, source=source, category=category, status=status,
                origin=origin, proof=_key(proof), symptoms=sorted({_key(s) for s in symptoms})[:128],
                elapsed_ms=elapsed_ms,
                interventions=interventions)


def from_receipt(project, receipt, *, elapsed_ms=None):
    """Consume an existing scoped run. No command, detailed output or path is retained."""
    if isinstance(receipt, dict) and receipt.get("check") in ("scope", "source"):
        category = receipt["check"]
        return observation(project, receipt["commit"], category, "REVIEW",
                           proof=_key([receipt["base"], receipt["findings"]]),
                           origin="local", workload="committed_audit",
                           symptoms=receipt["findings"], elapsed_ms=elapsed_ms)
    if isinstance(receipt, dict) and receipt.get("check") == "working_files":
        if receipt.get("status") != ("REVIEW" if receipt.get("findings") else "PASS"):
            raise SourceError("Inconsistent workspace observation.")
        return observation(project, receipt["head"], "workspace", receipt["status"],
                           proof=_key(receipt["findings"]), origin="local",
                           symptoms=[_key(item) for item in receipt["findings"]],
                           workload="working_files", elapsed_ms=elapsed_ms)
    if not isinstance(receipt, dict) or receipt.get("check") != "scoped_unittest":
        raise SourceError("Expected a scoped unittest receipt.")
    source = receipt.get("commit")
    category, status, symptoms = "coverage", "UNVERIFIED", []
    if receipt.get("stage") in ("process_exit", "child") or (
            receipt.get("status") == "UNVERIFIED" and type(receipt.get("exit")) is int
            and receipt["exit"] != 0):
        category = "test_exit"
    elif receipt.get("stage") == "selection" and receipt.get("status") == "FAIL":
        status = "FAIL"
        symptoms = receipt.get("missing") or [receipt.get("reason", "selection")]
    else:
        try:
            results = checked_outcomes(receipt, source)
        except (SourceError, ValueError, TypeError):
            pass
        else:
            if any(r in ("FAIL", "ERROR") for r in results.values()):
                category, status = "test", "FAIL"
                symptoms = [name for name, outcome in results.items() if outcome in ("FAIL", "ERROR")]
            elif all(r == "PASS" for r in results.values()):
                category, status = "test", "PASS"
    workload = _key([receipt.get("selectors"), receipt.get("expected_tests"),
                     sorted(receipt.get("outcomes") or {}) if isinstance(receipt.get("outcomes"), dict) else []])
    # Ignore latency, annotations, changed base and prior comparisons on re-import.
    identity = _key([source, workload, receipt.get("outcomes"), receipt.get("exit"),
                     receipt.get("reason"), receipt.get("missing")])
    return observation(project, source, category, status, proof=identity,
                       origin="local", workload=workload, symptoms=symptoms, elapsed_ms=elapsed_ms)


def _summary(rows):
    # Separate hosts, evidence origins, workloads and projects. Distinct revisions
    # prevent repeated clicks or attempts on one commit from faking recurrence.
    groups = defaultdict(list)
    for row in rows:
        groups[row["scope"]].append(row)
    topics = []
    for group in groups.values():
        last = group[-1]
        failures, seen = set(), defaultdict(set)
        for r in group:
            if r["status"] in ("FAIL", "REVIEW"):
                failures.add(r["source"])
                for symptom in r["symptoms"]:
                    seen[symptom].add(r["source"])
        uncertain = sum(r["status"] in ("BLOCKED", "NOT_RUN", "UNVERIFIED") for r in group)
        times = [r["elapsed_ms"] for r in group if r["elapsed_ms"] is not None and r["status"] == "PASS"]
        effort = [r["interventions"] for r in group if r["interventions"] is not None]
        category = last["category"]
        topics.append(dict(category=category, origin=last["origin"], series=last["scope"][:10], samples=len(group),
                           affected_revisions=len(failures), unverified=uncertain,
                           latest_observation=last["status"], repeated=any(len(s) >= 2 for s in seen.values()),
                           measured_passes=len(times), median_ms=median(times) if times else None,
                           measured_interventions=len(effort), interventions=sum(effort) if effort else None,
                           check_next=CATEGORIES[category]))
    topics.sort(key=lambda t: (not t["repeated"], t["latest_observation"] == "PASS",
                              -t["affected_revisions"], t["category"]))
    return dict(observations=len(rows), topics=topics, completion="NOT_RUN")


def _validate(root, event):
    if (not isinstance(event, dict) or set(event) != {"project", "scope", "source", "category", "status", "origin", "proof", "symptoms",
                       "elapsed_ms", "interventions"}
            or event["project"] != _key(str(root)) or event["category"] not in CATEGORIES or event["status"] not in STATES
            or event["origin"] not in ORIGINS or not is_git_id(event["source"])
            or not all(_count(event[k]) for k in ("elapsed_ms", "interventions"))
            or not isinstance(event["symptoms"], list) or len(event["symptoms"]) > 128
            or not all(isinstance(v, str) and len(v) == 64 and all(c in "0123456789abcdef" for c in v)
                       for v in (event["proof"], event["scope"], *event["symptoms"]))):
        raise SourceError("Malformed local evidence.")


def _location(project, folder):
    root = Path(project).resolve(strict=True)
    store = Path(folder).resolve(strict=True)
    if store.is_relative_to(root) or not store.is_dir():
        raise SourceError("Select a separate private folder outside the project.")
    db = store / ("core-" + _key(str(root))[:32] + ".sqlite3")
    if db.is_symlink() or db.exists() and not db.is_file():
        raise SourceError("Invalid local evidence file.")
    return root, db


def reported(project, folder, proof):
    """Check the same report even if fixing the problem changed HEAD."""
    root, db = _location(project, folder)
    if not db.exists():
        return False
    with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True, timeout=3)) as con:
        rows = con.execute("SELECT body FROM signals ORDER BY rowid DESC LIMIT 256")
        for raw, in rows:
            item = json.loads(raw)
            _validate(root, item)
            if (item["category"] == "correction" and item["origin"] == "reported"
                    and item["proof"] == _key(proof)):
                return True
    return False


def record(project, folder, event=None):
    """Use a chosen private local directory outside the project. Read with event=None."""
    root, db = _location(project, folder)
    if event is None and not db.exists():
        return _summary([])
    with closing(sqlite3.connect(db, timeout=3)) as con:
        with con:
            con.execute("CREATE TABLE IF NOT EXISTS signals (id TEXT PRIMARY KEY, body TEXT NOT NULL)")
            if event is not None:
                _validate(root, event)
                con.execute("BEGIN IMMEDIATE")
                key = _key([event["scope"], event["source"], event["proof"]])
                prior = con.execute("SELECT body FROM signals WHERE id=?", (key,)).fetchone()
                if prior:
                    if json.loads(prior[0])["status"] != event["status"]:
                        raise SourceError("Conflicting outcomes for the same proof.")
                else:
                    con.execute("INSERT INTO signals VALUES (?,?)", (key, json.dumps(event)))
                    con.execute("DELETE FROM signals WHERE rowid IN "
                                "(SELECT rowid FROM signals ORDER BY rowid DESC LIMIT -1 OFFSET 256)")
        rows = con.execute("SELECT body FROM signals ORDER BY rowid DESC LIMIT 256").fetchall()
        history = [json.loads(row[0]) for row in reversed(rows)]
        for row in history:
            _validate(root, row)
        return _summary(history)


def review_projects(projects, folder):
    """Inspect only named, permitted projects. A common category is a review lead."""
    roots = list(dict.fromkeys(Path(p).resolve(strict=True) for p in projects))
    evidence = defaultdict(set)
    results = []
    for index, root in enumerate(roots):
        summary = record(root, folder)
        for topic in summary["topics"]:
            if topic["origin"] in ("local", "native") and topic["affected_revisions"]:
                evidence[topic["category"]].add(index)
        results.append(summary)
    common = [dict(category=name, projects=len(ids), check_next=CATEGORIES[name])
              for name, ids in sorted(evidence.items()) if len(ids) > 1]
    return dict(projects=results, common_review=common, provenance="UNVERIFIED", completion="NOT_RUN")
