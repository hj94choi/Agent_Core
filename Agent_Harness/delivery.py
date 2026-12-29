"""Plan verified delivery across projects. The host owns authority and evidence.

The accepted plan and current target revisions come from the host, separately
from work receipts. No input is executable. A report never changes task state.
"""
from graphlib import TopologicalSorter, CycleError

from .contracts import _digest, _fields, _require, _text, _source


def _review_steps(plan, graph):
    """Assign the lead's review reads before scheduling any guarded effect."""
    review = plan["review"]
    _fields(review, ("author", "reviewers", "checks", "effects"))
    author = review["author"]
    checks, effects, reviewers = (review[key] for key in ("checks", "effects", "reviewers"))
    for names in (checks, effects, reviewers):
        _require(isinstance(names, list) and names and all(map(_text, names))
                 and len(set(names)) == len(names), "Supply distinct nonempty review IDs")
    steps = plan["steps"].copy()
    _require(_text(author) and len(checks) >= 2 and set(checks + effects) <= steps.keys(),
             "Identify the author, at least two checks and the guarded effects")
    _require(all(steps[key]["kind"] == "write" for key in effects),
             "Only write steps can be guarded effects")
    excluded = {name.casefold() for name in (author, plan["owner"], *(steps[k]["owner"] for k in effects))}
    available = [name for name in reviewers if name.casefold() not in excluded]
    _require(len(set(name.casefold() for name in available)) == len(available) >= len(checks),
             "Supply distinct reviewers outside authorship and integration")
    target = steps[checks[0]]["target"]
    _require(all(row["kind"] == "read" or row["target"] != target or key in effects
                 for key, row in steps.items()), "Review a fixed candidate without other writers")
    for key, owner in zip(checks, available):
        step = steps[key]
        _require(step["kind"] == "read" and step["target"] == target and step["owner"] == plan["owner"],
                 "Delegate only lead-owned reads on one candidate")
        steps[key] = dict(step, owner=owner)
    for key in effects:
        deps = steps[key]["after"]
        graph[key] = [*deps, *(check for check in checks if check not in deps)]
        steps[key] = dict(steps[key], after=graph[key])
    return steps


def _validate(plan, targets):
    guarded = isinstance(plan, dict) and "review" in plan
    fields = ("goal", "owner", "steps")
    _fields(plan, (*fields, "review") if guarded else fields)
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
        if guarded:
            steps = _review_steps(plan, graph)
        order = tuple(TopologicalSorter(graph).static_order())
    except CycleError as exc:
        raise ValueError("Cyclic delivery plan") from exc
    if guarded:
        # A reviewer must not consume another review's result, even indirectly.
        required = set(plan["review"]["checks"])
        downstream = set()
        for key in order:
            if downstream.intersection(graph[key]):
                _require(key not in required, "Reviews must be independent")
                downstream.add(key)
            if key in required:
                downstream.add(key)
    return order, steps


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


class _Prepared:
    """Validated structure for a single call. Never cache host receipts or grants."""

    def __init__(self, plan, targets, accepted):
        self.order, self.steps = _validate(plan, targets)
        self.pinned = _digest(["delivery-v1", plan, targets])
        self.bound = accepted is not None
        if self.bound:
            _require(accepted == self.pinned, "Reconcile the original plan and targets before continuing")
        self.identity = _digest(plan)
        self.plan, self.targets = plan, targets


def delivery(plan, targets, receipts, *, control="continue", accepted=None,
             capacity=None, writes=(), duration_ms=None, handoff_ms=None):
    """Return eligible work from a trusted plan and latest receipt per step.

    A binding covers the plan, step, target and direct prerequisite receipts.
    Rechecking evidence invalidates dependent results but not unrelated targets.
    Never repeat a stale write or an uncertain, blocked or running attempt.
    """
    prepared = _Prepared(plan, targets, accepted)
    _check_receipts(prepared, receipts)
    result = _plan(prepared, receipts, control)
    if handoff_ms is not None:
        _require(not prepared.bound and not receipts and not writes
                 and type(capacity) is int and 1 <= capacity <= 4
                 and type(handoff_ms) is int and handoff_ms >= 0,
                 "Estimate handoff only on a fresh draft with one to four slots and no grants")
        estimates = _read_estimates(prepared.steps, duration_ms)
        result["continuation"] = (dict(action=control.upper()) if control != "continue" else
                                  _draft_reads(prepared, result, capacity, estimates, handoff_ms))
        return result
    if capacity is not None:
        result["sessions"] = _session_batch(prepared, receipts, capacity=capacity, control=control,
                                             writes=writes, attempted=(), duration_ms=duration_ms)
    else:
        _require(not writes and not duration_ms, "Supply capacity for session options")
    result["continuation"] = _continuation(prepared, receipts, result, capacity)
    return result


