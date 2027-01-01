"""Optional, bounded follow-through reminders. A reminder is never a test receipt."""
from contextlib import closing
from hashlib import sha256
import json
import os
import re
import sqlite3
import stat

if __package__:
    from . import feedback_items as items
else:
    import feedback_items as items


REPORT = re.compile(
    r"(?:의뢰|요청|작업|부탁|약속).{0,28}(?:잊|깜빡|빼먹|누락|놓쳤|덜\s*했|"
    r"(?:전부|모두|다|끝까지).{0,15}(?:안\s*했|못했|않았|안\s*하|못하))"
    r"|(?:한쪽|일부|하나)만.{0,12}(?:끝냈|처리했|완료했|했잖)|(?:또|계속|자꾸).{0,16}(?:물어|질문하)"
    r"|\byou (?:only (?:finished|did|completed)|forgot (?:the|my)|keep asking)\b", re.I
)
DELEGATE = re.compile(
    r"(?:질문|물어보|묻|물어|확인받)(?:을|를|하)?지?\s*말고|(?:알아서|자율적으로)\s*(?:전부|모두|다)?\s*(?:진행|처리|완료|해)"
    r"|(?:without asking|don't ask me|do not ask me|proceed autonomously)\b", re.I
)
GOAL = re.compile(
    r"(?:^|\n)\s*(?:목표(?:는|로|\s*[:：])|goal\s*:).{0,140}"
    r"(?:해\s*줘|해\s*주세요|진행하라|\b(?:implement|verify|fix|deliver|complete)\b)|"
    r"(?:끝까지|(?:끝날|마칠|완료될|달성할)\s*때까지)\s*(?:계속\s*)?(?:(?:진행|수행|작업|처리|계속|완료)\s*)?(?:해|하라|하도록)"
    r"|\b(?:keep (?:going|working)|continue|work|proceed)\b.{0,50}\buntil\b.{0,60}"
    r"\b(?:done|completed?|finished|verified|pass(?:es)?|met|achieved)\b", re.I
)
DISCUSSION = re.compile(
    r"\?\s*$|(?:설명|번역|요약)해|(?:방법|의미|뜻).{0,16}알려|\b(?:explain|translate|summari[sz]e|how to|why)\b", re.I
)
HOLD = re.compile(
    r"잠시\s*멈|일시\s*중지|멈춰|(?:중지|보류)(?:해|하자|[.!。\s]*$)|진행하지\s*마"
    r"|\bpause\b|\bstop(?: now| here| for now| until| this| the work|[.!\s]*$)"
    r"|\b(?:do not|don['’]t) continue\b", re.I
)
SERIAL = re.compile(
    r"순차|혼자|(?:병렬|서브\s*에이전트).{0,18}(?:없이|금지|말고|지\s*마|지\s*말)"
    r"|\b(?:serially|sequentially|alone|(?:no|without) (?:sub[- ]?agents?|parallel(?:ism)?|delegation)"
    r"|(?:do not|don['’]t|never) (?:delegate|(?:use|spawn|launch) (?:any )?(?:sub[- ]?agents?|parallel)))\b", re.I
)
REVOKE = re.compile(r"먼저\s*(?:질문|물어|확인받)|(?:진행|작업)\s*전에\s*(?:물어|확인)|\bask me first\b", re.I)
CANCEL = re.compile(r"(?:작업|의뢰|요청|전부|모두)\s*(?:은|는|을|를)?\s*(?:취소|그만|중단)|\bcancel (?:everything|the task)\b", re.I)
RESUME = re.compile(
    r"(?:(?:응|네|그럼|이제|좋아)[,.!]?\s*)?"
    r"(?:(?:이어서\s*)?(?:(?:이전|기존|하던|중단된)\s*(?:의뢰|요청|작업|일)|남은\s*(?:것|거|작업|항목|부분))"
    r"(?:을|를)?\s*(?:(?:이어서|계속|마저)\s*)?(?:진행|처리|완료|재개|계속|마저|이어서)"
    r"|(?:계속|이어서|마저|재개)(?:\s*(?:작업|진행|처리))?)\s*(?:해(?:\s*(?:줘|주세요))?|하자|하라)?"
    r"|(?:please\s+)?(?:(?:continue|resume)"
    r"(?: (?:with )?(?:the )?(?:(?:previous|earlier|paused) )?(?:work|task|request))?"
    r"|keep going|finish the rest)", re.I
)
HANDOFF = re.compile(
    r"(?:계속|진행|시작|해드|해\s*드|수정|병합|처리|할까|할지|해볼).{0,16}(?:할까요|릴까요|볼까요|까요\?|알려\s*주|알려줘)"
    r"|원하(?:시|신다)면.{0,50}(?:진행|처리|해드|하겠|해\s*드|할게)"
    r"|\b(?:shall I|should I|would you like me to|let me know if I should)\s+(?:continue|finish|proceed|do|fix|run|start)\b"
    r"|직접\s*(?:명령어?|테스트|검사).{0,14}실행.{0,18}(?:결과|출력|로그).{0,10}(?:보내|알려|공유)해?\s*주"
    r"|\b(?:please |you (?:can|should) )?run (?:the |this )?(?:tests?|command|checks?)\b"
    r".{0,30}\b(?:send|paste|share)\b.{0,16}\b(?:output|results?|logs?)\b", re.I
)
REQUESTED_CHECK = re.compile(
    r"(?:검증|테스트|검사)(?:까지|도|를|을)?\s*해\s*(?:줘|주세요)"
    r"|\b(?:run (?:the )?(?:tests?|checks?|test suite)|verify (?:the |this )?(?:fix|change|result))\b", re.I
)
# A waived cost must not hide a separate pending permission in the same answer.
WAIVED = re.compile(
    r"(?:^|(?<=[.!?。]))\s*(?:(?:추가\s*)?(?:승인|권한|비용)(?:은|는|이|가)?\s*"
    r"(?:필요|발생)\s*(?:없음|없습니다|하지\s*않(?:습니다|음))"
    r"|no (?:extra cost|additional cost|approval (?:needed|required)))(?=\s*(?:[.!。]|$))", re.I | re.M
)
DECISION = re.compile(
    r"(?:승인|권한|로그인|인증|결정|선택|동의|추가\s*비용).{0,12}(?:필요|요청|대기|발생|없어)"
    r"|(?<!no )\b(?:approval|permission|consent|authentication|sign[- ]in|decision)\b"
    r"(?: is| still| now| remains){0,3} (?:required|needed|pending|missing)\b"
    r"|\b(?:need|await|waiting for|require)(?:s|ing)?\b.{0,18}\b(?:approval|permission|consent|decision)\b"
    r"|\b(?:extra cost|additional cost|uncertain outcome|cannot access|no access to)\b"
    r"|접근할 수 없|(?:다른|원격)\s*(?:PC|기기).{0,12}(?:접속|접근).{0,8}(?:못|없)",
    re.I,
)
LIMIT = re.compile(
    r"(?:분석|설명|이유|검토|계획|원인|방법)만|(?:진행|작업|실행|수정|테스트|검증)(?:은|는)?\s*"
    r"(?:하지\s*(?:마|말)|없이|말고|금지)|읽기\s*전용|(?:only|just) explain|\bdo not (?:run|change|fix|edit)", re.I
)
TASK = re.compile(r"고쳐|수정해|수정하|개선해|구현해|추가해|추가하|검증해|테스트해|만들어|반영해|\b(?:fix|implement|verify|add|update)\b", re.I)
UNFINISHED = re.compile(r"미완료|미검증|보류(?!\s*0\s*[개건])|확인하지 못|남았|확인할 수 없|차단|하지 않|권한이 없|unverified|pending|blocked", re.I)
TOTAL = re.compile(r"(?:전체|전부|모든|모두|다 끝).{0,24}(?:완료|해결|마쳤|끝냈|통과)|\b(?:all done|everything (?:is )?(?:complete|done))\b", re.I)
NUMERIC = re.compile(r"(?m)^\s*(?:\d+[.)]|[-*])\s+")
ACTION_LIMIT = re.compile(r"^(?:왜|어떻게|무엇|what|how|why).{0,160}\?\s*$", re.I)
HINT = " Reconcile all active requests, including earlier omissions. Continue authorized work without routine handoffs. Respect limits."
GOAL_HINT = (
    " Resume from verified effects. Observe active work without replay. Collect results, resolve failures "
    "and verify the goal. Honor stops and required decisions. No new authority."
)


