"""Replayable goal coordination. Only the host can dispatch, write or observe."""
import hashlib
import json
import math
import re
from collections import Counter
from copy import deepcopy
from operator import gt, lt
from statistics import median

from .verification import ROLE_NAMES, _names, checked_outcomes


PROMPTS = {
    "function": "Identify the required outcome, failure paths and behavior to preserve or prohibit.",
    "future": "Identify a foreseeable change, its trigger and the smallest preparation. Defer extra features.",
    "performance": "Identify the bottleneck, representative workload, budget and counter-metric.",
    "design": "Walk the user path including focus changes, narrow views, accessibility and recovery.",
}
PEER = dict(zip(ROLE_NAMES, ROLE_NAMES[1:] + ROLE_NAMES[:1]))


def _require(ok, reason):
    if not ok:
        raise ValueError(reason)


def _fields(obj, names):
    _require(isinstance(obj, dict) and obj.keys() == set(names), "Unexpected or missing fields")


def _text(value):
    return isinstance(value, str) and value.strip() == value and bool(value)


def _source(value):
    return _text(value) and re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", value) is not None


def _bytes(value):
    return json.dumps(value, sort_keys=True, allow_nan=False, separators=(",", ":")).encode("ascii")


def _digest(value):
    return hashlib.sha256(_bytes(value)).hexdigest()


def _number(value):
    return type(value) in (int, float) and 0 <= value <= 1e300 and math.isfinite(value)


def _samples(values):
    _require(isinstance(values, list) and len(values) >= 3 and all(map(_number, values)),
             "Need at least three finite nonnegative samples")
    return median(values)


def _validate(brief, watch, learning):
    keys = {"project", "goal", "base", "scope", "mode", "checks", "metrics"}
    _require(isinstance(brief, dict), "Missing brief")
    if brief.get("mode") == "adaptive":
        keys.add("specialists")
        roles = brief.get("specialists")
        _require(isinstance(roles, list) and all(r in ROLE_NAMES for r in roles)
                 and len(roles) == len(set(roles)), "Expected distinct authorized specialist roles")
    _fields(brief, keys if brief.get("metrics") else keys | {"no_metrics"})
    _require(_source(brief["base"]) and _text(brief["project"]) and _text(brief["goal"])
             and brief["mode"] in ("team", "single", "adaptive"), "Invalid task identity or mode")
    scope = brief["scope"]
    _require(isinstance(scope, list) and scope and all(map(_text, scope))
             and len(set(scope)) == len(scope) and all(
                 "\\" not in path and "\0" not in path and ":" not in path
                 and not {"", ".", ".."}.intersection(path.split("/")) for path in scope),
             "Expected distinct relative paths")
    checks, metrics = brief["checks"], brief["metrics"]
    _require(isinstance(checks, dict) and checks and isinstance(metrics, dict)
             and not checks.keys() & metrics.keys() and all(map(_text, [*checks, *metrics]))
             and (metrics or _text(brief["no_metrics"])), "Specify checks and budgets or justify omission")
    contracts = {}
    for key, spec in checks.items():
        _fields(spec, ("role", "kind", "expect", "preserve"))
        _require(spec["role"] in ROLE_NAMES and spec["kind"] in ("unit", "test", "render", "interaction")
                 and type(spec["preserve"]) is bool and _text(spec["expect"]), "Invalid check")
        if spec["kind"] == "unit":
            _require(_names([key]) and len(brief["base"]) == 40, "Expected a Git base and unit ID")
        contracts[key] = _digest(spec)
    for key, spec in metrics.items():
        _fields(spec, ("unit", "workload", "limit", "direction", "baseline"))
        _require(_text(spec["unit"]) and _text(spec["workload"]) and _number(spec["limit"])
                 and spec["direction"] in ("lower", "higher"), "Invalid metric")
        if spec["baseline"] != []:
            _samples(spec["baseline"])
        contracts[key] = _digest({k: v for k, v in spec.items() if k != "baseline"})
    if watch is not None:
        names = {"project", "base", "contracts"}
        if learning and isinstance(watch, dict) and "learning" in watch:
            names.add("learning")
        _fields(watch, names)
        _require((watch["project"], watch["base"]) == (brief["project"], brief["base"])
                 and isinstance(watch["contracts"], dict)
                 and all(contracts.get(k) == v and k in contracts for k, v in watch["contracts"].items()),
                 "Reconcile stale, missing or changed regression obligations")
    return contracts