def _draft_reads(prepared, result, capacity=None, estimates=None, handoff_ms=None):
    """Suggest queues for lead-owned reads only. Never edit owners or bind a plan."""
    lead = prepared.plan["owner"]
    reads = [t for t in result["next"] if t["kind"] == "read"]
    fixed = [t for t in reads if t["owner"] != lead]
    local = [t["id"] for t in reads if t["owner"] == lead]
    hint = dict(action="PIN", parallel_reads=[t["id"] for t in fixed])
    if capacity is None:
        return hint

    groups = [local] if local else []
    slots = capacity - len({t["owner"] for t in fixed})
    if len(local) > 1 and slots > 1 and all(k in estimates for k in local):
        costs = {k: estimates[k] for k in local}
        best = sum(costs.values())
        for width in range(2, min(slots, len(local)) + 1):
            queues = read_queues(costs, workers=[str(i) for i in range(width)])
            longest = max(sum(costs[k] for k in group) for group in queues.values())
            elapsed = longest + (width - 1) * handoff_ms
            if elapsed < best:
                best, groups = elapsed, list(queues.values())
    if len(groups) > 1:
        hint["parallel_reads"] = [t["id"] for t in reads]
    hint["read_groups"] = groups
    return hint


def _continuation(prepared, rows, result, capacity, *, exhausted=False, attempted=()):
    """Describe the next host decision. No hint authorizes a launch or retry."""
    status = result["status"]
    if status in ("STOP", "PAUSE"):
        return dict(action=status)
    if not prepared.bound:
        if rows:
            return dict(action="RESTORE")
        return _draft_reads(prepared, result)
    if result["deliverable"]:
        return dict(action="FINISH")
    if exhausted:
        return dict(action="CHECK_LIMIT")

    used, owners, identity = _occupied(prepared, rows)
    if capacity is None:
        # No host slots supplied. Suggest independent reads, never grants.
        candidates = []
        for task in result["next"]:
            owner = identity(task["owner"])
            if task["kind"] == "read" and owner not in owners and task["id"] not in attempted:
                candidates.append(task)
                owners.add(owner)
    else:
        candidates = result.get("sessions", ())
    if candidates:
        return dict(action="PLAN_READS" if capacity is None else "RESERVE",
                    steps=[task["id"] for task in candidates])
    # A running check must not hide unrelated authorized local work. Look up
    # the existing scope before treating a missing session grant as a blocker.
    if capacity is None or used < capacity:
        writes = [t["id"] for t in result["next"]
                  if t["kind"] == "write" and identity(t["owner"]) not in owners]
        if writes:
            return dict(action="CHECK_SCOPE", steps=writes)
    if result["running"]:
        return dict(action="OBSERVE", steps=list(result["running"]))
    reconcile = [k for k, row in result["blocked"].items() if row["reason"] == "RECONCILE"]
    if reconcile:
        return dict(action="RECONCILE", steps=reconcile)
    if result["next"]:
        if capacity == 0:
            return dict(action="CHECK_CAPACITY")
        # A completed host pass never immediately retries a failed observation.
        return dict(action="DIAGNOSE", steps=[t["id"] for t in result["next"]])
    return dict(action="BLOCKED", steps=list(result["blocked"]))


def _check_receipts(prepared, receipts):
    _require(isinstance(receipts, dict) and receipts.keys() <= prepared.steps.keys(),
             "Unexpected delivery receipt")
    for row in receipts.values():
        _inspect(row)


def _plan(prepared, receipts, control, *, allow_write=None):
    _require(control in ("continue", "pause", "stop"), "Invalid control")
    plan, targets = prepared.plan, prepared.targets
    order, steps, identity = prepared.order, prepared.steps, prepared.identity
    passed, waiting, blocked, running, ready = [], {}, {}, {}, []
    busy = set()
    for key in order:
        step = steps[key]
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
        if task["kind"] == "write" and allow_write is not None and not allow_write(task):
            waiting[task["id"]] = ["write outside current session scope"]
        elif target in busy or (task["kind"] == "write" and target in active):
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
                commitment=prepared.pinned, bound=prepared.bound,
                deliverable=status == "COMPLETE" and prepared.bound,
                passed=passed, required=len(order), next=chosen, running=running,
                blocked=blocked, waiting=waiting, evidence="HOST_SUPPLIED")


