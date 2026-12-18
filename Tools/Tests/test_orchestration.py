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