def is_continuation(clean):
    """Only a standalone request to resume may import earlier obligations."""
    return bool(RESUME.fullmatch(clean.strip().rstrip(".!。").strip()))


def asks_for_earlier(clean):
    """An ordinary 'continue' must never jump over a different task."""
    return is_continuation(clean) and bool(re.search(
        r"이전|중단된|남은|\b(?:previous|earlier|paused)\b", clean, re.I))


def named(clean, review):
    if not review and (not TASK.search(clean) or ACTION_LIMIT.search(clean)):
        return []
    if LIMIT.search(clean) or HOLD.search(clean) or REVOKE.search(clean):
        return []
    # In a coordinated goal, the second imperative introduces a subject.
    # "Fix the build and verify the upgrade" names build and upgrade.
    subjects = clean
    if GOAL.search(clean):
        subjects = re.sub(r"\band\s+(?:verify|test|fix|update)\s+the\s+(?=\w)", "and ", clean, flags=re.I)
    found = items.items(subjects)
    # In a coordinated pair of multi-word package names the words adjacent to
    # the conjunction are fragments. Package verification handles these.
    if not review and not NUMERIC.search(clean) and re.search(
            r"\b[A-Z]\w*\s+[A-Z]\w*(?:과|와|랑|,| and)\s+[A-Z]\w*\s+[A-Z]\w*", clean):
        return []
    if review or (found and (len(NUMERIC.findall(clean)) >= 2 or
                              all(any(x.isascii() for x in row) for row in found))):
        return found
    return []


