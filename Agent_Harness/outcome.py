"""One private project outcome, using the existing delivery plan and host evidence."""
from .contracts import _fields, _require, _source, _text
from .delivery import _validate, delivery


def _check_selection(target, control):
    _require(target and control and len(set(target + control)) == len(target) + len(control),
             "Name distinct target and preservation tests")


def test_evidence(receipt, commit, target, control, *, baseline=None, base=None, expected_sha256=None):
    """Derive one outcome event and a bounded diagnostic from saved audit results."""
    from .contracts import checked_outcomes
    from .git_source import is_git_id
    from .receipts import baseline_receipt, compare_outcomes, read_pinned

    _require(is_git_id(commit), "Supply the full reviewed project commit")
    _check_selection(target, control)
    report, proof = (baseline_receipt(receipt) if expected_sha256 is None
                     else read_pinned(receipt, expected_sha256))
    outcomes = checked_outcomes(report, commit)
    _require(set(target + control) <= set(outcomes), "A requested test is absent from this receipt")

    def verdict(values):
        if any(value in ("FAIL", "ERROR") for value in values):
            return "FAIL"
        return "PASS" if all(value == "PASS" for value in values) else "UNVERIFIED"

    def sample(names):
        return dict(count=len(names), examples=sorted(names)[:5])

    # Every additional case guards against regression, even outside the named paths.
    targets = set(target)
    event = dict(artifact=commit, proof=proof, target=verdict([outcomes[k] for k in targets]),
                 control=verdict([v for k, v in outcomes.items() if k not in targets]))
    result = dict(event=event, tests=len(outcomes), completion="NOT_RUN",
                  failed=sample([k for k, v in outcomes.items() if v in ("FAIL", "ERROR")]),
                  unconfirmed=sample([k for k, v in outcomes.items() if v not in ("PASS", "FAIL", "ERROR")]))

    _require((baseline is None) == (base is None), "Pair the baseline receipt with its reviewed commit")
    _require(baseline is not None or "baseline_receipt_sha256" not in report,
             "Include the baseline used by this audit")
    if baseline is not None:
        _require(is_git_id(base) and base != commit and report.get("base") == base,
                 "Compare distinct commits in the recorded order")
        prior, digest = baseline_receipt(baseline)
        _require(report.get("baseline_receipt_sha256") == digest, "Use the baseline supplied to audit")
        before = checked_outcomes(prior, base)
        _require(before.keys() <= outcomes.keys(), "Reconcile missing baseline tests")
        delta = compare_outcomes(before, report)
        result["comparison"] = {key: sample(delta[key]) for key in
                                ("regressed", "still_failing", "recovered", "added")}
        if delta["still_failing"]:
            result["review"] = "Compare the two failure traces and revisit the attempted fix before retrying."
    return result


def test_batch(manifest, digest):
    """Check a bounded, independently pinned list. Never execute project code."""
    import re
    import stat
    from .contracts import _names
    from .git_source import SourceError, is_git_id
    from .receipts import read_pinned

    jobs, _ = read_pinned(manifest, digest)
    _require(isinstance(jobs, list) and 1 <= len(jobs) <= 32, "Expected 1 to 32 evidence requests")
    root = manifest.resolve(strict=True).parent
    indexed = {}

    def local(name):
        _require(isinstance(name, str) and re.fullmatch(r"[a-zA-Z0-9_-][a-zA-Z0-9_.-]{0,119}\.json", name)
                 and not re.fullmatch(r"(?:CON|PRN|AUX|NUL|COM\d|LPT\d)\..*", name, re.I),
                 "Use a local JSON filename")
        return root / name

    def regular(path):
        info = path.lstat()
        _require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1
                 and not getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT,
                 "Expected an unlinked evidence file")
        return path

    for job in jobs:
        fields = ("id", "receipt", "sha256", "ref", "target", "control")
        paired = isinstance(job, dict) and "baseline_receipt" in job
        _fields(job, fields + (("baseline_receipt", "base_ref") if paired else ()))
        key = job["id"]
        _require(isinstance(key, str) and re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", key)
                 and key not in indexed, "Expected unique request IDs")
        _require(is_git_id(job["ref"]) and (not paired or is_git_id(job["base_ref"]))
                 and isinstance(job["sha256"], str) and re.fullmatch("[0-9a-f]{64}", job["sha256"]),
                 "Expected reviewed commits and a SHA-256 digest per request")
        _require(all(job[field] and _names(job[field]) for field in ("target", "control")),
                 "Name target and preservation tests")
        _check_selection(job["target"], job["control"])
        _require(not paired or job["ref"] != job["base_ref"], "Compare distinct revisions")
        indexed[key] = (local(job["receipt"]), local(job["baseline_receipt"]) if paired else None)

    results = {}
    for job in jobs:
        key = job["id"]
        current, prior = indexed[key]
        try:
            results[key] = test_evidence(regular(current), job["ref"], job["target"], job["control"],
                                         baseline=regular(prior) if prior else None, base=job.get("base_ref"),
                                         expected_sha256=job["sha256"])
        except (SourceError, ValueError, OSError, RecursionError):
            # Never substitute a verdict or expose file paths on a failed read.
            results[key] = None
    return results