def read_queues(duration_ms, *, workers, start_gap_ms=0, start_offsets_ms=None):
    """Balance independent reads before pinning their owners. Never launch work.

    Use observed durations and either a uniform gap or per-worker delays.
    An empty queue costs no session. Ties favor the earlier worker.
    """
    _require(isinstance(workers, (list, tuple)) and 1 <= len(workers) <= 4
             and all(map(_text, workers)) and len(set(workers)) == len(workers),
             "Supply one to four distinct available workers")
    _require(isinstance(duration_ms, dict) and duration_ms and all(
        _text(key) and type(ms) is int and ms > 0 for key, ms in duration_ms.items()
    ), "Supply positive integer milliseconds for independent reads")
    _require(type(start_gap_ms) is int and start_gap_ms >= 0, "Invalid start gap")
    if start_offsets_ms is None:
        available = {worker: i * start_gap_ms for i, worker in enumerate(workers)}
    else:
        _require(start_gap_ms == 0 and isinstance(start_offsets_ms, dict)
                 and start_offsets_ms.keys() == set(workers)
                 and all(type(ms) is int and ms >= 0 for ms in start_offsets_ms.values()),
                 "Supply one nonnegative delay per worker instead of a start gap")
        available = {worker: start_offsets_ms[worker] for worker in workers}
    queues = {}
    for key in sorted(duration_ms, key=duration_ms.get, reverse=True):
        owner = min(available, key=available.get)
        queues.setdefault(owner, []).append(key)
        available[owner] += duration_ms[key]
    return queues


def read_window(duration_ms, *, workers, rounds):
    """Plan up to four independent rounds before pinning owners or launching work.

    Keep each queue intact. Assign larger queues to less loaded active workers
    in later rounds, breaking ties in the caller's worker order. The host must
    authorize each round and bind its results separately.
    """
    _require(type(rounds) is int and 1 <= rounds <= 4, "Supply one to four independent rounds")
    first = read_queues(duration_ms, workers=workers)
    costs = {owner: sum(duration_ms[key] for key in queue) for owner, queue in first.items()}
    totals = costs.copy()
    largest = sorted(first, key=costs.get, reverse=True)
    window = [first]
    for _ in range(1, rounds):
        assignment = dict(zip(sorted(totals, key=totals.get), largest, strict=True))
        window.append({owner: first[assignment[owner]].copy() for owner in first})
        for owner, source in assignment.items():
            totals[owner] += costs[source]
    return window


def choose_read_schedule(costs_by_count, *, workers, start_offsets_ms, rounds=1,
                         min_saving_ms=0, observed_us=None, minimum_efficiency_pct=0,
                         handoff_ms=0):
    """Compare measured worker counts for independent reads before intake.

    Workers are ordered by availability, starting with the ready local owner.
    Costs include observed contention at each count. Later rounds can reuse the
    workers after a common barrier. Include common per-round handoff separately
    from worker offsets and service times. Optional complete, matched elapsed
    blocks in microseconds gate each choice before owners are committed.
    """
    _require(type(rounds) is int and rounds > 0 and type(min_saving_ms) is int
             and min_saving_ms >= 0, "Invalid round count or saving threshold")
    _require(isinstance(workers, (list, tuple)) and 1 <= len(workers) <= 4
             and isinstance(costs_by_count, dict) and all(type(n) is int for n in costs_by_count)
             and set(costs_by_count) == set(range(1, len(workers) + 1)),
             "Supply timings for each available worker count")
    _require(isinstance(start_offsets_ms, dict), "Supply observed start delays")
    # Validate the complete inputs before selecting any subset.
    read_queues(costs_by_count[1], workers=workers, start_offsets_ms=start_offsets_ms)
    offsets = [start_offsets_ms[k] for k in workers]
    _require(offsets[0] == 0 and offsets == sorted(offsets),
             "Put the ready worker first and order the others by start delay")
    _require(type(handoff_ms) is int and handoff_ms >= 0, "Invalid handoff time")
    _require(type(minimum_efficiency_pct) is int and 0 <= minimum_efficiency_pct <= 100,
             "Invalid efficiency floor")
    options = {}
    for n in range(1, len(workers) + 1):
        costs = costs_by_count[n]
        _require(isinstance(costs, dict) and costs.keys() == costs_by_count[1].keys(),
                 "Compare the same read IDs at every count")
        group = workers[:n]
        delays = {k: start_offsets_ms[k] for k in group}
        first = read_queues(costs, workers=group, start_offsets_ms=delays)
        if len(first) != n:
            continue  # Do not assume an unused worker will be warm next round.
        repeat = read_queues(costs, workers=group)
        if observed_us is not None and n > 1:
            from .read_capacity import _balance_pairwise
            _balance_pairwise(first, costs, delays)
            _balance_pairwise(repeat, costs, {})
        initial = max(delays[k] + sum(costs[i] for i in first[k]) for k in group)
        later = max(sum(costs[i] for i in queue) for queue in repeat.values())
        elapsed = initial + (rounds - 1) * later + rounds * handoff_ms
        options[n] = dict(count=n, first=first, repeat=repeat, estimated_ms=elapsed)

    def fits(n, current):
        if n not in options:
            return False
        elapsed = options[n]["estimated_ms"]
        return (elapsed + min_saving_ms < options[current]["estimated_ms"]
                and 100 * options[1]["estimated_ms"] >= minimum_efficiency_pct * n * elapsed)

    chosen = 1
    if observed_us is not None:
        from .read_capacity import _compare_counts
        measured = _compare_counts(observed_us, len(workers), minimum_efficiency_pct,
                                   1000 * min_saving_ms, fits)
        chosen = measured["count"]
        options[chosen]["basis"] = "observations_and_estimates"
    else:
        for n in options:
            if fits(n, chosen):
                chosen = n
    return options[chosen]


