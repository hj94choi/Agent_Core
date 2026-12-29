"""Exercise host session handoff with real overlap, conflicts and recovery."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import threading
import unittest
from unittest.mock import patch

from Agent_Harness import delivery
from Agent_Harness.delivery import commitment, run_checks, run_sessions, session_batch


class SessionTests(unittest.TestCase):
    def setUp(self):
        self.plan = dict(goal="Check two views", owner="lead", steps={})
        self.targets = {}
        self.rows = {}
        self.calls = []
        self.add("a")
        self.add("b")

    def add(self, key, *, target=None, owner=None, after=(), kind="read"):
        target = target or key
        self.targets[target] = "a" * 40
        self.plan["steps"][key] = dict(target=target, owner=owner or key, kind=kind,
                                        after=list(after), accept="verified", action="check", retry="diagnose")

    def save(self, old, new):
        if self.rows != old:
            return False
        self.rows = deepcopy(new)
        return True

    def observe(self, task):
        self.calls.append(task["id"])
        return "PASS", "checked " + task["id"]

    def drive(self, **changes):
        options = dict(accepted=commitment(self.plan, self.targets), capacity=2, read=lambda: self.rows,
                       save=self.save, control=lambda: "continue", dispatch=self.observe)
        return run_sessions(self.plan, self.targets, **{**options, **changes})

    def batch(self, **changes):
        options = dict(accepted=commitment(self.plan, self.targets), capacity=2)
        tasks = session_batch(self.plan, self.targets, self.rows, **{**options, **changes})
        return [t["id"] for t in tasks]

    def guarded_review(self):
        for key in ("a", "b"):
            self.add(key, target="reply", owner="lead")
        self.add("publish", kind="write", owner="integrator", after=["a"])
        self.plan["review"] = dict(author="author", checks=["a", "b"], effects=["publish"],
                                   reviewers=["author", "lead", "integrator", "first", "second"])

    def test_shared_read_reservation_preserves_limits_and_individual_receipts(self):
        self.add("c")
        snapshots = []

        def save(old, new):
            snapshots.append(deepcopy(new))
            return self.save(old, new)

        together = threading.Barrier(2, timeout=5)

        def observe(task):
            together.wait()
            return self.observe(task)

        result = self.drive(capacity=3, reserve_reads=True, max_calls=2, save=save,
                            dispatch=observe)
        self.assertEqual(result["calls_used"], 2)
        self.assertEqual(len(snapshots), 3)
        self.assertEqual({k: r["state"] for k, r in snapshots[0].items()},
                         {"a": "RUNNING", "b": "RUNNING"})
        self.assertEqual(sorted(self.calls), ["a", "b"])
        self.assertEqual(self.drive(reserve_reads=True)["calls_used"], 1)
        self.assertEqual(sorted(self.calls), ["a", "b", "c"])

    def test_shared_reservation_conflict_and_uncertain_result(self):
        with self.assertRaisesRegex(ValueError, "conflict"):
            self.drive(reserve_reads=True, save=lambda old, new: False)
        self.assertEqual(self.calls, [])

        def observe(task):
            if task["id"] == "b":
                raise TimeoutError()
            return self.observe(task)

        self.drive(reserve_reads=True, dispatch=observe)
        self.assertEqual(self.rows["b"]["state"], "UNCERTAIN")
        self.assertEqual(self.rows["a"]["state"], "PASS")
        self.assertEqual(self.drive(reserve_reads=True)["calls_used"], 0)
        with self.assertRaises(ValueError):
            self.drive(reserve_reads=1)

    def test_wave_settles_immediate_uncertainty_before_same_target(self):
        from concurrent.futures import Future

        self.add("b", target="a")
        self.add("c")

        def immediate(dispatch, task):
            future = Future()
            self.calls.append(task["id"])
            if task["id"] == "a":
                future.set_exception(TimeoutError())
            else:
                future.set_result(("PASS", "confirmed"))
            return future

        with patch("concurrent.futures.ThreadPoolExecutor.submit", side_effect=immediate):
            self.drive(capacity=3, reserve_reads=True)
        self.assertEqual(self.calls, ["a", "c"])
        self.assertNotIn("b", self.rows)
        self.assertEqual(self.rows["a"]["state"], "UNCERTAIN")

    def test_wave_stop_preserves_only_submitted_and_restores_existing(self):
        self.add("c")
        signals = iter(["continue", "continue", "pause"])
        report = self.drive(capacity=3, reserve_reads=True, control=lambda: next(signals))
        self.assertEqual(report["status"], "PAUSE")
        self.assertEqual(self.calls, ["a"])
        self.assertEqual(list(self.rows), ["a"])
        self.assertEqual(self.rows["a"]["state"], "PASS")
        self.assertTrue(self.drive(capacity=3, reserve_reads=True)["deliverable"])
        self.assertEqual(sorted(self.calls), ["a", "b", "c"])

    def test_wave_never_reserves_writes_with_reads_or_bypasses_review(self):
        self.guarded_review()
        snapshots = []

        def save(old, new):
            snapshots.append(deepcopy(new))
            if "publish" in new:
                self.assertTrue(all(new[i]["state"] == "PASS" for i in ("a", "b")))
            return self.save(old, new)

        self.assertTrue(self.drive(capacity=3, writes=["publish"], reserve_reads=True,
                                   save=save)["deliverable"])
        self.assertEqual(set(snapshots[0]), {"a", "b"})
        self.assertEqual(self.calls[-1], "publish")
        self.assertNotEqual(snapshots[0]["a"]["evidence"], snapshots[0]["b"]["evidence"])

    def test_validate_once_per_session_invocation(self):
        self.add("a", target="reply", owner="first")
        self.add("b", target="reply", owner="second")
        self.add("publish", kind="write", owner="integrator", after=["a", "b"])
        for automatic in (False, True):
            with self.subTest(automatic=automatic):
                if automatic:
                    self.guarded_review()
                self.rows.clear()
                self.calls.clear()
                pin = commitment(self.plan, self.targets)

                def run():
                    return run_sessions(self.plan, self.targets, accepted=pin, capacity=2,
                                        read=lambda: self.rows, save=self.save, control=lambda: "continue",
                                        dispatch=self.observe, writes=["publish"])

                with patch.object(delivery, "_validate", wraps=delivery._validate) as validate:
                    self.assertTrue(run()["deliverable"])
                    self.assertEqual(validate.call_count, 1)
                    self.assertEqual(run()["calls_used"], 0)
                    self.assertEqual(validate.call_count, 2)
                    # A tuple serializes to the same JSON as a list but is invalid.
                    step = self.plan["steps"]["publish"]
                    step["after"] = tuple(step["after"])
                    with self.assertRaises(ValueError):
                        run()
                self.assertCountEqual(self.calls, ["a", "b", "publish"])

    def test_host_mutation_before_dispatch_preserves_reservations(self):
        self.guarded_review()
        self.assertEqual(self.drive()["passed"], ["a", "b"])
        original = self.plan, self.targets, self.rows
        for when in ("first read", "reserved"):
            for change in ("plan", "target", "grant"):
                with self.subTest(when=when, change=change):
                    self.calls.clear()
                    self.plan, self.targets, self.rows = deepcopy(original)
                    grants = [] if when == "first read" and change == "grant" else ["publish"]
                    step = self.plan["steps"]["publish"]
                    deps, revision = step["after"], self.targets["reply"]
                    changed = False

                    def mutate():
                        nonlocal changed
                        if changed:
                            return
                        changed = True
                        if change == "plan":
                            step["after"] = tuple(deps)
                        elif change == "target":
                            self.targets["reply"] = "b" * 40
                        else:
                            grants[:] = [] if grants else ["publish"]

                    def read():
                        if when == "first read":
                            mutate()
                        return self.rows

                    def save(old, new):
                        saved = self.save(old, new)
                        if when == "reserved":
                            mutate()
                        return saved

                    with self.assertRaises(ValueError):
                        self.drive(read=read, save=save, writes=grants)
                    step["after"], self.targets["reply"] = deps, revision
                    self.assertTrue(changed)
                    self.assertEqual(self.calls, [])
                    if when == "first read":
                        self.assertEqual(self.rows, original[2])
                    else:
                        self.assertEqual(self.rows["publish"]["state"], "RUNNING")
                        self.assertEqual(self.drive(writes=["publish"])["calls_used"], 0)

    def test_review_assigns_distinct_workers_and_waits_for_both(self):
        self.guarded_review()
        original = deepcopy(self.plan)
        ready = threading.Barrier(2)

        def dispatch(task):
            key = task["id"]
            if key == "publish":
                for check in ("a", "b"):
                    self.assertEqual(self.rows[check]["state"], "PASS")
            else:
                self.assertEqual(task["owner"], {"a": "first", "b": "second"}[key])
                self.assertEqual(task["revision"], self.targets["reply"])
                ready.wait(timeout=10)
            return self.observe(task)

        self.assertTrue(self.drive(dispatch=dispatch, writes=["publish"])["deliverable"])
        self.assertCountEqual(self.calls[:-1], ["a", "b"])
        self.assertEqual(self.calls[-1], "publish")
        self.assertEqual(self.plan, original)
        self.assertEqual(self.drive(writes=["publish"])["calls_used"], 0)

    def test_review_failure_blocks_effect_until_new_candidate_and_grant(self):
        self.guarded_review()
        self.add("other", kind="write")
        pin = commitment(self.plan, self.targets)
        old = self.targets["reply"]

        def dispatch(task):
            if task["id"] == "b" and task["revision"] == old:
                self.calls.append("b")
                return "FAIL", "literal mismatch"
            return self.observe(task)

        result = self.drive(accepted=pin, capacity=1, dispatch=dispatch, writes=["publish", "other"])
        self.assertCountEqual(self.calls, ["a", "b", "other"])
        self.assertEqual(self.rows["b"]["state"], "FAIL")
        self.assertEqual(result["waiting"]["publish"], ["b"])
        self.assertFalse(result["deliverable"])
        prior = deepcopy(self.rows)
        self.calls.clear()
        self.targets["reply"] = "b" * 40
        with self.assertRaises(ValueError):
            self.drive(accepted=pin, capacity=1, dispatch=dispatch)
        self.assertEqual((self.calls, self.rows), ([], prior))
        updated = commitment(self.plan, self.targets)
        result = self.drive(accepted=updated, capacity=1, dispatch=dispatch)
        self.assertCountEqual(self.calls, ["a", "b"])
        for key in ("a", "b"):
            self.assertEqual(self.rows[key]["state"], "PASS")
            self.assertNotEqual(self.rows[key]["binding"], prior[key]["binding"])
        self.assertEqual(self.rows["other"], prior["other"])
        self.assertFalse(result["deliverable"])
        self.assertNotIn("publish", self.rows)
        self.calls.clear()
        result = self.drive(accepted=updated, capacity=1, dispatch=dispatch, writes=["publish"])
        self.assertTrue(result["deliverable"])
        self.assertEqual(self.calls, ["publish"])

    def test_review_preserves_existing_dependencies_and_uncertain_work(self):
        self.guarded_review()
        self.add("prior")
        self.plan["steps"]["publish"]["after"] = ["prior"]
        for key, state in (("prior", "BLOCKED"), ("b", "UNCERTAIN")):
            with self.subTest(key=key):
                self.rows.clear()
                self.calls.clear()

                def dispatch(task):
                    if task["id"] == key:
                        self.calls.append(key)
                        return state, "hold"
                    return self.observe(task)

                result = self.drive(capacity=2, writes=["publish"], dispatch=dispatch)
                self.assertCountEqual(self.calls, ["a", "b", "prior"])
                self.assertEqual(result["waiting"]["publish"], [key])
                self.assertEqual(self.rows[key]["state"], state)
                self.assertFalse(result["deliverable"])
                self.assertEqual(self.drive(writes=["publish"])["calls_used"], 0)

    def test_review_rejects_conflicts_before_dispatch(self):
        self.guarded_review()
        self.add("bridge", after=["a"])
        original = deepcopy(self.plan)
        for reviewers in (["first", "first"], ["first", "FIRST"],
                          ["first", "AUTHOR"], ["LEAD", "first"], ["integrator", "first"]):
            with self.subTest(reviewers=reviewers):
                self.plan["review"]["reviewers"] = reviewers
                with self.assertRaises(ValueError):
                    self.drive(writes=["publish"])
        for change in (dict(after=["a"]), dict(after=["bridge"]), dict(after=["publish"]),
                       dict(target="bridge"), dict(owner="author"), dict(kind="write")):
            with self.subTest(change=change):
                self.plan = deepcopy(original)
                self.plan["steps"]["b"].update(change)
                with self.assertRaises(ValueError):
                    self.drive(writes=["publish"])
        self.assertEqual((self.calls, self.rows), ([], {}))

    def test_review_respects_worker_aliases_in_batch_and_reservations(self):
        self.guarded_review()
        self.add("other", owner="FIRST")
        self.add("write", owner="First", kind="write")
        self.assertEqual(self.batch(capacity=4, writes=["write"]), ["a", "b"])
        tasks = session_batch(self.plan, self.targets, {}, capacity=2,
                              accepted=commitment(self.plan, self.targets))
        self.assertEqual(tasks[0]["owner"], "first")
        self.rows["a"] = dict(state="RUNNING", binding=tasks[0]["binding"], evidence="in flight")
        self.assertEqual(self.batch(capacity=4, writes=["write"]), ["b"])

    def test_review_keeps_the_candidate_fixed_and_respects_stop(self):
        self.guarded_review()
        self.assertEqual(self.drive(control=lambda: "stop", writes=["publish"])["status"], "STOP")
        self.add("build", target="reply", kind="write", owner="first")
        with self.assertRaisesRegex(ValueError, "fixed candidate"):
            self.drive(writes=["build", "publish"])
        self.assertEqual((self.calls, self.rows), ([], {}))

    def test_overlap_then_refill_before_slow_sibling_exits(self):
        self.add("c", after=["a"])
        pair = threading.Barrier(2)
        ready = threading.Event()

        def dispatch(task):
            key = task["id"]
            self.assertEqual(self.rows[key]["state"], "RUNNING")
            if key in ("a", "b"):
                pair.wait(timeout=10)
            if key == "b":
                self.assertTrue(ready.wait(10))
            if key == "c":
                self.assertEqual(self.rows["a"]["state"], "PASS")
                self.assertEqual(self.rows["b"]["state"], "RUNNING")
                ready.set()
            return self.observe(task)

        result = self.drive(dispatch=dispatch)
        self.assertTrue(result["deliverable"])
        self.assertCountEqual(self.calls, ["a", "b", "c"])
        self.assertEqual(self.drive()["calls_used"], 0)

    def test_shared_owner_or_target_and_explicit_write_scope(self):
        self.add("c", owner="a")
        self.add("d", target="a", kind="write")
        self.add("e", kind="write")
        self.assertEqual(self.batch(capacity=4), ["a", "b"])
        self.assertEqual(self.batch(capacity=4, writes=["d", "e"]), ["a", "b", "e"])
        self.assertEqual(self.drive()["calls_used"], 3)
        self.assertNotIn("d", self.calls)
        self.assertEqual(self.batch(writes=["d", "e"]), ["d", "e"])
        self.assertTrue(self.drive(writes=["d", "e"])["deliverable"])

    def test_equal_target_reads_can_overlap_but_never_with_writer(self):
        self.add("b", target="a")
        self.add("write", target="a", kind="write")
        self.assertEqual(self.batch(writes=["write"]), ["a", "b"])
        self.assertEqual(self.drive(max_calls=1)["calls_used"], 1)
        self.assertEqual(self.batch(writes=["write"]), ["b"])
        self.assertTrue(self.drive(writes=["write"])["deliverable"])

    def test_unapproved_writer_does_not_reserve_available_resource(self):
        self.add("a", kind="write")
        self.add("b", target="a", kind="write")
        self.assertEqual(self.batch(writes=["b"]), ["b"])
        self.assertFalse(self.drive(writes=["b"])["deliverable"])
        self.assertEqual(self.calls, ["b"])
        self.assertEqual(self.batch(writes=["a", "b"]), ["a"])

    def test_stop_after_reservation_releases_only_unlaunched_task(self):
        for stop in ("stop", "pause"):
            result = self.drive(control=lambda: stop if self.rows else "continue")
            self.assertEqual(result["status"], stop.upper())
            self.assertEqual((self.rows, self.calls), ({}, []))

    def test_pause_during_work_collects_result_without_new_start(self):
        result = self.drive(capacity=1, control=lambda: "pause" if self.calls else "continue")
        self.assertEqual(result["status"], "PAUSE")
        self.assertEqual(self.rows["a"]["state"], "PASS")
        self.assertEqual(self.calls, ["a"])
        self.assertTrue(self.drive()["deliverable"])
        self.assertEqual(self.calls, ["a", "b"])

    def test_content_pass_cannot_override_failed_literal_review(self):
        self.add("a", target="reply", owner="content")
        self.add("b", target="reply", owner="format")
        self.add("publish", kind="write", after=["a", "b"])
        grants = ["publish"]

        replies = {"a" * 40: "v2[1]", "b" * 40: "v2"}

        def review(task):
            if task["id"] == "publish":
                return self.observe(task)
            self.calls.append(task["id"])
            value = replies[task["revision"]]
            if task["owner"] == "content":
                value = value.removesuffix("[1]")  # Known annotation in this fixture.
            return ("PASS" if value == "v2" else "FAIL"), "checked " + task["owner"]

        result = self.drive(writes=grants, dispatch=review)
        self.assertEqual(result["passed"], ["a"])
        self.assertEqual(result["waiting"]["publish"], ["b"])
        self.assertFalse(result["deliverable"])
        self.assertCountEqual(self.calls, ["a", "b"])
        self.assertEqual(self.rows["b"]["state"], "FAIL")
        prior = deepcopy(self.rows)
        # A changed reply needs both checks again before the authorized write.
        self.targets["reply"] = "b" * 40
        self.calls.clear()
        result = self.drive(writes=grants, dispatch=review)
        self.assertTrue(result["deliverable"])
        for key in ("a", "b"):
            self.assertEqual(self.rows[key]["state"], "PASS")
            self.assertNotEqual(self.rows[key]["binding"], prior[key]["binding"])
        self.assertCountEqual(self.calls[:-1], ["a", "b"])
        self.assertEqual(self.calls[-1], "publish")

    def test_failed_or_missing_handle_never_replays_an_effect(self):
        self.add("a", kind="write")
        self.add("c", owner="a")
        self.add("d", target="a", kind="write")

        def dispatch(task):
            if task["id"] == "a":
                raise RuntimeError("private failure")
            return self.observe(task)

        self.assertEqual(self.drive(writes=["a"], dispatch=dispatch, max_calls=1)["calls_used"], 1)
        result = self.drive(writes=["a", "d"], dispatch=dispatch)
        self.assertEqual(self.rows["a"]["state"], "UNCERTAIN")
        self.assertNotIn("private failure", str(result))
        self.assertEqual(self.batch(writes=["a", "d"]), [])
        self.assertFalse(result["deliverable"])
        self.assertNotIn("d", self.calls)
        self.assertEqual(self.drive(writes=["a", "d"])["calls_used"], 0)

    def test_interruption_after_launch_keeps_reservation(self):
        def interrupted(task):
            raise KeyboardInterrupt

        with self.assertRaises(KeyboardInterrupt):
            self.drive(capacity=1, dispatch=interrupted)
        self.assertEqual(self.batch(capacity=1), [])
        self.assertEqual(self.batch(), ["b"])
        self.assertEqual(self.drive()["status"], "OBSERVE")
        self.assertEqual(self.calls, ["b"])

    def test_interruption_drains_sibling_and_prevents_refill(self):
        barrier = threading.Barrier(2)
        self.add("c", after=["a"])

        def dispatch(task):
            barrier.wait(timeout=10)
            if task["id"] == "a":
                raise KeyboardInterrupt
            return self.observe(task)

        with self.assertRaises(KeyboardInterrupt):
            self.drive(dispatch=dispatch)
        self.assertEqual(self.rows["a"]["state"], "RUNNING")
        self.assertEqual(self.rows["b"]["state"], "PASS")
        self.assertEqual(self.calls, ["b"])

    def test_response_mapping_cannot_supply_a_false_pass(self):
        result = self.drive(dispatch=lambda task: {"PASS": False, "evidence": ""})
        self.assertFalse(result["deliverable"])
        self.assertEqual({r["state"] for r in self.rows.values()}, {"UNCERTAIN"})
        with self.assertRaises(ValueError):
            run_checks(self.plan, self.targets, {}, control=lambda: "continue",
                       observe=lambda task: {"PASS": False, "evidence": ""}, save=lambda k, r: r)

    def test_worker_cannot_expand_write_grants(self):
        self.add("b", kind="write")
        grants = []

        def dispatch(task):
            grants.append("b")
            return self.observe(task)

        with self.assertRaises(ValueError):
            self.drive(capacity=1, dispatch=dispatch, writes=grants)
        self.assertEqual(self.calls, ["a"])

    def test_recheck_write_grant_after_reservation(self):
        self.add("a", kind="write")
        self.add("b", kind="write")
        grants = ["a"]

        def control():
            if self.rows:
                grants.clear()
            return "continue"

        with self.assertRaises(ValueError):
            self.drive(control=control, writes=grants)
        self.assertEqual(self.calls, [])

    def test_blocked_prerequisite_and_other_work(self):
        self.add("c", after=["a"])
        result = self.drive(dispatch=lambda t: ("BLOCKED", "need access") if t["id"] == "a"
                            else self.observe(t))
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(self.calls, ["b"])
        self.assertEqual(result["waiting"]["c"], ["a"])

    def test_changed_target_during_session(self):
        def change(task):
            self.targets["b"] = "f" * 40
            return self.observe(task)

        with self.assertRaises(ValueError):
            self.drive(dispatch=change, capacity=1)
        self.assertEqual(self.rows["a"]["state"], "RUNNING")
        self.assertEqual(self.batch(), ["b"])

    def test_reject_lost_compare_and_swap_or_readback(self):
        for ack in (True, False):
            with self.assertRaises(ValueError):
                self.drive(save=lambda old, new: ack)
        self.assertEqual(self.calls, [])

    def test_malformed_report_is_uncertain_and_does_not_starve_sibling(self):
        result = self.drive(dispatch=lambda t: ("PASS", "") if t["id"] == "a"
                            else self.observe(t))
        self.assertEqual(result["blocked"]["a"]["reason"], "RECONCILE")
        self.assertEqual(self.calls, ["b"])
        self.assertEqual(self.drive()["calls_used"], 0)

    def test_failure_retried_once_only_on_another_invocation(self):
        result = self.drive(dispatch=lambda t: ("FAIL", "diagnose"))
        self.assertEqual(result["calls_used"], 2)
        self.assertEqual(result["continuation"], dict(action="DIAGNOSE", steps=["a", "b"]))
        self.assertEqual([t["action"] for t in result["next"]], ["diagnose", "diagnose"])
        self.assertTrue(self.drive()["deliverable"])

    def test_serial_failed_read_requires_diagnosis_too(self):
        result = run_checks(self.plan, self.targets, self.rows,
                            accepted=commitment(self.plan, self.targets),
                            observe=lambda task: ("FAIL", "probe failed"),
                            save=lambda key, row: row, control=lambda: "continue")
        self.assertEqual(result["continuation"], dict(action="DIAGNOSE", steps=["a", "b"]))

    def decide(self, **options):
        pin = commitment(self.plan, self.targets)
        return delivery.delivery(self.plan, self.targets, self.rows, accepted=pin,
                                 **options)["continuation"]

    def test_pin_before_parallel_work_and_preserve_assignments(self):
        self.add("b", target="a", owner="a")
        self.add("publish", kind="write", after=["a", "b"])
        draft = delivery.delivery(self.plan, self.targets, self.rows)
        self.assertEqual(draft["continuation"], dict(action="PIN", parallel_reads=["a", "b"]))
        self.assertEqual(self.decide(), dict(action="PLAN_READS", steps=["a"]))
        self.assertEqual(self.decide(capacity=2), dict(action="RESERVE", steps=["a"]))
        self.assertEqual(self.calls, [])
        self.assertEqual(self.drive()["continuation"], dict(action="CHECK_SCOPE", steps=["publish"]))
        self.assertEqual(self.decide(capacity=2, writes=["publish"]),
                         dict(action="RESERVE", steps=["publish"]))
        self.assertEqual(self.drive(writes=["publish"])["continuation"], dict(action="FINISH"))

        self.assertEqual(self.calls, ["a", "b", "publish"])
        self.assertEqual(self.decide(control="stop"), dict(action="STOP"))
        self.assertEqual(self.decide(control="pause"), dict(action="PAUSE"))
        unbound = delivery.delivery(self.plan, self.targets, self.rows)
        self.assertEqual(unbound["continuation"]["action"], "RESTORE")

    def test_optional_split_needs_real_overlap_and_never_changes_the_pin(self):
        self.add("a", owner="lead")
        self.add("b", owner="lead")
        original = deepcopy(self.plan)
        pin = commitment(self.plan, self.targets)

        def draft(**opts):
            result = delivery.delivery(self.plan, self.targets, {}, **opts)
            self.assertNotIn("sessions", result)
            self.assertEqual(result["commitment"], pin)
            return result["continuation"]

        self.assertEqual(draft()["parallel_reads"], [])
        opts = dict(capacity=3, handoff_ms=10)
        for hints in ({}, {"a": 100}, {"a": 100, "b": 10}, {"a": 5, "b": 6}):
            decision = draft(duration_ms=hints, **opts)
            self.assertEqual(decision["read_groups"], [["a", "b"]])
            self.assertEqual(decision["parallel_reads"], [])
        hints = {"a": 100, "b": 11}
        decision = draft(duration_ms=hints, **opts)
        self.assertEqual(decision["read_groups"], [["a"], ["b"]])
        self.assertEqual(decision["parallel_reads"], ["a", "b"])
        self.assertEqual(draft(capacity=1, handoff_ms=0, duration_ms=hints)["parallel_reads"], [])
        for control in ("stop", "pause"):
            self.assertEqual(draft(control=control, **opts), {"action": control.upper()})
        self.assertEqual(self.plan, original)
        self.assertEqual(self.decide(capacity=2), {"action": "RESERVE", "steps": ["a"]})
        self.assertEqual(self.drive()["continuation"], {"action": "FINISH"})

    def test_reserved_reviewers_do_not_compete_with_optional_work(self):
        for k in ("a", "b", "c", "d"):
            self.add(k, target="a", owner="lead")
        self.add("publish", target="a", kind="write")
        self.plan["review"] = dict(author="author", reviewers=["first", "second"],
                                   checks=["a", "b"], effects=["publish"])

        def draft(slots):
            return delivery.delivery(self.plan, self.targets, {}, capacity=slots,
                                     handoff_ms=5, duration_ms={"c": 30, "d": 20})
        result = draft(3)
        self.assertEqual(result["continuation"]["parallel_reads"], ["a", "b"])
        self.assertEqual(result["continuation"]["read_groups"], [["c", "d"]])
        self.assertEqual(draft(4)["continuation"]["read_groups"], [["c"], ["d"]])
        self.assertEqual([step["owner"] for step in result["next"]], ["first", "second", "lead", "lead"])
        self.assertEqual(result["waiting"]["publish"], ["a", "b"])

    def test_draft_estimates_cannot_grant_or_replan(self):
        self.add("a", owner="lead")
        self.add("publish", kind="write")
        for changes in (dict(handoff_ms=-1), dict(handoff_ms=True), dict(capacity=0),
                        dict(capacity=5), dict(writes=["publish"]), dict(duration_ms={"a": False}),
                        dict(duration_ms={"publish": 1}), dict(duration_ms={"missing": 5}),
                        dict(accepted=commitment(self.plan, self.targets))):
            opts = dict(capacity=2, handoff_ms=10)
            opts.update(changes)
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                delivery.delivery(self.plan, self.targets, {}, **opts)
        self.assertEqual(self.calls, [])

    def test_draft_cli_groups_reads_without_creating_sessions(self):
        for key in ("a", "b", "c"):
            self.add(key, owner="lead")
        request = dict(plan=self.plan, targets=self.targets, receipts={}, control="continue")
        cmd = [sys.executable, "-B", "Tools/core.py", "delivery", "--sessions", "3",
               "--handoff-ms", "5", "--duration-ms", "a", "20",
               "--duration-ms", "b", "20", "--duration-ms", "c", "2"]
        p = subprocess.run(cmd, input=json.dumps(request), text=True, capture_output=True,
                           cwd=Path(__file__).resolve().parents[2], timeout=30)
        self.assertEqual(p.returncode, 1, p.stdout)
        result = json.loads(p.stdout)
        self.assertEqual(result["continuation"]["read_groups"], [["a", "c"], ["b"]])
        self.assertFalse(result["bound"])
        self.assertNotIn("sessions", result)

    def test_active_worker_does_not_hide_an_independent_local_write(self):
        self.add("b", kind="write")
        task = session_batch(self.plan, self.targets, {}, capacity=1,
                             accepted=commitment(self.plan, self.targets))[0]
        self.rows["a"] = dict(binding=task["binding"], state="RUNNING", evidence="job 1")
        self.assertEqual(self.decide(), dict(action="CHECK_SCOPE", steps=["b"]))
        self.assertEqual(self.decide(capacity=1), dict(action="OBSERVE", steps=["a"]))
        self.assertEqual(self.drive(writes=["b"])["continuation"], dict(action="OBSERVE", steps=["a"]))
        self.assertEqual(self.calls, ["b"])

    def test_resume_around_running_uncertain_or_blocked_work(self):
        self.add("c", owner="a")
        task = session_batch(self.plan, self.targets, {}, capacity=1,
                             accepted=commitment(self.plan, self.targets))[0]
        self.rows["a"] = dict(binding=task["binding"], state="RUNNING", evidence="job 1")
        self.assertEqual(self.decide(), dict(action="PLAN_READS", steps=["b"]))
        self.assertEqual(self.decide(capacity=1), dict(action="OBSERVE", steps=["a"]))
        self.assertEqual(self.drive()["continuation"], dict(action="OBSERVE", steps=["a"]))
        self.assertEqual(self.calls, ["b"])
        self.rows["a"]["state"] = "UNCERTAIN"
        self.assertEqual(self.drive()["continuation"], dict(action="RECONCILE", steps=["a"]))
        self.rows["a"]["state"] = "BLOCKED"
        self.assertEqual(self.drive()["continuation"], dict(action="BLOCKED", steps=["a"]))
        self.assertEqual(self.calls, ["b", "c"])
        self.rows["a"]["state"] = "PASS"
        self.assertEqual(self.drive()["continuation"], dict(action="FINISH"))
        self.assertEqual(self.calls, ["b", "c"])

    def test_no_silent_restart_after_call_limit_or_zero_capacity(self):
        self.assertEqual(self.drive(capacity=0)["continuation"], dict(action="CHECK_CAPACITY"))
        self.assertEqual(self.drive(max_calls=0)["continuation"], dict(action="CHECK_LIMIT"))
        self.assertEqual(self.calls, [])
        self.assertEqual(self.drive(max_calls=1)["continuation"], dict(action="CHECK_LIMIT"))
        self.assertEqual(self.drive(max_calls=1)["continuation"], dict(action="FINISH"))
        self.assertEqual(self.calls, ["a", "b"])

    def test_limits_and_intake(self):
        for change in (dict(capacity=-1), dict(capacity=True), dict(capacity=5), dict(accepted=None),
                       dict(accepted="f" * 64), dict(writes="a"), dict(writes=["a"]),
                       dict(max_calls=True), dict(max_calls=-1)):
            with self.assertRaises(ValueError):
                self.drive(**change)
        self.assertEqual(self.drive(capacity=0)["calls_used"], 0)
        self.assertEqual(self.drive(max_calls=0)["calls_used"], 0)
        self.assertEqual(self.calls, [])
        self.assertEqual(self.drive(max_calls=1)["calls_used"], 1)
        self.assertEqual(self.calls, ["a"])

    def test_planning_cli_requires_pin_and_does_not_execute(self):
        self.add("b", kind="write")
        request = dict(plan=self.plan, targets=self.targets, receipts={}, control="continue")
        pin = commitment(self.plan, self.targets)

        def call(*args):
            p = subprocess.run([sys.executable, "-B", "Tools/core.py", "delivery", *args],
                               cwd=Path(__file__).resolve().parents[2], input=json.dumps(request),
                               capture_output=True, text=True, timeout=30)
            return p.returncode, json.loads(p.stdout)

        self.assertEqual(call("--sessions", "2")[0], 2)
        self.assertEqual(call("--write-id", "b")[0], 2)
        self.assertNotIn("sessions", call("--accepted", pin)[1])
        self.assertEqual(call("--accepted", pin)[1]["continuation"],
                         dict(action="PLAN_READS", steps=["a"]))
        code, out = call("--accepted", pin, "--sessions", "2", "--write-id", "b")
        self.assertEqual(code, 1)
        self.assertEqual([t["id"] for t in out["sessions"]], ["a", "b"])
        self.assertEqual(out["continuation"], dict(action="RESERVE", steps=["a", "b"]))
        self.assertFalse(out["deliverable"])
        self.assertEqual(out["running"], {})

        self.guarded_review()
        self.assertEqual(call("--accepted", pin, "--sessions", "2")[0], 2)
        pin = commitment(self.plan, self.targets)
        code, out = call("--accepted", pin, "--sessions", "2", "--write-id", "publish")
        self.assertEqual(code, 1)
        self.assertEqual([(t["id"], t["owner"]) for t in out["sessions"]],
                         [("a", "first"), ("b", "second")])
        self.assertEqual(out["waiting"]["publish"], ["a", "b"])