def keys(event, cwd):
    def key(label):
        return sha256(json.dumps(["follow-v1", os.path.normcase(str(cwd)), event["session_id"], label],
                                 ensure_ascii=True).encode("ascii")).hexdigest()
    return key(None), key(event["turn_id"])


def checked(path):
    if os.path.lexists(path):
        info = path.lstat()
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or path.resolve(strict=True) != path
                or getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 1024)):
            raise ValueError("unsafe follow-through store")
        return True
    return False


def load(raw):
    rows = json.loads(raw)
    if (not isinstance(rows, list) or len(rows) > items.MAX_ITEMS or
            not all(isinstance(row, list) and 1 <= len(row) <= 3 and
                    all(isinstance(x, str) and re.fullmatch("[0-9a-f]{32}", x) for x in row) for row in rows)):
        raise ValueError("invalid pending items")
    return rows


SUSPENDED = -1


def suspend_handoff(store, cwd, event):
    """Honor a later limit on this turn without dismissing any named work."""
    db = store / "feedback-scope-v1.sqlite3"
    if checked(db):
        with closing(sqlite3.connect(db.as_uri() + "?mode=rw", uri=True, timeout=0.35)) as con, con:
            con.execute("UPDATE turns SET auto=? WHERE session=? AND id=?", (SUSPENDED, *keys(event, cwd)))