def _feedback(learning, brief, contracts, watch):
    """Read up to three reviewed transitions for the same work and checks."""
    _fields(learning, ("series", "watch_sha256"))
    _require(_text(learning["series"]), "Name a comparable task series")
    pin = _digest(watch) if watch is not None else None
    _require(learning["watch_sha256"] == pin, "Expected the independently pinned watch")
    scope = _digest(["review-v1", learning["series"], brief["project"], brief["mode"],
                     sorted(brief["scope"]), contracts])
    window = []
    if watch is not None and "learning" in watch:
        saved = watch["learning"]
        _fields(saved, ("scope", "window"))
        window = saved["window"]
        _require(saved["scope"] == scope and isinstance(window, list) and 1 <= len(window) <= 3,
                 "Incomparable or invalid review history")
        seen = set()
        expected = brief["base"]
        for row in reversed(window):
            _fields(row, ("base", "candidate", "repaired", "regressed"))
            _require(row["candidate"] == expected and _source(row["base"])
                     and len(row["base"]) == len(expected) and expected not in seen,
                     "Disconnected or repeated review")
            seen.add(expected)
            expected = row["base"]
            for name, allowed in (("repaired", watch["contracts"]), ("regressed", brief["metrics"])):
                keys = row[name]
                _require(isinstance(keys, list) and all(map(_text, keys))
                         and keys == sorted(set(keys)) and set(keys) <= allowed.keys(),
                         "Unrecognized review evidence")
        _require(expected not in seen, "Review history contains a cycle")

    # Repeated corrections take precedence over within-budget trade-offs.
    repeated = {}
    for name in ("repaired", "regressed"):
        counts = Counter(key for row in window for key in row[name])
        for key in sorted(counts, key=lambda k: (-counts[k], k)):
            if counts[key] >= 2:
                repeated.setdefault(key, dict(signal=name, occurrences=counts[key]))
    return dict(scope=scope, window=window), repeated


def _unit_plan(brief, change, reviews, chain):
    """Project only the unit obligations onto the scoped Python audit."""
    groups = {r: [] for r in ROLE_NAMES}
    for key, spec in sorted(brief["checks"].items()):
        if spec["kind"] == "unit":
            groups[spec["role"]].append(key)
    if not any(groups.values()):
        return None
    findings = [dict(id=role, role=role, reviewed_by=PEER[role], mandatory=bool(ids),
                     conflict_open=False, decision="accepted" if ids else "deferred",
                     rationale=change["decisions"][role]["reason"] + " / " + reviews[PEER[role]]["reason"]
                     + " / " + chain,
                     proof=ids) for role, ids in groups.items()]
    plan = dict(base=brief["base"], commit=change["candidate"], changed_paths=change["paths"],
                goal=brief["goal"], findings=findings)
    data = _bytes(plan)
    _require(len(data) <= 1_048_576, "Unit review exceeds 1 MiB")
    return {"json": data.decode("ascii"), "sha256": hashlib.sha256(data).hexdigest()}