def _check(event):
    _fields(event, ("artifact", "proof", "target", "control"))
    _require(_source(event["artifact"]) and _source(event["proof"]) and len(event["proof"]) == 64
             and event["artifact"] != event["proof"], "Identify the artifact and separate check receipt")
    results = event["target"], event["control"]
    _require(all(value in ("PASS", "FAIL", "UNVERIFIED") for value in results),
             "Supply the requested behavior and a regression check")
    if "FAIL" in results:
        return "FAIL"
    return "UNVERIFIED" if "UNVERIFIED" in results else "PASS"


def _covers_writes(steps, key):
    """Only a write or dependent check can attest to the resulting artifact."""
    remaining = [key]
    seen = set()
    while remaining:
        step = remaining.pop()
        if step not in seen:
            seen.add(step)
            remaining.extend(steps[step]["after"])
    return all(k in seen or step["kind"] != "write" for k, step in steps.items())


def assess(request, accepted):
    """Project an ordered history. Do not run checks, infer a comparator or change delivery."""
    _fields(request, ("delivery", "origin", "core", "window", "events"))
    record = request["delivery"]
    _fields(record, ("plan", "targets", "receipts", "control"))
    _require(_source(accepted) and len(accepted) == 64, "Supply the original delivery commitment")
    state = delivery(**record, accepted=accepted)
    origin, core, window = request["origin"], request["core"], request["window"]
    _require(origin in ("live", "retrospective", "simulation"), "Identify the observation source")
    _require(_source(core) or core is None, "Supply the Core revision or null")
    _require(window in ("open", "closed", "unknown"), "Identify follow-up coverage")
    _require(isinstance(request["events"], list), "Supply ordered observations")

    checks, corrections = {}, set()
    latest = None
    first = None
    for event in request["events"]:
        if isinstance(event, dict) and set(event) == {"turn"}:
            # Only corrective turns are in scope. A mixed turn or a replay counts once.
            _require(_text(event["turn"]), "Supply a stable corrective turn ID")
            if event["turn"] not in corrections:
                corrections.add(event["turn"])
                latest = None
            continue
        result = _check(event)
        proof = event["proof"]
        if proof in checks:
            _require(checks[proof] == event, "Conflicting results for one receipt")
            continue
        if not checks:
            first = result
        checks[proof] = event
        latest = event

    current = _check(latest) if latest else "UNVERIFIED"
    closed = window == "closed"
    linked = False
    if latest and core:
        # A guarded effect also depends on its assigned reviews and their inputs.
        steps = record["plan"]["steps"]
        if "review" in record["plan"]:
            _, steps = _validate(record["plan"], record["targets"])
        tags = ("core=", "artifact=", "proof=")
        expected = ["core=" + core, "artifact=" + latest["artifact"], "proof=" + latest["proof"]]
        for key in state["passed"]:
            tokens = record["receipts"][key]["evidence"].split()
            if (sorted(t for t in tokens if t.startswith(tags)) == sorted(expected)
                    and _covers_writes(steps, key)):
                linked = True
                break

    if corrections and not latest:
        status = "REOPENED"
    elif origin != "live" or core is None:
        status = "REFERENCE"
    elif current == "FAIL":
        status = "FAILED"
    elif not state["deliverable"] or not linked or current != "PASS":
        status = "UNVERIFIED"
    elif not closed:
        status = "PROVISIONAL"
    else:
        status = "VERIFIED"

    return dict(status=status, case=accepted, origin=origin, core=core, window=window,
                delivery=state["status"], evidence=state["evidence"], linked=linked,
                checks=len(checks), first=first if origin == "live" and window != "unknown" else None,
                latest=current, interventions=len(corrections) if closed else None,
                minimum_interventions=len(corrections) or None, core_effect="UNMEASURED")
