"""Plan verified delivery across projects. The host owns authority and evidence.

The accepted plan and current target revisions come from the host, separately
from work receipts. No input is executable. A report never changes task state.
"""
from copy import deepcopy
from graphlib import TopologicalSorter, CycleError

from .orchestration import _digest, _fields, _require, _text, _source


def _validate(plan, targets):
    _fields(plan, ("goal", "owner", "steps"))
    steps = plan["steps"]
    _require(_text(plan["goal"]) and _text(plan["owner"]) and
             isinstance(steps, dict) and steps and all(map(_text, steps)), "Missing goal, owner or steps")
    _require(isinstance(targets, dict) and all(map(_text, targets)) and
             all(map(_source, targets.values())), "Expected current target revisions")
    graph = {}
    for key, step in steps.items():
        _fields(step, ("target", "owner", "action", "accept", "after", "kind", "retry"))
        _require(all(_text(step[k]) for k in ("target", "owner", "action", "accept", "retry"))
                 and step["target"] in targets and step["kind"] in ("read", "write"),
                 "Invalid step " + key)
        deps = step["after"]
        _require(isinstance(deps, list) and all(map(_text, deps)) and
                 len(deps) == len(set(deps)) and set(deps) <= steps.keys(), "Invalid dependencies for " + key)
        graph[key] = deps
    try:
        return tuple(TopologicalSorter(graph).static_order())
    except CycleError as exc:
        raise ValueError("Cyclic delivery plan") from exc


def _inspect(row):
    _fields(row, ("binding", "state", "evidence"))
    _require(_source(row["binding"]) and len(row["binding"]) == 64 and
             _text(row["evidence"]) and row["state"] in
             ("PASS", "FAIL", "BLOCKED", "RUNNING", "UNCERTAIN", "NOT_RUN", "UNVERIFIED"),
             "Expected a bound result with evidence or a concrete reason")


def commitment(plan, targets):
    """Pin the reviewed intake outside the channel that supplies results."""
    _validate(plan, targets)
    return _digest(["delivery-v1", plan, targets])


def delivery(plan, targets, receipts, *, control="continue", accepted=None):
    """Return eligible work from a trusted plan and latest receipt per step.

    A binding covers the plan, step, target and direct prerequisite receipts.
    Rechecking evidence invalidates dependent results but not unrelated targets.
    Never repeat a stale write or an uncertain, blocked or running attempt.
    """
    order = _validate(plan, targets)
    _require(control in ("continue", "pause", "stop"), "Invalid control")
    pinned = commitment(plan, targets)
    if accepted is not None:
        _require(accepted == pinned, "Reconcile the original plan and targets before continuing")
    _require(isinstance(receipts, dict) and receipts.keys() <= plan["steps"].keys(),
             "Unexpected delivery receipt")
    for row in receipts.values():
        _inspect(row)
    identity = _digest(plan)
    passed, waiting, blocked, running, ready = [], {}, {}, {}, []
    busy = set()
    for key in order:
        step = plan["steps"][key]
        target = step["target"]
        row = receipts.get(key)
        state = row["state"] if row else "NOT_RUN"
        missing = [dep for dep in step["after"] if dep not in passed]
        binding = _digest([identity, key, targets[target], [receipts.get(k) for k in step["after"]]])
        stale = row is not None and (row["binding"] != binding or bool(missing))
        writing = step["kind"] == "write"
        if state == "UNCERTAIN" or (stale and (state == "RUNNING" or writing)):
            blocked[key] = dict(reason="RECONCILE", evidence=row["evidence"])
            busy.add(target)
        elif state == "RUNNING":
            running[key] = row["evidence"]
            if writing:
                busy.add(target)
        elif state == "BLOCKED":
            blocked[key] = dict(reason="BLOCKED", evidence=row["evidence"])
        elif missing:
            waiting[key] = missing
        elif state == "PASS" and not stale:
            passed.append(key)
        elif writing and state in ("FAIL", "UNVERIFIED"):
            blocked[key] = dict(reason="RECONCILE", evidence=row["evidence"])
            busy.add(target)
        else:
            revision = targets[target]
            retry = state == "FAIL" and not stale
            ready.append(dict(id=key, target=target, revision=revision, binding=binding,
                              owner=step["owner"], kind=step["kind"], accept=step["accept"],
                              action=step["retry" if retry else "action"],
                              reason="STALE" if stale else state))

    # A write also waits for ongoing observations of its target. Prefer reads.
    active = {plan["steps"][k]["target"] for k in running}
    chosen = []
    for task in sorted(ready, key=lambda item: item["kind"] == "write"):
        target = task["target"]
        if target in busy or (task["kind"] == "write" and target in active):
            waiting[task["id"]] = ["target in use or unsettled"]
        else:
            chosen.append(task)
            active.add(target)
    if control != "continue":
        status, chosen = control.upper(), []
    elif chosen:
        status = "CONTINUE"
    elif running:
        status = "OBSERVE"
    elif len(passed) == len(order):
        status = "COMPLETE"
    else:
        status = "BLOCKED"
    return dict(status=status, goal=plan["goal"], owner=plan["owner"], plan_id=identity,
                commitment=pinned, bound=accepted is not None,
                deliverable=status == "COMPLETE" and accepted is not None,
                passed=passed, required=len(order), next=chosen, running=running,
                blocked=blocked, waiting=waiting, evidence="HOST_SUPPLIED")


def run_checks(plan, targets, receipts, *, observe, save, control, report=None, accepted=None):
    """Run ready *read-only* checks once per call, even after progress reports.

    The caller provides trusted code for one observation and durable receipt
    storage. No writes, dispatch of input text, polling or automatic retries.
    Unexpected callback errors propagate. Blocked work needs a host decision.
    """
    attempted = set()
    original = commitment(plan, targets) if accepted is None else accepted
    while True:
        signal = control()
        _require(commitment(plan, targets) == original, "Reconcile the original plan and targets")
        result = delivery(plan, targets, receipts, control=signal, accepted=accepted)
        checks = [t for t in result["next"] if t["kind"] == "read" and t["id"] not in attempted]
        if not checks:
            return result
        task = checks[0]
        key = task["id"]
        if report is not None:
            report(deepcopy(result))
        signal = control()
        _require(commitment(plan, targets) == original, "Intake changed during progress")
        if signal != "continue":
            return delivery(plan, targets, receipts, control=signal, accepted=accepted)
        current = delivery(plan, targets, receipts, accepted=accepted)
        if task not in current["next"]:
            continue
        state, evidence = observe(deepcopy(task))
        _require(commitment(plan, targets) == original, "Intake changed during observation")
        _require(task in delivery(plan, targets, receipts, accepted=accepted)["next"],
                 "Receipt changed during observation")
        row = dict(binding=task["binding"], state=state, evidence=evidence)
        _inspect(row)
        _require(save(key, deepcopy(row)) == row, "Receipt readback mismatch")
        receipts[key] = row
        attempted.add(key)