def _observe(brief, change, plan, observed):
    candidate = change["candidate"]
    _fields(observed, {"candidate", "checks", "metrics"} | ({"audit"} if plan else set()))
    _require(observed["candidate"] == candidate, "Stale observation")
    checks = brief["checks"]
    units = {k for k, v in checks.items() if v["kind"] == "unit"}
    _fields(observed["checks"], checks.keys() - units)
    _fields(observed["metrics"], brief["metrics"])
    failed, unknown, scores = [], [], {}
    if units:
        receipt = observed["audit"]
        _require(isinstance(receipt, dict) and receipt.get("base") == brief["base"]
                 and receipt.get("changed_paths") == change["paths"], "Wrong audit scope")
        outcomes = checked_outcomes(receipt, candidate)
        binding = receipt.get("role_review")
        findings = []
        for row in json.loads(plan["json"])["findings"]:
            findings.append({**{k: row[k] for k in ("id", "role", "reviewed_by", "decision")},
                             "proof": {k: outcomes.get(k) for k in row["proof"]}})
        _require(isinstance(binding, dict) and binding.get("sha256") == plan["sha256"]
                 and binding.get("findings") == findings and binding.get("provenance") == "UNVERIFIED"
                 and units.issubset(receipt["required_tests"])
                 and binding.get("status") == ("CONSISTENT" if receipt["exit"] == 0 else "BLOCKED"),
                 "Wrong unit review or missing required case")
        failed.extend(k for k in sorted(units) if outcomes[k] in ("FAIL", "ERROR"))
        unknown.extend(k for k, v in outcomes.items()
                       if v != "PASS" and (k not in units or v not in ("FAIL", "ERROR")))
    for key, row in sorted(observed["checks"].items()):
        _fields(row, ("kind", "status", "ref"))
        _require(row["kind"] == checks[key]["kind"] and _text(row["ref"])
                 and row["status"] in ("PASS", "FAIL", "NOT_RUN", "UNVERIFIED", "BLOCKED"),
                 "Wrong evidence kind, reference or status")
        if row["status"] != "PASS":
            (failed if row["status"] == "FAIL" else unknown).append(key)
    for key, row in sorted(observed["metrics"].items()):
        spec = brief["metrics"][key]
        _fields(row, ("unit", "workload", "samples", "ref"))
        _require(_text(row["ref"]) and all(row[k] == spec[k] for k in ("unit", "workload")),
                 "Incomparable measurements")
        if row["samples"] == []:
            unknown.append(key)
            continue
        after = _samples(row["samples"])
        before = _samples(spec["baseline"]) if spec["baseline"] else None
        worse = gt if spec["direction"] == "lower" else lt
        scores[key] = dict(before=before, after=after, unit=spec["unit"], limit=spec["limit"],
                           regressed=None if before is None else worse(after, before))
        if worse(after, spec["limit"]):
            failed.append(key)
    return dict(candidate=candidate, failed=failed, unknown=unknown, metrics=scores)


