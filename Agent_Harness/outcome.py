"""One private project outcome, using the existing delivery plan and host evidence."""
from .contracts import _fields, _require, _source, _text
from .delivery import _validate, delivery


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