def compare_read_scaling(baseline, candidate, *, workers):
    """Compare matched (serial_us, parallel_us) blocks using each version's serial total.

    Require faster parallel work, no serial slowdown, higher aggregate efficiency
    and a strict majority of paired efficiency wins.
    """
    _require(type(workers) is int and 2 <= workers <= 4, "Supply two to four workers")
    _require(isinstance(baseline, dict) and isinstance(candidate, dict) and len(baseline) >= 2
             and baseline.keys() == candidate.keys() and all(map(_text, baseline)),
             "Supply at least two matching block IDs")

    def totals(blocks):
        serial = parallel = 0
        for pair in blocks.values():
            _require(isinstance(pair, (list, tuple)) and len(pair) == 2
                     and all(type(t) is int and t > 0 for t in pair),
                     "Supply positive integer serial and parallel microseconds per block")
            serial += pair[0]
            parallel += pair[1]
        return serial, parallel

    base_s, base_p = totals(baseline)
    new_s, new_p = totals(candidate)
    # Retain integer precision for close calls, even when the displayed ratios tie.
    delta = new_s * base_p - base_s * new_p
    wins = sum(candidate[key][0] * parallel > serial * candidate[key][1]
               for key, (serial, parallel) in baseline.items())
    return dict(base_efficiency=base_s / (workers * base_p),
                candidate_efficiency=new_s / (workers * new_p),
                efficiency_delta_pp=100 * delta / (workers * base_p * new_p),
                serial_saving_pct=100 * (base_s - new_s) / base_s,
                parallel_saving_pct=100 * (base_p - new_p) / base_p,
                paired_efficiency_wins=wins,
                improved=delta > 0 and new_p < base_p and new_s <= base_s and 2 * wins > len(baseline))