def orchestrate(request, *, explain=False):
    """Return the next batch or result. Optionally trace disagreements without changing task IDs."""
    _require(isinstance(request, dict) and "brief" in request
             and request.keys() <= {"brief", "watch", "replies", "learning"}, "Expected one goal request")
    brief, watch, replies = request["brief"], request.get("watch"), request.get("replies", {})
    learning = "learning" in request
    contracts = _validate(brief, watch, learning)
    _require(isinstance(replies, dict), "Expected replies by task ID")
    team = brief["mode"] == "team"
    adaptive = brief["mode"] == "adaptive"
    actors, used, history = {}, set(), []
    focus = set(watch["contracts"]) if watch else set()
    focus.update(k for k, spec in brief["checks"].items() if spec["preserve"])
    state = dict(mode=brief["mode"], history=history, completion="NOT_RUN", provenance="UNVERIFIED")
    chain = _digest(["goal-v1", brief, watch])
    repeated = {}
    if learning:
        memory, repeated = _feedback(request["learning"], brief, contracts, watch)
        chain = _digest([chain, request["learning"]])

    def batch(stage, assignments, specialist=None):
        nonlocal chain
        answers, missing = {}, []
        for role, context in assignments.items():
            worker = "specialist" if role == specialist else "primary"
            slot = worker if adaptive else role
            task = _digest([chain, stage, role, context])
            if task not in replies:
                item = dict(id=task, role=role, context=context)
                if adaptive:
                    item["worker"] = worker
                missing.append(item)
                continue
            used.add(task)
            answer = replies[task]
            _require(isinstance(answer, dict) and _text(answer.get("actor")), "Missing actor")
            actor = answer["actor"]
            _require(actors.setdefault(slot, actor) == actor, "Changed actor")
            row = {k: v for k, v in answer.items() if k != "actor"}
            # Validate partial multi-role batches before they enter a durable checkpoint.
            if stage == "propose":
                _fields(row, ("proposal", "risk"))
                _require(all(map(_text, row.values())), "Expected a proposal and risk")
            elif stage == "challenge":
                _fields(row, ("verdict", "reason"))
                _require(row["verdict"] in ("agree", "amend", "block") and _text(row["reason"]),
                         "Invalid review")
            elif stage == "diagnose":
                _fields(row, ("cause", "fix"))
                _require(all(map(_text, row.values())), "Diagnose before revising")
            answers[role] = row
        _require(not actors or len(set(actors.values())) == (len(actors) if team or adaptive else 1),
                 "Actor identities disagree with requested mode")
        if missing:
            state.update(status="NEEDS_INPUT", stage=stage, tasks=missing)
            return None
        chain = _digest([chain, stage, actors, answers])
        return answers

    def finish(status=None):
        _require(replies.keys() == used, "Unknown, stale or premature reply")
        if status:
            state.update(status=status, watch=dict(project=brief["project"], base=history[-1]["candidate"],
                                                   contracts={k: contracts[k] for k in sorted(focus)}))
            if learning and status == "REVIEWED":
                row = dict(base=brief["base"], candidate=history[-1]["candidate"],
                           repaired=sorted(history[0]["failed"]),
                           regressed=sorted(k for k, v in history[-1]["metrics"].items() if v["regressed"]))
                state["watch"]["learning"] = dict(scope=memory["scope"], window=memory["window"][-2:] + [row])
                state["watch_sha256"] = _digest(state["watch"])
                state["recurred"] = sorted(k for k, signal in repeated.items()
                                           if k in row[signal["signal"]])
        return state

    def owner(key):
        return brief["checks"][key]["role"] if key in brief["checks"] else "performance"

    assignments = {r: dict(prompt=PROMPTS[r], priority=sorted(
        k for k in focus if owner(k) == r)) for r in ROLE_NAMES}
    if learning:
        first = list(repeated)
        state["guidance"] = dict(samples=len(memory["window"]), signals=repeated, check_first=first,
                                 consult=owner(first[0]) if first else None)
        for role, task in assignments.items():
            task["check_first"] = [k for k in first if owner(k) == role]
    proposals = batch("propose", assignments)
    if proposals is None:
        return finish()
    reviews = batch("challenge", {PEER[r]: dict(target=r, proposal=proposals[r]) for r in ROLE_NAMES})
    if reviews is None:
        return finish()
    if explain:
        state["disputes"] = {
            role: dict(proposal=proposals[role], reviewer=peer, review=reviews[peer], attempts=[])
            for role, peer in PEER.items() if reviews[peer]["verdict"] != "agree"
        }
    blockers = [r for r, v in reviews.items() if v["verdict"] == "block"]
    if blockers:
        state.update(status="HOLD", blockers=blockers)
        return finish()
    context = dict(proposals=proposals, reviews=reviews)
    for attempt in range(2):
        changes = batch("revise" if attempt else "implement", {"function": context})
        if changes is None:
            return finish()
        change = changes["function"]
        _fields(change, ("candidate", "paths", "decisions"))
        _fields(change["decisions"], ROLE_NAMES)
        candidate, paths = change["candidate"], change["paths"]
        _require(_source(candidate) and len(candidate) == len(brief["base"]) and candidate != brief["base"]
                 and all(candidate != row["candidate"] for row in history), "Need a fresh candidate")
        _require(isinstance(paths, list) and paths and all(map(_text, paths))
                 and sorted(set(paths)) == paths and set(paths) <= set(brief["scope"]), "Invalid change scope")
        covered = {owner(k) for k in contracts}
        for role, row in change["decisions"].items():
            _fields(row, ("decision", "reason"))
            _require(_text(row["reason"]) and row["decision"] in ("apply", "defer", "reject")
                     and (row["decision"] != "apply" or role in covered and role != "future"),
                     "An applied proposal needs a check. Keep speculative features deferred.")
        if learning:
            _require(all(candidate not in (r["base"], r["candidate"]) for r in memory["window"]),
                     "Replayed candidate in review history")
        plan = _unit_plan(brief, change, reviews, chain)
        if explain:
            for role, dispute in state["disputes"].items():
                dispute["attempts"].append(dict(candidate=candidate, decision=change["decisions"][role],
                                                evidence=None))
        verification = dict(change=change, unit_plan=plan)
        if learning:
            verification["check_first"] = first
        observations = batch("verify", {"design": verification})
        if observations is None:
            return finish()
        result = _observe(brief, change, plan, observations["design"])
        if explain:
            observed = observations["design"]
            for role, dispute in state["disputes"].items():
                evidence = {}
                for key in sorted(k for k in contracts if owner(k) == role):
                    if key in brief["metrics"]:
                        evidence[key] = dict(ref=observed["metrics"][key]["ref"], score=result["metrics"].get(key))
                    elif key in observed["checks"]:
                        evidence[key] = observed["checks"][key]
                    else:
                        evidence[key] = dict(plan_sha256=plan["sha256"], status=observed["audit"]["outcomes"][key])
                dispute["attempts"][-1]["evidence"] = evidence
        history.append(result)
        focus.update(result["failed"])
        if result["unknown"]:
            return finish("HOLD")
        if not result["failed"]:
            return finish("REVIEWED")
        if attempt:
            return finish("HOLD")
        affected = sorted(set(map(owner, result["failed"])))
        assignments = {r: result for r in affected}
        specialist = None
        if adaptive:
            # A historical warning alone must never create a new worker.
            specialist = next((owner(k) for k, signal in repeated.items()
                               if signal["signal"] == "repaired" and k in result["failed"]
                               and owner(k) in brief["specialists"]), None)
            if specialist:
                keys = [k for k in result["failed"] if owner(k) == specialist]
                assignments[specialist] = dict(
                    candidate=candidate, failed=keys,
                    checks={k: brief["checks"][k] for k in keys if k in brief["checks"]},
                    metrics={k: result["metrics"][k] for k in keys if k in result["metrics"]})
        advice = batch("diagnose", assignments, specialist)
        if advice is None:
            return finish()
        context = dict(previous=change, observations=result, advice=advice)


