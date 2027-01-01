"""Route trusted local prompt/stop events to FBK-040. No chat log, model or network."""
import json
import os
from pathlib import Path
import re
import shlex
import sqlite3
import sys
import unicodedata

from . import feedback_items, feedback_scope, task_scope
from .feedback import _key, _location, observation, record, reported
from .git_source import SourceError, git, resolve_commit
from .verification import _unique_fields

SCREEN = (
    "FBK-040: Check this message in context for each direct or implied correction, including a "
    "missed correction. Start review now without another request. Distinguish quotes and "
    "questions. Honor stop and explanation-only requests. Follow the user's scope. Check the expected and actual result and existing "
    "evidence. Fix authorized causes, verify the affected path, and report evidence or a "
    "specific remaining blocker. A note alone cannot resolve a defect."
)
RECHECK = (
    "FBK-040: Recheck the original report against the work already done. Address any omission "
    "within the original authority. Respect explicit limits including stop or explanation only. "
    "Give the cause, correction and tested result or precise "
    "blocker. For a question or false alarm explain the evidence. Do not replay side effects, "
    "expose private data, or infer new permission from this reminder."
)
# A second, conservative cue for a missed review. Send the semantic check on every prompt,
# including indirect corrections outside these languages. Only the host can apply it.
CUES = {
    "scope": r"(?:맥락|지침|규칙|조건|요청).{0,32}(?:지키지|어기|위반|어겼|무시|빼먹)"
             r"|(?:너|네|맘|마음)대로.{0,28}(?:제거|삭제|지우|지웠|바꾸|바꿨|해버)"
             r"|(?:지워|삭제해)버린|(?:한|해달란|요청한)\s*적이?\s*없|왜.{0,22}(?:제멋대로|멋대로)"
             r"|(?:불필요|쓸[데대]없|같은).{0,12}(?:질문|재승인|허락|승인).{0,26}(?:계속|반복|또|화가)"
             r"|\byou (?:didn.t|did not|haven.t|never) (?:follow|check|verify|test|fix|apply|listen)\b",
    "omission": r"(?:또|다시|계속|자꾸|왜|절차|요청|지침|조건|약속).{0,36}(?:누락|빠뜨|빼먹|무시|어겼|안\s*지|건너뛰)"
                r"|\byou(?:'ve| have)? (?:again )?(?:skipped|missed|ignored|forgot|omitted)\b|また.{0,20}忘れ",
    "oversight": r"(?:누락|빠뜨|빼먹)(?:했|렸|된|한)|(?:빠졌|빠져\s*있|잊었|누락됐)(?:어|잖|네)"
                 r"|(?:확인|검증|실행|테스트).{0,12}안\s*해\s*봤|(?:똑같|그대로|다르)잖아",
    "recurrence": r"(?:또|다시|계속|여전히|아직도|자꾸).{0,36}(?:같은|똑같|문제|오류|안\s*[되돼됨해했]|실패|반복|물어|허락|승인|질문)"
                  r"|(?:번|차례).{0,16}(?:말했|얘기했|이야기했|지적했)|했잖아|몇\s*번을|수백\s*번"
                  r"|\b(?:still (?:fails?|broken|doesn.t work)|same (?:problem|error|issue) again)\b"
                  r"|また同じ|まだ動かない",
    "evidence": r"(?:확인|검증|실행).{0,16}(?:안\s*하|안\s*했|없이|않).{0,24}(?:완료|성공|통과|됐)"
                r"|\byou (?:claimed|said).{0,45}\b(?:but|without|never)\b",
    "mismatch": r"틀렸|잘못됐|제대로.{0,12}안\s*[되돼했해]|(?:다운로드|업데이트|실행|작동|반영|표시|표기|저장|재생)"
                r".{0,10}안\s*[되돼됨]|(?:맘|마음)대로.{0,18}(?:바꿨|변경|바꾸)|\byou (?:were|are|got it) wrong\b"
                r"|間違っている",
}
LIMIT = 1_048_576