def run_checks(plan, targets, receipts, *, observe, save, control, report=None, accepted=None,
               worker=None):
    """Run ready *read-only* checks once per call, even after progress reports.

    The caller provides trusted code for one observation and durable receipt
    storage. No writes, dispatch of input text, polling or automatic retries.
    For a pinned independent read plan, a worker may drain only its own queue.
    The host reserves that queue and merges receipts by step under one integrator.
    Unexpected callback errors propagate. Blocked work needs a host decision.
    """
    from copy import deepcopy

    attempted = set()
    original = commitment(plan, targets) if accepted is None else accepted
    if worker is not None:
        _require(accepted is not None and commitment(plan, targets) == accepted and _text(worker),
                 "Pin the worker assignment first")
        _, steps = _validate(plan, targets)
        owned = {key for key, step in steps.items() if step["owner"] == worker}
        _require(owned and all(step["kind"] == "read" and not step["after"]
                               for step in steps.values()), "Expected assigned independent reads")

    def busy():
        return worker is not None and any(
            key in receipts and receipts[key]["state"] in ("RUNNING", "UNCERTAIN")
            for key in owned
        )

    while True:
        signal = control()
        _require(commitment(plan, targets) == original, "Reconcile the original plan and targets")
        result = delivery(plan, targets, receipts, control=signal, accepted=accepted)
        checks = [t for t in result["next"] if t["kind"] == "read" and t["id"] not in attempted]
        if busy():
            return result
        if worker is not None:
            checks = [t for t in checks if t["id"] in owned and t["reason"] == "NOT_RUN"]
        if not checks:
            if attempted and result["continuation"]["action"] == "PLAN_READS":
                result["continuation"] = _continuation(
                    _Prepared(plan, targets, accepted), receipts, result, None, attempted=attempted)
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
        if busy():
            return current
        if task not in current["next"]:
            continue
        reply = observe(deepcopy(task))
        _require(isinstance(reply, (list, tuple)) and len(reply) == 2, "Invalid observation shape")
        state, evidence = reply
        _require(commitment(plan, targets) == original, "Intake changed during observation")
        _require(task in delivery(plan, targets, receipts, accepted=accepted)["next"],
                 "Receipt changed during observation")
        row = dict(binding=task["binding"], state=state, evidence=evidence)
        _inspect(row)
        _require(save(key, deepcopy(row)) == row, "Receipt readback mismatch")
        receipts[key] = row
        attempted.add(key)


def session_batch(plan, targets, receipts, *, accepted, capacity, control="continue",
                  writes=(), attempted=(), duration_ms=None):
    """Select independent assignments, starting longer measured reads first.

    Host estimates affect dispatch order only. They cannot change the accepted
    plan, make a task eligible or serve as evidence that work has started.
    """
    return _session_batch(_Prepared(plan, targets, accepted), receipts, capacity=capacity,
                          control=control, writes=writes, attempted=attempted, duration_ms=duration_ms)


def _occupied(prepared, receipts):
    busy = {key for key, row in receipts.items() if row["state"] in ("RUNNING", "UNCERTAIN")}
    # Legacy plans retain exact owner identities. Review plans reject aliases.
    identity = str.casefold if "review" in prepared.plan else str
    return len(busy), {identity(prepared.steps[key]["owner"]) for key in busy}, identity


def _read_estimates(steps, duration_ms):
    estimates = {} if duration_ms is None else duration_ms
    _require(isinstance(estimates, dict) and all(
        _text(key) and key in steps and steps[key]["kind"] == "read"
        and type(value) is int and value > 0 for key, value in estimates.items()
    ), "Supply positive integer milliseconds for exact read step IDs")
    return estimates


def _session_batch(prepared, receipts, *, capacity, control, writes, attempted, duration_ms):
    _require(prepared.bound and type(capacity) is int and 0 <= capacity <= 4,
             "Pin the intake and supply zero to four available session slots")
    steps = prepared.steps
    estimates = _read_estimates(steps, duration_ms)
    _require(isinstance(writes, (list, tuple, set, frozenset)) and
             all(_text(k) and k in steps and steps[k]["kind"] == "write" for k in writes),
             "Authorize isolated write steps by exact ID")
    _check_receipts(prepared, receipts)
    used, owners, identity = _occupied(prepared, receipts)
    result = _plan(prepared, receipts, control, allow_write=lambda task:
                   task["id"] in writes and identity(task["owner"]) not in owners and task["id"] not in attempted)
    free = capacity - used
    if free <= 0:
        return []
    batch = []
    for task in result["next"]:
        owner = identity(task["owner"])
        if owner in owners or task["id"] in attempted:
            continue
        batch.append(task)
        owners.add(owner)
        if len(batch) == free and (not estimates or capacity == 1):
            return batch
    # Preserve the first task per owner, unknown positions and write order.
    # Rank before truncating so a long read beyond the window can start now.
    positions = [i for i, task in enumerate(batch) if task["id"] in estimates]
    ranked = sorted((batch[i] for i in positions), key=lambda t: estimates[t["id"]], reverse=True)
    for index, task in zip(positions, ranked):
        batch[index] = task
    return batch[:free]