def _next_tasks(result):
    tasks = result["tasks"]
    if result["mode"] == "adaptive":
        return [t for t in tasks if t["worker"] == "primary"] or tasks
    return tasks


def _check_workers(review_workers):
    _require(type(review_workers) is int and 1 <= review_workers <= len(ROLE_NAMES),
             f"Expected 1 to {len(ROLE_NAMES)} review workers")


def _width(result, tasks, review_workers, remaining):
    if result["mode"] != "team" or result["stage"] not in ("propose", "challenge"):
        return 1
    return min(review_workers, len(tasks), remaining if remaining is not None else review_workers)


def _dispatch(dispatch, stage, tasks, width):
    if width == 1:
        return dispatch(stage, tasks)
    from concurrent.futures import ThreadPoolExecutor

    def review(group):
        ids = {t["id"] for t in group}
        replies = dispatch(stage, deepcopy(group))
        _require(isinstance(replies, dict) and replies.keys() <= ids, "Unexpected role response")
        return replies

    # Keep role groups disjoint. Join the whole batch even on failure before returning control.
    groups = [tasks[i::width] for i in range(width)]
    with ThreadPoolExecutor(max_workers=width) as pool:
        answers = {key: value for part in pool.map(review, groups) for key, value in part.items()}
    return {t["id"]: answers[t["id"]] for t in tasks if t["id"] in answers}


