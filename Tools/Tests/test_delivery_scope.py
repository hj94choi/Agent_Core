"""Exercise host task selection and v1 migration with disposable SQLite files."""
from copy import deepcopy
from pathlib import Path
import sqlite3
import tempfile
import unittest

from Agent_Harness.contracts import _digest
from Agent_Harness.delivery import commitment
from Agent_Harness.delivery_scope import Intakes, stop_reason


def task(goal, size=1):
    steps = {str(i): dict(owner="lead", target="source", kind="write", after=[],
                          action="Review change", accept="Verify change", retry="Check before retry")
             for i in range(size)}
    return dict(plan=dict(goal=goal, owner="lead", steps=steps), targets={"source": "a" * 40},
                receipts={}, control="continue")


def finish(request, state):
    data = deepcopy(request)
    revision = data["targets"]["source"]
    for key in data["plan"]["steps"]:
        binding = _digest([_digest(data["plan"]), key, revision, []])
        data["receipts"][key] = dict(binding=binding, state="PASS", evidence="private evidence")
    data["receipts"][key]["state"] = state
    return data


class DeliveryScopeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = Path(self.tmp.name).resolve()
        self.jobs = Intakes(self.store, "example-session")
        self.first = task("original private request", 4)
        self.other = task("different request")
        self.blocked = finish(self.first, "BLOCKED")

    def bind_first(self):
        self.jobs.submit("turn-one")
        self.jobs.record(self.first, initial=True)
        row = self.jobs.record(self.blocked, initial=False)
        self.assertEqual(row[1:5], ("BLOCKED", 3, 4, 0))
        return row

    def test_successive_tasks_and_late_delivery(self):
        first = self.bind_first()
        self.assertIn("BLOCKED 3/4", stop_reason(self.jobs.status(turn="turn-one")))
        self.assertIsNone(self.jobs.submit("turn-two"))
        self.assertIsNone(self.jobs.status())
        self.assertEqual(stop_reason(self.jobs.status(turn="turn-two")), "")
        self.assertIn("No registered intake", stop_reason(None, required=True))
        self.jobs.record(self.other, initial=True)
        with self.assertRaises(ValueError):
            self.jobs.record(self.blocked, initial=False)
        done = self.jobs.record(finish(self.other, "PASS"), initial=False)
        self.assertEqual(done[1], "COMPLETE")
        self.assertEqual(self.jobs.submit("turn-one"), first)
        self.assertEqual(self.jobs.status(), done)
        self.assertEqual(self.jobs.status(turn="turn-one"), first)
        self.assertEqual(stop_reason(self.jobs.status(turn="turn-two"), required=True), "")
        self.assertIsNone(self.jobs.status(turn="unknown"))
        self.assertEqual(self.jobs.submit("turn-three", resume=True), done)
        self.jobs.submit("turn-four")
        self.assertEqual(self.jobs.resume(first[0]), first)
        self.assertEqual(self.jobs.status(pin=done[0]), done)
        self.assertEqual(self.jobs.submit("turn-five", resume=True), first)
        data = self.jobs.path.read_bytes()
        for private in (b"example-session", b"turn-one", b"private request", b"private evidence"):
            self.assertNotIn(private, data)

    def test_continue_does_not_skip_an_unbound_turn(self):
        first = self.bind_first()
        self.assertIsNone(self.jobs.submit("different"))
        self.assertIsNone(self.jobs.submit("continue", resume=True))
        self.assertEqual(stop_reason(self.jobs.status(turn="continue")), "")
        self.assertEqual(self.jobs.status(pin=first[0]), first)
        self.assertEqual(self.jobs.resume(first[0]), first)

    def test_stop_uses_exact_binding_and_preserves_other_guards(self):
        self.bind_first()
        trigger = dict(hook_event_name="Stop", session_id="example-session", turn_id="turn-one",
                       stop_hook_active=False, last_assistant_message="Result")
        existing = dict(decision="block", reason="Check the current changes", other=True)
        self.jobs.submit("two")
        self.assertIn("BLOCKED 3/4", self.jobs.on_stop(trigger, existing)["reason"])
        self.assertIn(existing["reason"], self.jobs.on_stop(trigger, existing)["reason"])
        self.assertEqual(self.jobs.on_stop(dict(trigger, turn_id="two"), existing), existing)
        self.assertIn("No registered intake", self.jobs.on_stop(
            dict(trigger, turn_id="two"), {}, required=True)["reason"])
        self.assertEqual(self.jobs.on_stop(dict(trigger, stop_hook_active=True), {}), {})
        self.assertEqual(self.jobs.on_stop(dict(trigger, last_assistant_message=""), {}), {})
        with self.assertRaises(ValueError):
            self.jobs.on_stop(dict(trigger, turn_id=None), {})
        with self.assertRaises(ValueError):
            self.jobs.submit(None)

    def test_no_same_turn_replacement_or_cross_session_selection(self):
        first = self.bind_first()
        shorter = task(self.first["plan"]["goal"])
        for request in (shorter, self.other):
            with self.assertRaises(ValueError):
                self.jobs.record(request, initial=True)
            with self.assertRaises(ValueError):
                self.jobs.record(finish(request, "PASS"), initial=False)
        self.assertEqual(self.jobs.record(self.first, initial=True), first)
        self.assertEqual(self.jobs.status(), first)
        second = Intakes(self.store, "other-session")
        second.submit("turn-one")
        self.assertIsNone(second.status(pin=first[0]))
        with self.assertRaises(ValueError):
            second.resume(first[0])
        second.record(self.first, initial=True)
        self.assertEqual(second.status()[2], 0)
        self.assertEqual(self.jobs.status(), first)

    def complete_preview(self, jobs):
        jobs.submit("preview")
        jobs.record(self.other, initial=True)
        return jobs.record(finish(self.other, "PASS"), initial=False)

    def test_follow_up_starts_empty_after_completion_and_stop_tracks_it(self):
        parent = self.complete_preview(self.jobs)
        key = self.jobs.follow_up_key(self.first)
        self.assertRegex(key, r"^[0-9a-f]{64}$")
        with self.assertRaises(ValueError):
            self.jobs.record(self.first, initial=True)
        self.assertEqual(self.jobs.status(), parent)
        child = self.jobs.record(self.first, initial=True, follow_up=key)
        self.assertEqual(child[1:5], ("CONTINUE", 0, 4, 0))
        self.assertEqual(self.jobs.status(turn="preview"), child)
        trigger = dict(hook_event_name="Stop", session_id="example-session", turn_id="preview",
                       stop_hook_active=False, last_assistant_message="Result")
        self.assertIn("CONTINUE 0/4", self.jobs.on_stop(trigger, {})["reason"])
        with self.assertRaises(ValueError):
            self.jobs.record(self.first, initial=True, follow_up=key)
        with self.assertRaises(ValueError):
            self.jobs.record(finish(self.other, "PASS"), initial=False)
        self.jobs.record(finish(self.first, "PASS"), initial=False)
        self.assertEqual(self.jobs.on_stop(trigger, {}), {})
        self.assertEqual(self.jobs.status(pin=parent[0]), parent)
        with self.assertRaises(ValueError):
            self.jobs.follow_up_key(self.other)  # Never reuse a completed plan as new work.

    def test_follow_up_key_binds_plan_target_turn_and_session(self):
        parent = self.complete_preview(self.jobs)
        key = self.jobs.follow_up_key(self.first)
        for changed in (task("changed", 4), dict(self.first, targets={"source": "b" * 40}),
                        finish(self.first, "PASS"), dict(self.first, control="stop")):
            with self.assertRaises(ValueError):
                self.jobs.record(changed, initial=True, follow_up=key)
            self.assertEqual(self.jobs.status(), parent)
        other = Intakes(self.store, "another-session")
        self.assertEqual(self.complete_preview(other), parent)
        with self.assertRaises(ValueError):
            other.record(self.first, initial=True, follow_up=key)
        self.assertEqual(self.jobs.submit("next", resume=True), parent)
        with self.assertRaises(ValueError):
            self.jobs.record(self.first, initial=True, follow_up=key)
        current = self.jobs.follow_up_key(self.first)
        self.jobs.record(self.first, initial=True, follow_up=current)
        self.assertEqual(self.jobs.status(turn="preview"), parent)
        self.assertEqual(other.status(), parent)

    def test_follow_up_requires_an_unrestricted_host_turn_and_completed_parent(self):
        self.complete_preview(self.jobs)
        key = self.jobs.follow_up_key(self.first)
        revised = finish(self.other, "PASS")
        revised["receipts"]["0"]["evidence"] = "new review"
        self.jobs.record(revised, initial=False)
        with self.assertRaises(ValueError):
            self.jobs.record(self.first, initial=True, follow_up=key)
        key = self.jobs.follow_up_key(self.first)
        self.jobs.record(finish(self.other, "BLOCKED"), initial=False)
        with self.assertRaises(ValueError):
            self.jobs.record(self.first, initial=True, follow_up=key)
        self.assertEqual(self.jobs.status()[1], "BLOCKED")
        for state in ("unbound", "limited", "initial", "pause", "stop", "BLOCKED", "RUNNING", "UNCERTAIN"):
            with self.subTest(state=state):
                jobs = Intakes(self.store, state)
                jobs.submit("preview", limited=state == "limited")
                if state not in ("unbound", "limited"):
                    jobs.record(self.other, initial=True)
                    if state in ("pause", "stop"):
                        jobs.record(dict(self.other, control=state), initial=False)
                    elif state != "initial":
                        jobs.record(finish(self.other, state), initial=False)
                original = jobs.status()
                with self.assertRaises(ValueError):
                    jobs.follow_up_key(self.first)
                with self.assertRaises(ValueError):
                    jobs.record(self.first, initial=True, follow_up=key)
                self.assertEqual(jobs.status(), original)

    def test_failed_child_insert_preserves_parent_and_permits_retry(self):
        parent = self.complete_preview(self.jobs)
        key = self.jobs.follow_up_key(self.first)
        db = sqlite3.connect(self.jobs.path)
        self.addCleanup(db.close)
        db.execute("CREATE TRIGGER reject_child BEFORE INSERT ON tasks BEGIN SELECT RAISE(ABORT,'fail'); END")
        with self.assertRaises(sqlite3.IntegrityError):
            self.jobs.record(self.first, initial=True, follow_up=key)
        self.assertEqual(self.jobs.status(), parent)
        db.execute("DROP TRIGGER reject_child")
        child = self.jobs.record(self.first, initial=True, follow_up=key)
        links = db.execute("SELECT previous,child FROM follow_ups").fetchall()
        self.assertEqual(links, [(parent[0], child[0])])

    def test_migrate_legacy_summary_without_replacing_it(self):
        pin = commitment(self.first["plan"], self.first["targets"])
        row = (pin, "BLOCKED", 3, 4, 0, _digest(self.blocked))
        key = _digest(["intake-v1", "example-session"])
        with sqlite3.connect(self.jobs.path) as db:
            db.execute("CREATE TABLE pins (session TEXT PRIMARY KEY, pin TEXT, status TEXT, "
                       "passed INTEGER, required INTEGER, busy INTEGER, report TEXT)")
            db.execute("INSERT INTO pins VALUES(?,?,?,?,?,?,?)", (key, *row))
        self.addCleanup(db.close)
        self.assertEqual(self.jobs.status(), row)
        self.assertIsNone(self.jobs.status(turn="unrelated"))
        self.assertIsNone(self.jobs.submit("new"))
        self.assertIsNone(self.jobs.submit("continue", resume=True))
        self.jobs.record(self.other, initial=True)
        self.assertEqual(self.jobs.status(pin=pin), row)
        self.jobs.submit("resume-first")
        self.assertEqual(self.jobs.resume(pin), row)
        updated = self.jobs.record(finish(self.first, "PASS"), initial=False)
        self.jobs.submit("another")
        self.assertEqual(self.jobs.status(pin=pin), updated)
        self.assertEqual(db.execute("SELECT * FROM pins").fetchone(), (key, *row))

    def test_limited_turns_and_new_tasks_after_pause_or_stop(self):
        for control in ("pause", "stop"):
            with self.subTest(control=control):
                request = task(control)
                self.jobs.submit(control)
                self.jobs.record(request, initial=True)
                saved = self.jobs.record(dict(request, control=control), initial=False)
                self.assertEqual(stop_reason(saved), "")
                self.assertIsNone(self.jobs.submit("limited-" + control, limited=True, resume=True))
                with self.assertRaises(ValueError):
                    self.jobs.resume(saved[0])
                with self.assertRaises(ValueError):
                    self.jobs.record(self.other, initial=True)
                self.jobs.submit("fresh-" + control)
                self.jobs.record(task("different " + control), initial=True)
                self.assertEqual(self.jobs.status(pin=saved[0]), saved)

    def test_unsettled_actions_cannot_be_discarded_by_rebinding(self):
        for state in ("RUNNING", "UNCERTAIN"):
            with self.subTest(state=state):
                jobs = Intakes(self.store, state)
                jobs.submit("one")
                jobs.record(self.first, initial=True)
                pending = jobs.record(finish(self.first, state), initial=False)
                self.assertTrue(pending[4])
                jobs.submit("two")
                with self.assertRaises(ValueError):
                    jobs.record(self.other, initial=True)
                self.assertEqual(jobs.resume(pending[0]), pending)
                jobs.record(self.blocked, initial=False)
                jobs.submit("three")
                jobs.record(self.other, initial=True)
                self.assertEqual(jobs.status(pin=pending[0])[1], "BLOCKED")

    def test_invalid_requests_leave_no_binding(self):
        self.jobs.submit("start")
        with self.assertRaises(ValueError):
            self.jobs.record(self.blocked, initial=True)
        with self.assertRaises(ValueError):
            self.jobs.record(self.blocked, initial=False)
        self.assertIsNone(self.jobs.status())
        with self.assertRaises(ValueError):
            self.jobs.resume("not-a-pin")
        self.assertEqual(self.jobs.record(self.first, initial=True)[1], "CONTINUE")