def run_sessions(plan, targets, *, accepted, capacity, read, save, control, dispatch,
                 writes=(), max_calls=None, duration_ms=None, reserve_reads=False):
    """Run independent sessions through a trusted host, refilling slots as they finish.

    The host owns authorization, isolated targets, worker lifecycle and evidence
    verification. With reserve_reads, adjacent ready reads share one durable
    reservation. Only the lead compares and swaps the complete receipt store.
    No shell or model is invoked by this adapter. A reservation survives a crash.
    """
    from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
    from copy import deepcopy

    _require(max_calls is None or type(max_calls) is int and max_calls >= 0,
             "Expected a nonnegative session call limit")
    _require(type(reserve_reads) is bool, "Expected a boolean read reservation mode")
    # Capture authority before the first host callback. Keep the private graph
    # separate from the live inputs, including lists that JSON pins as arrays.
    _require(isinstance(writes, (list, tuple, set, frozenset)), "Supply approved write IDs")
    grants = tuple(writes)
    prepared = _Prepared(deepcopy(plan), deepcopy(targets), accepted)
    _require(prepared.bound, "Pin the intake before running sessions")
    estimates = deepcopy(duration_ms)
    rows = deepcopy(read())
    attempted, active = set(), {}
    stopped = None

    def check():
        _require(read() == rows and prepared.plan == plan and prepared.targets == targets,
                 "Reconcile changed intake or session receipts before continuing")
        _require(tuple(writes) == grants, "Reconcile changed write grants")

    def persist(new):
        nonlocal rows
        check()
        _require(save(deepcopy(rows), deepcopy(new)) is True and read() == new,
                 "Session reservation conflict or readback mismatch")
        rows = new

    def signal():
        nonlocal stopped
        if stopped is None:
            value = control()
            _require(value in ("continue", "pause", "stop"), "Invalid session control")
            if value != "continue":
                stopped = value
        return stopped or "continue"

    def settle(future, task):
        try:
            reply = future.result()
            _require(isinstance(reply, (list, tuple)) and len(reply) == 2, "Invalid response shape")
            state, evidence = reply
            _require(state in ("PASS", "FAIL", "BLOCKED", "UNCERTAIN", "UNVERIFIED")
                     and _text(evidence), "Invalid session result")
        except Exception:
            # Do not copy private exception text or infer that a launch failed.
            state, evidence = "UNCERTAIN", "Reconcile the reserved session and its effects"
        row = dict(binding=task["binding"], state=state, evidence=evidence)
        persist({**rows, task["id"]: row})

    with ThreadPoolExecutor(max_workers=4) as pool:
        interruption = None
        while True:
            if interruption is not None and not active:
                raise interruption
            status = signal()
            check()
            batch = _session_batch(prepared, rows, capacity=capacity, control=status,
                                   writes=grants, attempted=attempted, duration_ms=estimates)
            if (batch and (max_calls is None or len(attempted) < max_calls)
                    and not any(job.done() for job in active)):
                wave = batch[:1]
                if reserve_reads and batch[0]["kind"] == "read":
                    limit = len(batch) if max_calls is None else max_calls - len(attempted)
                    for task in batch[1:limit]:
                        if task["kind"] != "read":
                            break
                        wave.append(task)
                prior = rows
                pending = {}
                for task in wave:
                    pending[task["id"]] = dict(
                        binding=task["binding"], state="RUNNING",
                        evidence="Reserved for " + task["owner"] + ". Verify start before retry.")
                persist({**rows, **pending})
                submitted = {}
                for task in wave:
                    if signal() != "continue":
                        # Only unsubmitted slots are known safe to restore.
                        persist({**prior, **submitted})
                        break
                    check()
                    if reserve_reads and any(job.done() for job in active):
                        # A completed result can block a sibling on this target.
                        # Settle it before selecting any still-unsent work.
                        persist({**prior, **submitted})
                        break
                    active[pool.submit(dispatch, deepcopy(task))] = task
                    key = task["id"]
                    attempted.add(key)
                    submitted[key] = pending[key]
            elif active:
                done, _ = wait(active, return_when=FIRST_COMPLETED)
                for future in done:
                    try:
                        settle(future, active.pop(future))
                    except (KeyboardInterrupt, SystemExit) as exc:
                        # Keep the interrupted reservation. Collect unaffected siblings.
                        stopped, interruption = "stop", exc
            else:
                # _session_batch checked these same rows after the final host read.
                result = _plan(prepared, rows, status)
                result["continuation"] = _continuation(
                    prepared, rows, result, capacity,
                    exhausted=bool(batch) and max_calls is not None and len(attempted) >= max_calls)
                result["calls_used"] = len(attempted)
                return result