def drive(request, dispatch, *, max_calls=None, review_workers=1):
    """Opt in only with a thread-safe, authorized read-only team review callback."""
    _check_workers(review_workers)
    _require(max_calls is None or type(max_calls) is int and max_calls >= 0,
             "Expected a nonnegative integer call budget")
    calls = 0

    def report(result):
        if max_calls is not None:
            result["calls_used"] = calls
        return result

    result = orchestrate(request)
    while True:
        if result["status"] != "NEEDS_INPUT":
            return report(result)
        if calls == max_calls:
            result["pause"] = "CALL_LIMIT"
            return report(result)
        tasks = _next_tasks(result)
        pending = {t["id"] for t in tasks}
        width = _width(result, tasks, review_workers, None if max_calls is None else max_calls - calls)
        calls += width
        answers = _dispatch(dispatch, result["stage"], tasks, width)
        _require(isinstance(answers, dict) and answers.keys() <= pending, "Unexpected task response")
        if width > 1:
            result = orchestrate(dict(request, replies={**request.get("replies", {}), **answers}))
        request.setdefault("replies", {}).update(answers)
        if width == 1:
            result = orchestrate(request)
        if answers.keys() != pending:
            return report(result)


def drive_saved(initial, dispatch, *, read, save, start_calls=None, resolution=None, review_workers=1):
    """As drive, reserving all callbacks before dispatch through a trusted atomic store."""
    _check_workers(review_workers)
    _require(isinstance(initial, dict) and "replies" not in initial, "Supply the original input without replies")
    initial = deepcopy(initial)
    state = deepcopy(read())
    if state is None:
        _require(start_calls is not None, "Missing checkpoint on resume")
        state = dict(source=_digest(initial), limit=start_calls, used=0, replies={}, pending=None)
    else:
        _require(start_calls is None, "Cannot reset an existing task")
    _fields(state, ("source", "limit", "used", "replies", "pending"))
    _require(state["source"] == _digest(initial) and type(state["limit"]) is int
             and type(state["used"]) is int and 0 <= state["used"] <= state["limit"]
             and isinstance(state["replies"], dict), "Invalid checkpoint or changed request")
    _require(resolution is None or state["pending"] is not None, "No pending effect to resolve")

    def persist(old, new):
        _require(save(deepcopy(old), deepcopy(new)) is True and _digest(read()) == _digest(new),
                 "Checkpoint conflict or readback mismatch. Reconcile before continuing.")

    if start_calls is not None:
        orchestrate(initial)
        persist(None, state)
    partial = False
    while True:
        request = dict(initial, replies=state["replies"])
        result = orchestrate(request)
        result.update(calls_used=state["used"], calls_left=state["limit"] - state["used"])
        if result["status"] != "NEEDS_INPUT" or partial:
            _require(state["pending"] is None, "Unexpected pending effect")
            return result
        tasks = _next_tasks(result)
        ids = [t["id"] for t in tasks]
        pending = state["pending"]
        if pending is not None:
            _require(pending == ids and state["used"] > 0, "Pending batch changed")
            ticket = _digest(state)
            if resolution is None:
                # Do not return runnable tasks until the host reconciles the uncertain effect.
                return dict(status="HOLD", pause="RECONCILE", ticket=ticket, pending=ids,
                            stage=result["stage"], calls_used=state["used"], calls_left=result["calls_left"],
                            completion="NOT_RUN", provenance="UNVERIFIED")
            _fields(resolution, ("ticket", "answers"))
            _require(ticket == resolution["ticket"], "Stale resolution")
            answers = resolution["answers"]
            resolution = None
        else:
            if result["calls_left"] == 0:
                result["pause"] = "CALL_LIMIT"
                return result
            width = _width(result, tasks, review_workers, result["calls_left"])
            reserved = dict(state, used=state["used"] + width, pending=ids)
            persist(state, reserved)
            state = reserved
            answers = _dispatch(dispatch, result["stage"], deepcopy(tasks), width)
        _require(isinstance(answers, dict) and answers.keys() <= set(ids), "Unexpected task response")
        settled = dict(state, pending=None, replies={**state["replies"], **deepcopy(answers)})
        orchestrate(dict(initial, replies=settled["replies"]))
        persist(state, settled)
        state = settled
        partial = len(answers) < len(ids)