def cues(prompt):
    # Ignore conventional quoted samples. A cue is a lead, never a verified finding.
    hits, fence = set(), ""
    for line in unicodedata.normalize("NFKC", prompt).lower().splitlines():
        line = line.strip()
        if fence:
            if line.startswith(fence):
                fence = ""
            continue
        if line.startswith(("```", "~~~")):
            fence = line[:3]
            continue
        if line.startswith(">"):
            continue
        line = re.sub(r'"[^"\n]*"|“[^”\n]*”|「[^」\n]*」|`[^`\n]*`', "", line)
        line = feedback_items.STATUS_PAIR.sub(" ", line)
        if line:
            hits.update(name for name, pattern in CUES.items() if name not in hits and re.search(pattern, line))
    return sorted(hits)


def addressed(answer):
    """Limit nuisance reminders. These cues never validate a fix or close a report."""
    if not answer:
        return False
    answer = answer.lower()
    if re.search(r"미확인|확인할 수 없|권한이 없|검증 불가|차단|실행하지 못|未確認|権限がな|\bblocked by\b|could not verify", answer):
        return bool(re.search(r"때문|없어|필요|권한|장치|제한|환경|부족|利用でき|権限|because|blocked by|missing|unavailable", answer))
    cause = re.search(r"원인|때문|누락|빠졌|잘못|오류|原因|\bcause\b|\bbecause\b", answer)
    action = re.search(r"수정했|변경했|고쳤|정정했|복구했|반영했|修正し|\b(?:fixed|changed|updated|corrected)\b", answer)
    check = re.search(r"통과|재현했|검증했|확인했|실패했|確認し|合格|\b(?:passed|verified|reproduced|failed)\b", answer)
    return bool(cause and action and check)


def context(text):
    return dict(hookSpecificOutput=dict(hookEventName="UserPromptSubmit", additionalContext=text))


def handle(event, repo, store, *, check=None):
    if type(event) is dict and check is not None and event.get("hook_event_name") == "Interrupt":
        from .completion_gate import apply
        return apply(event, repo, store, check, {})
    if type(event) is not dict or event.get("hook_event_name") not in ("UserPromptSubmit", "Stop"):
        raise ValueError
    for key in ("cwd", "session_id", "turn_id"):
        if not isinstance(event.get(key), str) or not event[key].strip():
            raise ValueError
    cwd = Path(event["cwd"])
    if not cwd.is_absolute() or not cwd.resolve(strict=True).is_relative_to(repo):
        return {}
    cwd = cwd.resolve(strict=True)
    _location(repo, store)
    submit = event["hook_event_name"] == "UserPromptSubmit"
    proof = _key(["prompt-review", event["session_id"], event["turn_id"]])

    def gate(result, *, limited=False):
        if check is None:
            return result
        from .completion_gate import apply
        if submit:
            limited = limited or bool(feedback_scope.HOLD.search(clean) or feedback_scope.REVOKE.search(clean))
        return apply(event, repo, store, check, result, limited=limited)

    if submit:
        prompt = event.get("prompt")
        if type(prompt) is not str:
            raise ValueError
        clean = feedback_items.prose(prompt)
        if feedback_scope.CANCEL.search(clean) or re.search(
                r"(?:중단|그만|멈춰|stop|그만해|작업.{0,5}중단해|더\s*진행하지\s*마|답하지\s*마|\bstop (?:now|working)\b|do not continue)[.!。\s]*$",
                prompt, re.IGNORECASE):
            feedback_scope.submit(store, cwd, event, "cancel the task", [])
            return gate({}, limited=True)
        if not prompt.strip() or feedback_scope.LIMIT.search(clean) or feedback_items.LIMIT_SCOPE.search(clean):
            if prompt.strip():
                feedback_scope.suspend_handoff(store, cwd, event)
            return gate(context(SCREEN), limited=True)
        signals = cues(prompt)
        if feedback_scope.REPORT.search(clean) or feedback_items.EXTRA_CUE.search(
                feedback_items.STATUS_PAIR.sub(" ", clean)):
            signals.append("follow-through")
        if event.get("correction_report") is True:
            signals.append("host-report")
        targets = feedback_scope.named(clean, bool(signals))
        hint = feedback_scope.submit(store, cwd, event, clean, targets)
        if targets:
            hint += f" Reconcile {len(targets)} possible items individually, including checks or concrete blockers."
        level, extra = task_scope.route(prompt, minimum="thorough" if signals or hint else "light")
        if not signals:
            return gate(context(task_scope.reminder(level) + hint + extra))
        if not reported(repo, store, proof):
            if Path(git(repo, "rev-parse", "--show-toplevel").strip()).resolve() != repo:
                raise SourceError("Select the project root.")
            item = observation(repo, resolve_commit(repo, "HEAD"), "correction", "REVIEW",
                               proof=proof, origin="reported", workload="prompt-review",
                               interventions=1, symptoms=signals)
            record(repo, store, item)
            if not reported(repo, store, proof):
                raise SourceError("Intake could not be verified.")
        return gate(context("REVIEW: possible correction flagged for this turn. " + SCREEN + hint
                            + " " + task_scope.FOCUS[level] + extra))
    active, answer = event.get("stop_hook_active"), event.get("last_assistant_message")
    if type(active) is not bool or (answer is not None and type(answer) is not str):
        raise ValueError
    result = {}
    if reported(repo, store, proof) and not addressed(answer):
        result = (dict(systemMessage="FBK-040 REVIEW: response coverage uncertain. No further continuation.")
                  if active else dict(decision="block", reason=RECHECK))
    return gate(feedback_scope.finish(store, cwd, event, result))


