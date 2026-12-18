"""Exercise the goal loop without a model provider or any network calls."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import unittest

from Agent_Harness.orchestration import orchestrate


def goal():
    return dict(brief=dict(
        project="panel", goal="Speed up refresh without restoring the removed progress bar",
        scope=["panel.py"], base="a" * 40, mode="team",
        checks={"refresh": dict(role="function", kind="test", expect="Rows reload", preserve=False),
                "no-bar": dict(role="design", kind="render", expect="No progress bar", preserve=True),
                "focus": dict(role="design", kind="interaction", expect="Reopen from another app", preserve=False)},
        metrics={"latency": dict(unit="ms", workload="warm 1k", direction="lower", limit=8, baseline=[9, 10, 12]),
                 "rate": dict(unit="Hz", workload="warm 1k", direction="higher", limit=30, baseline=[60]*3)}),
        replies={})


def answer(request, task, **values):
    actor = task["role"] if request["brief"]["mode"] == "team" else "one"
    request["replies"][task["id"]] = dict(actor=actor, **values)


def prepare(request):
    for task in orchestrate(request)["tasks"]:
        answer(request, task, proposal="Keep current behavior", risk="Old markup could return")
    for task in orchestrate(request)["tasks"]:
        answer(request, task, verdict="amend", reason="Check visible controls after refresh")


def change(request, ref):
    stage = orchestrate(request)
    roles = ("function", "future", "performance", "design")
    covered = {v["role"] for v in request["brief"]["checks"].values()}
    if request["brief"]["metrics"]:
        covered.add("performance")
    answer(request, stage["tasks"][0], candidate=ref, paths=request["brief"]["scope"],
           decisions={r: dict(decision="apply" if r in covered and r != "future" else "defer",
                              reason="Retain only the reviewed features") for r in roles})
    return orchestrate(request)["tasks"][0]


def observe(request, ref="b" * 40, ms=8, status="PASS"):
    task = change(request, ref)
    checks = {k: dict(kind=v["kind"], ref="run-1", status=status if k == "no-bar" else "PASS")
              for k, v in request["brief"]["checks"].items()}
    metrics = dict(latency=dict(unit="ms", workload="warm 1k", samples=[ms, ms, 100], ref="benchmark"),
                   rate=dict(unit="Hz", workload="warm 1k", samples=[29, 36, 40], ref="benchmark"))
    answer(request, task, candidate=ref, checks=checks, metrics=metrics)
    return request["replies"][task["id"]]


class GoalTests(unittest.TestCase):
    def test_only_unfinished_work_and_cross_review(self):
        request = goal()
        tasks = orchestrate(request)["tasks"]
        self.assertEqual(len(tasks), 4)
        answer(request, tasks[2], proposal="Index once", risk="Extra memory")
        self.assertEqual(orchestrate(request)["tasks"], tasks[:2] + tasks[3:])
        for task in reversed(orchestrate(request)["tasks"]):
            answer(request, task, proposal="Keep layout", risk="Narrow width")
        review = orchestrate(request)
        self.assertEqual(review["stage"], "challenge")
        for task in review["tasks"]:
            self.assertNotEqual(task["context"]["target"], task["role"])
            answer(request, task, verdict="block" if task["role"] == "future" else "agree",
                   reason="Check scope")
        self.assertEqual(orchestrate(request)["blockers"], ["future"])
        self.assertNotIn("tasks", orchestrate(request))

    def test_identity_conflicts_and_late_answers(self):
        request = goal()
        prepare(request)
        roles = list(request["replies"].values())
        roles[0]["actor"] = roles[1]["actor"]
        with self.assertRaises(ValueError):
            orchestrate(request)
        request = goal()
        prepare(request)
        request["brief"]["goal"] = "A different goal"
        with self.assertRaises(ValueError):
            orchestrate(request)
        request = goal()
        prepare(request)
        observe(request)
        next(iter(request["replies"].values()))["risk"] = "Changed after review"
        with self.assertRaises(ValueError):
            orchestrate(request)

    def test_single_is_disclosed_and_no_runtime_verdict(self):
        request = goal()
        request["brief"]["mode"] = "single"
        prepare(request)
        observe(request)
        result = orchestrate(request)
        self.assertEqual((result["mode"], result["status"], result["completion"], result["provenance"]),
                         ("single", "REVIEWED", "NOT_RUN", "UNVERIFIED"))
        metrics = result["history"][0]["metrics"]
        self.assertEqual(metrics["latency"]["after"], 8)
        self.assertTrue(metrics["rate"]["regressed"])
        self.assertFalse(metrics["latency"]["regressed"])
        self.assertEqual(set(result["watch"]["contracts"]), {"no-bar"})

    def test_repair_routes_to_failed_roles_and_carries_regressions_forward(self):
        request = goal()
        prepare(request)
        observe(request, ms=9, status="FAIL")
        diagnosis = orchestrate(request)
        self.assertEqual([t["role"] for t in diagnosis["tasks"]], ["design", "performance"])
        for task in diagnosis["tasks"]:
            answer(request, task, cause="Redundant paint", fix="Drop redundant control")
        self.assertEqual(orchestrate(request)["stage"], "revise")
        with self.assertRaises(ValueError):
            change(deepcopy(request), "b" * 40)
        observe(request, "c" * 40)
        result = orchestrate(request)
        self.assertEqual(result["status"], "REVIEWED")
        self.assertEqual(len(result["history"]), 2)
        follow = goal()
        follow["watch"] = result["watch"]
        follow["brief"]["base"] = "c" * 40
        priorities = {t["role"]: t["context"]["priority"] for t in orchestrate(follow)["tasks"]}
        self.assertEqual(priorities["performance"], ["latency"])
        self.assertEqual(priorities["design"], ["no-bar"])
        for field in ("base", "project"):
            with self.assertRaises(ValueError):
                orchestrate(dict(follow, brief=dict(follow["brief"], **{field: "d" * 40})))
        for key in ("checks", "metrics"):
            with self.assertRaises(ValueError):
                copy = deepcopy(follow)
                copy["brief"][key].pop("no-bar" if key == "checks" else "latency")
                orchestrate(copy)
        follow["brief"]["checks"]["no-bar"]["expect"] = "Any progress bar"
        with self.assertRaises(ValueError):
            orchestrate(follow)

    def test_budget_failure_has_one_repair_limit(self):
        request = goal()
        prepare(request)
        row = observe(request)
        row["metrics"]["rate"]["samples"] = [1, 29, 30]
        task, = orchestrate(request)["tasks"]
        self.assertEqual(task["role"], "performance")
        answer(request, task, cause="Busy wait", fix="Wait on event")
        observe(request, "d" * 40, ms=10)
        self.assertEqual(orchestrate(request)["status"], "HOLD")
        self.assertNotIn("tasks", orchestrate(request))

    def test_missing_measurements_or_render_is_not_a_retry(self):
        for status in ("BLOCKED", "NOT_RUN", "UNVERIFIED", "PASS"):
            request = goal()
            prepare(request)
            row = observe(request, status=status)
            if status == "PASS":
                row["metrics"]["rate"]["samples"] = []
            self.assertEqual(orchestrate(request)["status"], "HOLD")

    def test_stale_scope_kind_and_incomparable_evidence(self):
        for patch in (dict(workload="cold"), dict(unit="ns"), dict(samples=[1, 2]),
                      dict(samples=[1, True, 2]), dict(samples=[-1]*3), dict(samples=[float("inf")]*3)):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                request = goal()
                prepare(request)
                observe(request)["metrics"]["latency"].update(patch)
                orchestrate(request)
        request = goal()
        prepare(request)
        row = observe(request)
        row["candidate"] = "d" * 40
        with self.assertRaises(ValueError):
            orchestrate(request)
        row["candidate"] = "b" * 40
        row["checks"]["no-bar"]["kind"] = "test"
        with self.assertRaises(ValueError):
            orchestrate(request)
        row["checks"].pop("no-bar")
        with self.assertRaises(ValueError):
            orchestrate(request)
        request = goal()
        prepare(request)
        change(request, "b" * 40)
        list(request["replies"].values())[-1]["paths"] = ["unrelated.py"]
        with self.assertRaises(ValueError):
            orchestrate(request)

    def test_cli_strict_json_and_justified_omission(self):
        cli = [sys.executable, "-B", str(Path(__file__).resolve().parents[1] / "core.py"), "orchestrate"]
        request = goal()
        request["brief"]["metrics"] = {}
        for data in (b'{"brief":1,"brief":2}', b'\xff', b' '*1_048_577, json.dumps(request).encode()):
            run = subprocess.run(cli, input=data, capture_output=True)
            self.assertEqual(run.returncode, 2, run.stderr)
            self.assertEqual(json.loads(run.stdout)["status"], "INVALID")
        request["brief"]["no_metrics"] = "Copy-only adjustment with no runtime change"
        run = subprocess.run(cli, input=json.dumps(request).encode(), capture_output=True, check=True)
        self.assertEqual(json.loads(run.stdout), orchestrate(request))

    def test_unrequested_future_feature_is_not_authorized_by_review(self):
        request = goal()
        prepare(request)
        change(request, "b" * 40)
        last = list(request["replies"].values())[-1]
        last["decisions"]["future"]["decision"] = "apply"
        with self.assertRaises(ValueError):
            orchestrate(request)

    def test_driver_resumes_partial_dispatch_without_repeating_effects(self):
        from Agent_Harness.orchestration import drive

        request = goal()
        reference = deepcopy(request)
        prepare(reference)
        observe(reference, ms=20)
        for task in orchestrate(reference)["tasks"]:
            answer(reference, task, cause="Duplicate fetch", fix="Reuse fetch")
        observe(reference, "c" * 40)
        dispatched = []

        def host(stage, tasks):
            dispatched.append(stage)
            if len(dispatched) == 1:
                tasks = tasks[:1]
            return {t["id"]: reference["replies"][t["id"]] for t in tasks}

        self.assertEqual(len(drive(request, host)["tasks"]), 3)
        self.assertEqual(drive(request, host)["status"], "REVIEWED")
        self.assertEqual(dispatched, ["propose", "propose", "challenge", "implement", "verify",
                                      "diagnose", "revise", "verify"])
        self.assertEqual(drive(request, host), orchestrate(reference))
        self.assertEqual(len(dispatched), 8)
        with self.assertRaises(ValueError):
            drive(goal(), lambda stage, tasks: {"unassigned": {}})


class FeedbackTests(unittest.TestCase):
    def start(self, prior=None):
        request = goal()
        request["brief"]["mode"] = "single"
        request["brief"]["metrics"]["rate"]["baseline"] = [32] * 3
        request["learning"] = dict(series="refresh", watch_sha256=None)
        if prior:
            request["watch"] = deepcopy(prior["watch"])
            request["brief"]["base"] = request["watch"]["base"]
            request["learning"]["watch_sha256"] = prior["watch_sha256"]
        return request

    def run_change(self, prior, index, miss=False, slower=False):
        request = self.start(prior)
        prepare(request)
        if miss:
            observe(request, f"{index * 2:040x}", status="FAIL")
            advice, = orchestrate(request)["tasks"]
            answer(request, advice, cause="Control restored", fix="Remove extra control")
        row = observe(request, f"{index * 2 + 1:040x}")
        if slower:
            row["metrics"]["rate"]["samples"] = [30] * 3
        result = orchestrate(request)
        self.assertEqual(result["status"], "REVIEWED")
        self.assertEqual(result, orchestrate(json.loads(json.dumps(request))))
        return result

    def test_repeated_repairs_rank_before_tradeoffs_and_age_out(self):
        one = self.run_change(None, 1, True, True)
        two = self.run_change(one, 2, True, True)
        self.assertEqual(two["guidance"]["check_first"], [])
        request = self.start(two)
        result = orchestrate(request)
        guide = result["guidance"]
        self.assertEqual((guide["samples"], guide["consult"]), (2, "design"))
        self.assertEqual(guide["check_first"], ["no-bar", "rate"])
        self.assertEqual(guide["signals"]["rate"], dict(signal="regressed", occurrences=2))
        self.assertEqual(result["mode"], "single")
        self.assertEqual([t["context"]["check_first"] for t in result["tasks"]],
                         [[], [], ["rate"], ["no-bar"]])
        prepare(request)
        self.assertEqual(change(request, "b" * 40)["context"]["check_first"], guide["check_first"])
        three = self.run_change(two, 3, True)
        self.assertEqual(three["recurred"], ["no-bar"])
        four = self.run_change(three, 4)
        five = self.run_change(four, 5)
        self.assertEqual(len(five["watch"]["learning"]["window"]), 3)
        self.assertNotIn("Control restored", json.dumps(five["watch"]))
        resumed = orchestrate(self.start(five))
        self.assertIsNone(resumed["guidance"]["consult"])
        self.assertIn("no-bar", resumed["tasks"][-1]["context"]["priority"])

    def test_unavailable_evidence_and_conflict_add_no_learning(self):
        request = self.start()
        prepare(request)
        observe(request, status="NOT_RUN")
        held = orchestrate(request)
        self.assertEqual(held["status"], "HOLD")
        self.assertNotIn("watch_sha256", held)
        self.assertNotIn("learning", held["watch"])
        request = self.start()
        prepare(request)
        list(request["replies"].values())[-1]["verdict"] = "block"
        self.assertNotIn("watch_sha256", orchestrate(request))

    def test_scoped_history_pin_and_old_candidate(self):
        one = self.run_change(None, 1, True)
        two = self.run_change(one, 2, True)
        for part, key, value in (("learning", "series", "other"), ("learning", "watch_sha256", None),
                                 ("brief", "scope", ["other.py"]), ("brief", "mode", "team")):
            request = self.start(two)
            request[part][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                orchestrate(request)
        request = self.start(two)
        request["brief"]["metrics"]["rate"]["limit"] = 1
        with self.assertRaises(ValueError):
            orchestrate(request)
        request = self.start(two)
        request["watch"]["learning"]["window"][0]["repaired"] = []
        with self.assertRaises(ValueError):
            orchestrate(request)
        request = self.start(two)
        prepare(request)
        with self.assertRaises(ValueError):
            change(request, one["watch"]["base"])

    def test_malformed_window_rejected_even_with_matching_digest(self):
        import hashlib
        result = self.run_change(self.run_change(None, 1), 2)
        for field, value in (("base", "1" * 40), ("candidate", "a" * 40),
                             ("repaired", ["extra"]), ("regressed", ["no-bar"]),
                             ("regressed", ["rate", "rate"])):
            request = self.start(result)
            request["watch"]["learning"]["window"][1][field] = value
            data = json.dumps(request["watch"], sort_keys=True, separators=(",", ":")).encode("ascii")
            request["learning"]["watch_sha256"] = hashlib.sha256(data).hexdigest()
            with self.subTest(field=field), self.assertRaises(ValueError):
                orchestrate(request)

    def test_legacy_review_keeps_original_shape_and_ids(self):
        import hashlib
        request = goal()
        before = orchestrate(request)
        self.assertNotIn("guidance", before)
        original = json.dumps(["goal-v1", request["brief"], None], sort_keys=True, separators=(",", ":"))
        first = before["tasks"][0]
        chain = hashlib.sha256(original.encode("ascii")).hexdigest()
        raw = json.dumps([chain, "propose", "function", first["context"]], sort_keys=True, separators=(",", ":"))
        self.assertNotIn("check_first", first["context"])
        self.assertEqual(first["id"], hashlib.sha256(raw.encode("ascii")).hexdigest())
        prepare(request)
        observe(request)
        prior = orchestrate(request)
        self.assertEqual(set(prior["watch"]), {"project", "base", "contracts"})
        self.assertNotIn("watch_sha256", prior)


class StrategyTests(unittest.TestCase):
    def start(self, prior=None, roles=("design",)):
        request = goal()
        request["brief"].update(mode="adaptive", specialists=list(roles))
        request["learning"] = dict(series="panel", watch_sha256=None)
        if prior:
            request["brief"]["base"] = prior["watch"]["base"]
            request.update(watch=deepcopy(prior["watch"]))
            request["learning"]["watch_sha256"] = prior["watch_sha256"]
        return request

    def history(self):
        prior = None
        for first, second in ("bc", "de"):
            request = self.start(prior)
            prepare(request)
            observe(request, first * 40, status="FAIL")
            task, = orchestrate(request)["tasks"]
            self.assertEqual(task["worker"], "primary")
            answer(request, task, cause="Restored bar", fix="Remove it")
            observe(request, second * 40)
            prior = orchestrate(request)
            self.assertEqual(prior["status"], "REVIEWED")
        return prior

    def test_no_escalation_without_grant_failure_or_matching_evidence(self):
        prior = self.history()
        for roles, status, ms in [([], "FAIL", 7), (["design"], "PASS", 9),
                                  (["performance"], "FAIL", 7), (["design"], "PASS", 7),
                                  (["design"], "NOT_RUN", 9)]:
            request = self.start(prior, roles)
            prepare(request)
            observe(request, "f" * 40, ms, status)
            result = orchestrate(request)
            self.assertTrue(all(t["worker"] == "primary" for t in result.get("tasks", [])))
            self.assertEqual(result["status"], "HOLD" if status == "NOT_RUN" else
                             "REVIEWED" if status == "PASS" and ms == 7 else "NEEDS_INPUT")

    def test_one_scoped_consultation_and_primary_keeps_write_and_recheck(self):
        from Agent_Harness.orchestration import drive

        request = self.start(self.history(), ["performance", "design"])
        prepare(request)
        observe(request, "f" * 40, 10, "FAIL")
        calls = []

        def diagnose(stage, tasks):
            task, = tasks
            self.assertEqual(stage, "diagnose")
            calls.append(task["worker"])
            if task["worker"] == "specialist":
                self.assertEqual(task["role"], "design")
                self.assertEqual(task["context"]["failed"], ["no-bar"])
                self.assertEqual(set(task["context"]["checks"]), {"no-bar"})
                self.assertFalse(task["context"]["metrics"])
                self.assertNotIn("focus", str(task))
            return {task["id"]: dict(actor="peer" if task["worker"] == "specialist" else "one",
                                     cause="Extra render", fix="Remove repeated paint")}

        paused = drive(request, diagnose, max_calls=1)
        self.assertEqual((paused["pause"], paused["calls_used"]), ("CALL_LIMIT", 1))
        self.assertEqual(paused["tasks"][0]["worker"], "specialist")
        invalid = deepcopy(request)
        answer(invalid, paused["tasks"][0], cause="Extra render", fix="Remove repeated paint")
        with self.assertRaises(ValueError):
            orchestrate(invalid)
        resumed = drive(request, diagnose, max_calls=1)
        self.assertEqual(calls, ["primary", "specialist"])
        self.assertEqual((resumed["stage"], resumed["tasks"][0]["worker"]), ("revise", "primary"))
        observe(request, "1" * 40)
        self.assertEqual(drive(request, diagnose, max_calls=0)["status"], "REVIEWED")

    def test_host_budget_resume_does_not_replay_a_write(self):
        from Agent_Harness.orchestration import drive

        request = self.start()
        reference = deepcopy(request)
        prepare(reference)
        observe(reference)
        calls = []

        def host(stage, tasks):
            calls.append((stage, len(tasks)))
            return {t["id"]: reference["replies"][t["id"]] for t in tasks}

        self.assertEqual(drive(request, host, max_calls=0)["calls_used"], 0)
        pause = drive(request, host, max_calls=3)
        self.assertEqual((pause["stage"], pause["pause"], pause["completion"]),
                         ("verify", "CALL_LIMIT", "NOT_RUN"))
        done = drive(json.loads(json.dumps(request)), host, max_calls=1)
        self.assertEqual((done["status"], done["calls_used"]), ("REVIEWED", 1))
        self.assertEqual(calls, [("propose", 4), ("challenge", 4), ("implement", 1), ("verify", 1)])

    def test_invalid_grants_and_budgets_fail_closed(self):
        from Agent_Harness.orchestration import drive

        for roles in (["unknown"], ["design"] * 2, [False]):
            with self.assertRaises(ValueError):
                orchestrate(self.start(roles=roles))
        for budget in (-1, 1.5, True):
            with self.assertRaises(ValueError):
                drive(self.start(), None, max_calls=budget)
        request = self.start()
        prepare(request)
        request["brief"]["specialists"] = []
        with self.assertRaises(ValueError):
            orchestrate(request)


class SavedDispatchTests(unittest.TestCase):
    def setUp(self):
        from Agent_Harness.orchestration import drive_saved
        self.drive = drive_saved
        self.input = dict(brief=dict(goal()["brief"], mode="adaptive", specialists=[]))
        self.data = None
        self.calls = []
        self.example = dict(deepcopy(self.input), replies={})
        prepare(self.example)
        observe(self.example)

    def save(self, old, new):
        if self.data != old:
            return False
        self.data = json.loads(json.dumps(new))
        return True

    def host(self, stage, tasks):
        self.calls.append(stage)
        return {t["id"]: self.example["replies"][t["id"]] for t in tasks}

    def run_saved(self, **options):
        return self.drive(self.input, options.pop("dispatch", self.host), read=lambda: self.data,
                          save=options.pop("save", self.save), **options)

    def test_total_limit_survives_restarts_and_changed_input(self):
        with self.assertRaises(ValueError):
            self.run_saved()
        first = self.run_saved(start_calls=3)
        self.assertEqual((first["pause"], first["stage"], first["calls_left"]), ("CALL_LIMIT", "verify", 0))
        self.assertEqual(self.run_saved(), first)
        with self.assertRaises(ValueError):
            self.run_saved(start_calls=4)
        self.input["brief"]["goal"] = "other"
        with self.assertRaises(ValueError):
            self.run_saved()
        self.assertEqual(self.calls, ["propose", "challenge", "implement"])

    def test_interrupted_write_is_reconciled_without_replay(self):
        observed = {}

        def interrupt(stage, tasks):
            reply = self.host(stage, tasks)
            if stage == "implement":
                observed.update(reply)
                raise TimeoutError("effect unknown")
            return reply

        with self.assertRaises(TimeoutError):
            self.run_saved(dispatch=interrupt, start_calls=4)
        blocked = self.run_saved()
        self.assertEqual((blocked["status"], blocked["pause"], blocked["calls_left"]), ("HOLD", "RECONCILE", 1))
        self.assertNotIn("tasks", blocked)
        with self.assertRaises(ValueError):
            self.run_saved(resolution=dict(ticket="stale", answers=observed))
        done = self.run_saved(resolution=dict(ticket=blocked["ticket"], answers=observed))
        self.assertEqual((done["status"], done["calls_left"]), ("REVIEWED", 0))
        self.assertEqual(self.run_saved(), done)
        self.assertEqual(self.calls.count("implement"), 1)

    def test_failed_reservation_or_readback_never_dispatches(self):
        for fake_success in (False, True):
            self.data = None
            with self.assertRaises(ValueError):
                self.run_saved(start_calls=4, save=lambda a, b: self.save(a, b) if a is None else fake_success)
            self.assertEqual(self.calls, [])

    def test_lost_settlement_does_not_refund_or_replay(self):
        def fail(old, new):
            return False if old and old["pending"] else self.save(old, new)
        with self.assertRaises(ValueError):
            self.run_saved(start_calls=1, save=fail)
        blocked = self.run_saved()
        self.assertEqual(blocked["pause"], "RECONCILE")
        self.assertEqual(blocked["calls_left"], 0)
        self.assertEqual(self.calls, ["propose"])

    def test_partial_batch_resumes_only_missing_roles(self):
        def one(stage, tasks):
            return self.host(stage, tasks[:1])
        result = self.run_saved(start_calls=5, dispatch=one)
        self.assertEqual(len(result["tasks"]), 3)
        self.assertEqual(self.run_saved()["status"], "REVIEWED")
        self.assertEqual(self.data["used"], 5)

    def test_malformed_partial_answer_cannot_poison_checkpoint(self):
        def invalid(stage, tasks):
            return {tasks[0]["id"]: dict(actor="one", risk="Missing proposal")}
        with self.assertRaises(ValueError):
            self.run_saved(start_calls=2, dispatch=invalid)
        self.assertEqual(self.data["replies"], {})
        self.assertEqual(self.run_saved()["pause"], "RECONCILE")
