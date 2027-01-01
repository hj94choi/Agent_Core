"""Bind a delivery plan to a host turn without carrying unrelated reminders.

The trusted host supplies session and turn identities. A fresh submission starts
unbound. Only an explicit continuation or selection may reuse an earlier task.
The store contains digests, state and counts, never prompts or receipts.
"""
from contextlib import closing, contextmanager
import sqlite3

from .contracts import _digest, _fields, _require, _source, _text
from .delivery import commitment, delivery
from .feedback_scope import checked


_COLUMNS = "pin,status,passed,required,busy,report"


def _valid_pin(pin):
    _require(_source(pin) and len(pin) == 64, "Invalid intake identity")
    return pin


class Intakes:
    """The host serializes CLI submissions. Stop always supplies its exact turn."""

    def __init__(self, store, session):
        _require(_text(session) and len(session) <= 160, "Missing session")
        self.path = store / "delivery-v1.sqlite3"
        self.session = _digest(["intake-v1", session])

    @contextmanager
    def _open(self, *, write=False):
        exists = checked(self.path)
        _require(self.path.parent.resolve(strict=True) == self.path.parent, "Unsafe intake store")
        if not write and not exists:
            yield None
            return
        uri = self.path.as_uri() + ("?mode=rwc" if write else "?mode=ro")
        with closing(sqlite3.connect(uri, uri=True, timeout=1)) as db, db:
            if write:
                db.execute("BEGIN IMMEDIATE")
                db.execute("CREATE TABLE IF NOT EXISTS tasks (session TEXT, pin TEXT, status TEXT, "
                           "passed INTEGER, required INTEGER, busy INTEGER, report TEXT, PRIMARY KEY(session,pin))")
                db.execute("CREATE TABLE IF NOT EXISTS bindings (session TEXT, turn TEXT, pin TEXT, "
                           "limited INTEGER, UNIQUE(session,turn))")
                # Import only this session. Neither later submissions nor migration
                # can replace an updated task with the original v1 snapshot.
                if self._exists(db, "pins"):
                    db.execute("INSERT OR IGNORE INTO tasks SELECT session," + _COLUMNS +
                               " FROM pins WHERE session=?", (self.session,))
            yield db

    @staticmethod
    def _exists(db, table):
        return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone()

    def _binding(self, db, turn=None):
        if turn is not None:
            _require(_text(turn) and len(turn) <= 256, "Missing host turn")
            return db.execute("SELECT rowid,pin,limited,turn FROM bindings WHERE session=? AND turn=?",
                              (self.session, _digest(turn))).fetchone()
        return db.execute("SELECT rowid,pin,limited,turn FROM bindings WHERE session=? ORDER BY rowid DESC LIMIT 1",
                          (self.session,)).fetchone()

    def _read(self, db, pin):
        if not pin:
            return None
        return db.execute("SELECT " + _COLUMNS + " FROM tasks WHERE session=? AND pin=?",
                          (self.session, _valid_pin(pin))).fetchone()

    def status(self, *, turn=None, pin=None):
        """An unknown or unbound turn never falls through to a session result."""
        _require(turn is None or pin is None, "Choose a turn or an intake")
        if pin is not None:
            _valid_pin(pin)
        with self._open() as db:
            if db is None:
                return None
            if self._exists(db, "bindings"):
                bound = self._binding(db, turn)
                if pin is None and bound:
                    return self._read(db, bound[1])
                if pin is not None:
                    record = self._read(db, pin)
                    if record:
                        return record
            if turn is None and self._exists(db, "pins"):
                row = db.execute("SELECT " + _COLUMNS + " FROM pins WHERE session=?", (self.session,)).fetchone()
                if row and pin in (None, row[0]):
                    return row
        return None

    def submit(self, turn, *, resume=False, limited=False):
        """A duplicate or delayed submission cannot move the active CLI pointer."""
        _require(_text(turn) and len(turn) <= 256, "Missing host turn")
        with self._open(write=True) as db:
            existing = self._binding(db, turn)
            if existing:
                return self._read(db, existing[1])
            previous = None
            if resume and not limited:
                # An unbound task is a boundary too. Never search backward past it.
                previous = db.execute("SELECT pin FROM bindings WHERE session=? ORDER BY rowid DESC LIMIT 1",
                                      (self.session,)).fetchone()
                if not previous and self._exists(db, "pins"):
                    previous = db.execute("SELECT pin FROM pins WHERE session=?", (self.session,)).fetchone()
            pin = previous[0] if previous else None
            db.execute("INSERT INTO bindings VALUES(?,?,?,?)",
                       (self.session, _digest(turn), pin, int(limited)))
            return self._read(db, pin)

    def on_stop(self, event, result, *, required=False):
        """Keep the host's other checks. Never consult the CLI pointer at Stop."""
        if (event.get("hook_event_name") != "Stop" or event.get("stop_hook_active") is not False
                or not event.get("last_assistant_message")):
            return result
        _require(self.session == _digest(["intake-v1", event["session_id"]]), "Session mismatch")
        turn = event["turn_id"]
        _require(_text(turn), "Missing host turn")
        reason = stop_reason(self.status(turn=turn), required=required)
        if not reason:
            return result
        reason += (" Continue only eligible work, observe active checks and never repeat effects. "
                   "Preserve stop, scope limits, required approvals and exact output. Review once.")
        return dict(result, decision="block", reason=(result.get("reason", "") + " " + reason).strip())

    def resume(self, pin):
        """Select a known commitment for this turn. Grants and receipts never transfer."""
        with self._open(write=True) as db:
            record = self._read(db, _valid_pin(pin))
            _require(record is not None, "Unknown intake")
            self._bind(db, pin)
            return record

    def _bind(self, db, pin):
        current = self._binding(db)
        if current is None:
            # Standalone CLI use before the first host submission.
            db.execute("INSERT INTO bindings VALUES(?,?,?,0)", (self.session, "", pin))
        else:
            position, original, limited, _ = current
            _require(not limited and original in (None, pin), "Reconcile existing intake")
            db.execute("UPDATE bindings SET pin=? WHERE rowid=?", (pin, position))

    @staticmethod
    def _plan(request, initial):
        _fields(request, ("plan", "targets", "receipts", "control"))
        if initial:
            _require(request["receipts"] == {} and request["control"] == "continue",
                     "Start with an empty accepted plan")
        return commitment(request["plan"], request["targets"])

    def _follow_up(self, db, pin):
        _require(db is not None and self._exists(db, "bindings"), "Missing host turn")
        current = self._binding(db)
        _require(current and current[3] and not current[2], "Expected an unrestricted host turn")
        prior = self._read(db, current[1])
        _require(prior and prior[1] == "COMPLETE" and prior[2] == prior[3] and not prior[4],
                 "Reconcile the original intake first")
        _require(not self._read(db, pin), "A follow-up requires a new commitment")
        self._check_idle(db)
        # Include the turn even when a newer submission resumed the same plan.
        return current, _digest(["follow-up-v1", self.session, current[3], prior[0], prior[5], pin])

    def _check_idle(self, db):
        busy = db.execute("SELECT 1 FROM tasks WHERE session=? AND busy=1", (self.session,)).fetchone()
        _require(not busy, "Reconcile running or uncertain work first")

    def follow_up_key(self, request):
        """Bind a proposed continuation to its completed predecessor. Grants no authority."""
        pin = self._plan(request, True)
        with self._open() as db:
            return self._follow_up(db, pin)[1]

    def record(self, request, *, initial, follow_up=None):
        pin = self._plan(request, initial)
        with self._open(write=True) as db:
            old = self._read(db, pin)
            if follow_up is not None:
                _require(initial, "A follow-up starts with a new intake")
                current, expected = self._follow_up(db, pin)
                _require(expected == follow_up, "Stale follow-up selection")
                # Append the link, change the active selection and start the new
                # record in one transaction. The previous task stays addressable.
                db.execute("CREATE TABLE IF NOT EXISTS follow_ups (session TEXT, turn TEXT, previous TEXT, "
                           "child TEXT, PRIMARY KEY(session,child))")
                db.execute("INSERT INTO follow_ups VALUES(?,?,?,?)", (self.session, current[3], current[1], pin))
                db.execute("UPDATE bindings SET pin=? WHERE rowid=?", (pin, current[0]))
            elif initial:
                self._bind(db, pin)
                if old:
                    return old  # Never reset a stopped, incomplete or completed task.
                self._check_idle(db)
            else:
                active = self._binding(db)
                _require(old and (not active or (active[1] == pin and not active[2])),
                         "Reconcile the selected original intake")
                self._bind(db, pin)
            result = delivery(**request, accepted=pin)
            busy = bool(result["running"]) or any(
                item["reason"] == "RECONCILE" for item in result["blocked"].values())
            row = (pin, result["status"], len(result["passed"]), result["required"], int(busy), _digest(request))
            db.execute("INSERT OR REPLACE INTO tasks VALUES(?,?,?,?,?,?,?)", (self.session, *row))
            _require(self._read(db, pin) == row, "Unverified intake update")
            return row


def stop_reason(record, *, required=False):
    """Return only the delivery reminder. Preserve independent checks in the host."""
    if record is None:
        return "No registered intake. Check the original request before closing." if required else ""
    if record[1] in ("COMPLETE", "STOP", "PAUSE"):
        return ""
    message = "Bound intake %s %s/%s. Reconcile the original outcomes before closing." % record[1:4]
    if record[1] == "BLOCKED":
        message += " Report concrete blockers. Do not claim completion or perform gated operations."
    return message