def configuration(root, repo, store, *, check=None):
    _location(repo, store)
    # Commands contain only the administrator-selected paths, never event data.
    args = [sys.executable, "-I", "-B", str(root / "Tools/core.py"), "feedback-hook",
            "--repo", str(repo), "--observations", str(store)]
    if check is not None:
        if not check:
            raise ValueError("Missing command")
        args.extend(["--check", *check])
    if any(any(ord(c) < 32 for c in item) for item in args):
        raise ValueError
    if os.name == "nt":
        def quote(arg):
            return "'" + arg.replace("'", "''") + "'"
        command = (f"& {quote(args[0])} -I -B {quote(args[3])} feedback-hook "
                   f"--repo {quote(args[6])} --observations {quote(args[8])}")
        if check:
            command += " --check " + " ".join(map(quote, check))
    else:
        command = shlex.join(args)

    def handler(name):
        timeout = (600 if name == "Stop" else 60) if check else 10
        entry = dict(type="command", command=command, timeout=timeout)
        if check and os.name == "nt":
            entry["commandWindows"] = command
        return entry
    return dict(hooks={name: [dict(hooks=[handler(name)])] for name in ("UserPromptSubmit", "Stop")})


def main(args, root):
    generate = args.mode == "feedback-hooks"
    event = None
    try:
        repo = args.repo.resolve(strict=True)
        store = args.observations.resolve(strict=True)
        if not repo.is_dir():
            raise ValueError
        check = args.check
        if args.mode == "completion-gate" and check[:1] == ["--"]:
            check = check[1:]
        if check == []:
            raise ValueError("Missing check command")
        if generate:
            result = configuration(root, repo, store, check=check)
        else:
            data = sys.stdin.buffer.read(LIMIT + 1)
            if len(data) > LIMIT:
                raise ValueError
            event = json.loads(data.decode("utf-8-sig"), object_pairs_hook=_unique_fields)
            result = handle(event, repo, store, check=check)
    except (OSError, ValueError, TypeError, RuntimeError, sqlite3.Error):
        if generate:
            print("Check the trusted project and separate observation directory.", file=sys.stderr)
            return 2
        result = dict(systemMessage="FBK-040 UNVERIFIED: check event, project and local observation storage.")
        if isinstance(event, dict) and event.get("hook_event_name") == "UserPromptSubmit":
            result.update(context(SCREEN))
    print(json.dumps(result))
    return 0