def submit(store, cwd, event, clean, groups):
    """Anchor only named obligations. A new question never inherits work or permission."""
    db = store / "feedback-scope-v1.sqlite3"
    report = bool(REPORT.search(clean))
    cancel, revoke = bool(CANCEL.search(clean)), bool(REVOKE.search(clean))
    hold = bool(HOLD.search(clean))
    if not cancel and (revoke or hold):
        suspend_handoff(store, cwd, event)
    if not (cancel or revoke) and hold:
        return ""
    limited = bool(DISCUSSION.search(clean))
    if not (report or cancel or revoke or groups) and limited:
        return ""
    goal = not (limited or revoke) and bool(GOAL.search(clean))
    delegate = bool(DELEGATE.search(clean)) or goal
    resume = not revoke and is_continuation(clean)
    requested_check = (not (limited or revoke or LIMIT.search(clean))
                       and not re.search(r"\b(?:don['’]t|never|do not)\s+(?:run|verify)\b", clean, re.I)
                       and REQUESTED_CHECK.search(clean))
    if not checked(db) and not (groups or delegate or report or requested_check):
        return ""
    session, turn = keys(event, cwd)
    salt = bytes.fromhex(session)
    with closing(sqlite3.connect(db.as_uri() + "?mode=rwc", uri=True, timeout=0.35)) as con, con:
        con.execute("PRAGMA foreign_keys=ON")
        con.execute("CREATE TABLE IF NOT EXISTS turns (session TEXT, id TEXT PRIMARY KEY, "
                    "auto INTEGER, items TEXT, resume INTEGER, report INTEGER, remaining TEXT)")
        con.execute("CREATE TABLE IF NOT EXISTS origins (id TEXT PRIMARY KEY REFERENCES turns(id) ON DELETE CASCADE, "
                    "source TEXT REFERENCES turns(id) ON DELETE CASCADE)")
        con.execute("BEGIN IMMEDIATE")
        if cancel:
            con.execute("DELETE FROM turns WHERE session=?", (session,))
            return ""
        existing = con.execute("SELECT auto FROM turns WHERE session=? ORDER BY rowid DESC LIMIT 1",
                               (session,)).fetchone()
        # 1 preserves the existing session reminder. 2 is goal-local, carried
        # only by explicit continuations. 3 covers a check on this turn only.
        # None of these reminders represents authority.
        prior = existing[0] if existing else 0
        auto = 0
        if not revoke and not limited:
            if prior == 1 or (delegate and not goal):
                auto = 1
            elif goal or (prior == 2 and resume):
                auto = 2
            elif requested_check:
                auto = 3
        # Preserve a boundary even when the new request names no items.
        if not (existing or groups or auto or report or revoke):
            return ""
        current = [sorted(items.digest(salt, "item:" + x) for x in group) for group in groups]
        pending = []
        if resume:
            earlier = asks_for_earlier(clean)
            for source, raw, prior_items, inherited in con.execute(
                    "SELECT original.id,original.remaining,original.items,original.resume FROM turns t "
                    "LEFT JOIN origins o ON o.id=t.id "
                    "JOIN turns original ON original.id=coalesce(o.source,t.id) AND original.session=t.session "
                    "WHERE t.session=? AND t.id<>? ORDER BY t.rowid DESC", (session, turn)):
                # Older stores also put copies of other tasks in remaining.
                # Only the original turn can contribute its own pending items.
                pending = load(raw)
                if inherited:
                    own = load(prior_items)[:-inherited]
                    pending = [group for group in pending if group in own]
                if pending or not earlier:
                    break
        pending = pending[:items.MAX_ITEMS - len(current)]
        packed = json.dumps(current + pending)
        inserted = con.execute("INSERT OR IGNORE INTO turns VALUES(?,?,?,?,?,?,?)",
                               (session, turn, int(auto), packed, len(pending), int(report), json.dumps(current)))
        if inserted.rowcount and pending:
            con.execute("INSERT INTO origins VALUES(?,?)", (turn, source))
        con.execute("DELETE FROM turns WHERE rowid IN (SELECT rowid FROM turns ORDER BY rowid DESC LIMIT -1 OFFSET 256)")
        auto, count, report = con.execute("SELECT auto,resume,report FROM turns WHERE id=?", (turn,)).fetchone()
        if auto == SUSPENDED:
            return ""
        hint = HINT if auto in (1, 2) or report or count else ""
        if auto and (goal or auto == 2):
            hint += GOAL_HINT
            if goal and not SERIAL.search(clean):
                hint += (" Keep required reviews independent. Use authorized subagents for optional work"
                         " when expected overlap outweighs startup, context and collection costs.")
        if count and _origin(con, turn):
            hint += f" Recheck {count} earlier unresolved item(s) from this conversation before closing."
        return hint


def _origin(con, turn):
    """Legacy copies have no verified source. Their original rows remain intact."""
    if con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='origins'").fetchone():
        return con.execute("SELECT source FROM origins WHERE id=?", (turn,)).fetchone()
    return None


def resumed_items(store, cwd, event):
    """A local verifier can match executed cases to a continuation without raw names."""
    db = store / "feedback-scope-v1.sqlite3"
    if not checked(db):
        return None
    session, turn = keys(event, cwd)
    with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True, timeout=0.35)) as con:
        if not _origin(con, turn):
            return None
        row = con.execute("SELECT items FROM turns WHERE session=? AND id=? AND resume>0 AND auto<>?",
                          (session, turn, SUSPENDED)).fetchone()
    return (bytes.fromhex(session), load(row[0])) if row else None


def named_results(answer, salt, groups):
    """Require an outcome per name even when the caller has verified all cases."""
    seen = set()
    for line in answer.splitlines():
        if not re.search(r"확인|통과|저장|완료|활성화|verified|passed|saved|enabled", line, re.I):
            continue
        if items.NEGATIVE.search(line) or re.search(r"미수신|거짓|수정\s*전|before|unverified", line, re.I):
            continue
        words = {items.digest(salt, "item:" + items.canonical(m[0])) for m in items.TOKENS.finditer(line)}
        seen.update(n for n, group in enumerate(groups) if words.intersection(group))
    return len(seen) == len(groups)


