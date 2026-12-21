"""Bounded team reviews use local fixtures and never dispatch real agents."""
from copy import deepcopy
from threading import Barrier, Event, get_ident
import unittest

from Agent_Harness.orchestration import drive, drive_saved, orchestrate
from Tools.Tests.test_orchestration import answer, goal, observe, prepare


class ParallelReviewTests(unittest.TestCase):
    def setUp(self):
        self.example = goal()
        prepare(self.example)
        observe(self.example)
        self.record = None

    def host(self, stage, tasks):
        return {t["id"]: self.example["replies"][t["id"]] for t in tasks}

    def saved(self, dispatch, **options):
        def save(old, new):
            self.assertEqual(old, self.record)
            self.record = new
            return True
        return drive_saved(dict(brief=goal()["brief"]), dispatch, read=lambda: self.record,
                           save=save, review_workers=2, **options)

    def test_both_review_phases_overlap_but_writes_and_verification_stay_serial(self):
        owner = get_ident()
        gate = Barrier(2, timeout=5)
        serial = []

        def host(stage, tasks):
            if stage in ("propose", "challenge"):
                self.assertNotEqual(get_ident(), owner)
                self.assertEqual(len(tasks), 2)
                gate.wait()
            else:
                self.assertEqual(get_ident(), owner)
                serial.append(stage)
            return self.host(stage, tasks)

        request = goal()
        result = drive(request, host, review_workers=2, max_calls=6)
        self.assertEqual(result.pop("calls_used"), 6)
        self.assertEqual(serial, ["implement", "verify"])
        self.assertEqual(result, drive(goal(), self.host))
        self.assertEqual(list(request["replies"]), list(self.example["replies"]))

    def test_single_adaptive_default_and_last_call_remain_one_batch(self):
        for mode, workers, limit in [("single", 4, 4), ("adaptive", 4, 4), ("team", 1, 4), ("team", 4, 1)]:
            request = goal()
            request["brief"]["mode"] = mode
            if mode == "adaptive":
                request["brief"]["specialists"] = []
            self.example = deepcopy(request)
            prepare(self.example)
            observe(self.example)
            sizes = []

            def host(stage, tasks):
                sizes.append(len(tasks))
                return self.host(stage, tasks)

            result = drive(request, host, max_calls=limit, review_workers=workers)
            self.assertEqual(sizes, [4, 4, 1, 1][:limit])
            self.assertEqual(result["calls_used"], limit)
            if limit == 1:
                self.assertEqual((result["stage"], result["pause"]), ("challenge", "CALL_LIMIT"))

    def test_invalid_width_never_calls_host(self):
        for workers in (True, 0, -1, 5, 1.5, None):
            with self.assertRaises(ValueError):
                drive(goal(), self.fail, review_workers=workers)

    def test_cross_group_reply_and_invalid_partial_do_not_reach_request(self):
        all_roles = orchestrate(goal())["tasks"]

        def impersonate(stage, tasks):
            return self.host(stage, [next(t for t in all_roles if t not in tasks)])

        def malformed(stage, tasks):
            return {tasks[0]["id"]: {"actor": tasks[0]["role"]}}

        for dispatch in (impersonate, malformed):
            request = goal()
            with self.assertRaises(ValueError):
                drive(request, dispatch, review_workers=2)
            self.assertEqual(request, goal())

    def test_partial_saved_batch_resumes_only_missing_role(self):
        def partial(stage, tasks):
            return self.host(stage, [t for t in tasks if t["role"] != "design"])

        first = self.saved(partial, start_calls=7)
        self.assertEqual([t["role"] for t in first["tasks"]], ["design"])
        self.assertEqual((first["calls_used"], len(self.record["replies"])), (2, 3))
        done = self.saved(self.host)
        self.assertEqual((done["status"], done["calls_left"]), ("REVIEWED", 0))

    def test_failed_group_joins_peers_and_reconciles_reserved_batch_without_replay(self):
        joined = Event()
        gate = Barrier(2, timeout=5)
        observed = {}

        def interrupt(stage, tasks):
            self.assertEqual((self.record["used"], len(self.record["pending"])), (2, 4))
            gate.wait()
            if tasks[0]["role"] == "function":
                raise TimeoutError("unknown review outcome")
            observed.update(self.host(stage, tasks))
            joined.set()
            return observed

        with self.assertRaises(TimeoutError):
            self.saved(interrupt, start_calls=6)
        self.assertTrue(joined.is_set())
        blocked = self.saved(self.fail)
        self.assertEqual((blocked["pause"], blocked["calls_left"]), ("RECONCILE", 4))
        self.assertEqual(self.record["replies"], {})
        resumed = self.saved(self.fail, resolution=dict(ticket=blocked["ticket"], answers=observed))
        self.assertEqual(len(resumed["tasks"]), 2)
        self.assertEqual(self.record["replies"], observed)

    def test_explanations_preserve_block_and_trace_candidates_against_observations(self):
        request = goal()
        prepare(request)
        blocked = deepcopy(request)
        blocked["replies"][next(reversed(blocked["replies"]))]["verdict"] = "block"
        result = orchestrate(blocked, explain=True)
        self.assertEqual(result["status"], "HOLD")
        self.assertEqual(result["disputes"]["design"]["attempts"], [])
        self.assertEqual(result["disputes"]["design"]["reviewer"], "function")
        observe(request, ms=9, status="FAIL")
        for task in orchestrate(request)["tasks"]:
            answer(request, task, cause="Redundant paint", fix="Remove duplicate")
        observe(request, ref="c" * 40)
        result = orchestrate(request, explain=True)
        disputes = result.pop("disputes")
        self.assertEqual(result, orchestrate(request))
        design = disputes["design"]["attempts"]
        self.assertEqual([r["evidence"]["no-bar"]["status"] for r in design], ["FAIL", "PASS"])
        self.assertEqual([r["candidate"] for r in design], ["b" * 40, "c" * 40])
        perf = disputes["performance"]["attempts"]
        self.assertEqual([r["evidence"]["latency"]["score"]["after"] for r in perf], [9, 8])
        self.assertEqual(disputes["future"]["attempts"][0]["decision"]["decision"], "defer")