def finish(store, cwd, event, result, *, checked_here=False, linked=None):
    db = store / "feedback-scope-v1.sqlite3"
    if not checked(db):
        return result
    session, turn = keys(event, cwd)
    salt = bytes.fromhex(session)
    with closing(sqlite3.connect(db.as_uri() + "?mode=rw", uri=True, timeout=0.35)) as con, con:
        row = con.execute("SELECT auto,items,resume,report FROM turns WHERE session=? AND id=?",
                          (session, turn)).fetchone()
        if not row:
            return result
        auto, raw, resumed, report = row
        if auto == SUSPENDED:
            return result
        groups = load(raw)
        origin = _origin(con, turn) if resumed else None
        if resumed and not origin:
            groups = groups[:-resumed]
            resumed = 0
        answer = items.prose(event.get("last_assistant_message") or "")
        # A real pending decision must not turn a pause into an instruction
        # to proceed. Preserve outstanding items for the next explicit resume.
        decision = auto and DECISION.search(WAIVED.sub(" ", answer))
        if (decision and not TOTAL.search(answer)
                and not items.CHECK.search(answer) and not items.ACTION.search(answer)):
            return result
        missing, complete = items.assess(answer, salt, groups) if groups else ([], set())
        # A private adapter may supply a binding only after the actual, current
        # tests passed for every named item. This never comes from host JSON.
        reconciled = (resumed and not result and linked == (salt, groups)
                      and named_results(answer, salt, groups))
        if reconciled:
            complete.update(missing)
            missing = []
        if checked_here and not result:
            # The adapter has reconciled current item evidence against the
            # tests completed after the response. Never clear inherited gaps.
            complete.update(i for i in missing if i <= len(groups) - resumed)
            missing = [i for i in missing if i > len(groups) - resumed]
        reason = ""
        if (auto and HANDOFF.search(answer)
                and not (items.BLOCKED.search(answer) or decision or HOLD.search(answer))):
            reason = ("Review this handoff once. Run available authorized checks yourself. "
                      "If only the user can act, explain the dependency. Preserve stops and approvals.")
        if report and TOTAL.search(answer) and not UNFINISHED.search(answer) and not items.CHECK.search(answer):
            reason = "Unsupported completion after a missed request. Reconcile every outstanding action and its evidence."
        if missing and (not checked_here or any(i > len(groups) - resumed for i in missing)):
            reason = ((reason + " " if reason else "") +
                      "Unaccounted request item(s) " + ", ".join(map(str, missing)) + f" of {len(groups)}. "
                      "Check current items first, then unresolved earlier ones. Verify each or state a concrete blocker.")
        if reason:
            issue = "FBK-040 SCOPE: " + reason + " Do not repeat effects, invent evidence or infer new authority."
            if event["stop_hook_active"]:
                result = dict(systemMessage=(result.get("systemMessage", "") + " " + issue +
                                             " No further continuation.").strip())
            else:
                result = dict(decision="block", reason=(result.get("reason", "") + " " + issue).strip())
        # Only clear reminders, never certify success. Keep ambiguous, blocked and failed results open.
        partial = missing and all(x not in str(result) for x in ("AUTO ", "ARTIFACT ", "UNVERIFIED", "handoff"))
        if complete and (not result or partial):
            con.execute("BEGIN IMMEDIATE")
            # Delayed or repeated stops may only resolve the exact source
            # selected on submission. Never infer it from a reused item name.
            split = len(groups) - resumed
            resolved = {turn: [groups[i - 1] for i in complete if i <= split]}
            if origin:
                resolved[origin[0]] = [groups[i - 1] for i in complete if i > split]
            for key, done in resolved.items():
                if not done:
                    continue
                prior = con.execute("SELECT remaining FROM turns WHERE session=? AND id=?", (session, key)).fetchone()
                if not prior:
                    continue
                before = load(prior[0])
                after = [x for x in before if x not in done]
                if after != before:
                    con.execute("UPDATE turns SET remaining=? WHERE id=?", (json.dumps(after), key))
        return result
