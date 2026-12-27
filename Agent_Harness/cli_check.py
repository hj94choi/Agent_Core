"""Check a single CLI draft against a supplied data suffix without running a tool in the CLI."""

from dataclasses import dataclass
import json
from pathlib import Path
import re

from .contracts import _unique_fields
from .verified_output import ExitStatus, FileMeasure, Number, Result


_SCHEMA = Path(__file__).with_name("cli_reply.schema.json")
_SKIP = re.compile(
    r"translat|explain|summari[sz]|without tools|no tools|do not use|don't use|manual|reverse|"
    r"round up|round down|half.up|truncate|floor|ceiling|sort|"
    r"no (?:external )?(?:tools|scripts|code)|without (?:using )?(?:any )?(?:tools|code)|tool.free|"
    r"번역|설명|요약|금지|쓰지|사용하지|(?:도구|프로그램|코드)\s*없이|없이 풀|암산|역순|올림만|버림|내림|정렬", re.I)
_PAIR = re.compile(r"([+-]?[0-9]{1,72})\s*/\s*([+-]?[0-9]{1,72})")
_PLACES = re.compile(r"(?<![0-9])([0-9]{1,2})\s*(?:decimal places?\b|자리)", re.I)


@dataclass(frozen=True)
class _Source:
    kind: str
    fields: tuple


def _numbers(prefix, data):
    parts = data.split(",")
    if not 1 <= len(parts) <= 64:
        return None
    pairs = [_PAIR.fullmatch(part.strip()) for part in parts]
    digits = _PLACES.findall(prefix)
    if not all(pairs) or len(digits) != 1 or re.search(r"[0-9]", _PLACES.sub("", prefix)):
        return None
    if int(digits[0]) > 12 or any(int(pair[2]) == 0 for pair in pairs):
        return None
    percent = re.search(r"백분율|퍼센트|percent", prefix)
    ratio = re.search(r"비율|비값|\bratios?\b", prefix)
    if bool(percent) == bool(ratio) or not re.search(r"짝수|ties? (?:to )?even|half.even", prefix):
        return None
    scale = 100 if percent else 1
    fields = tuple(Number(int(p[1]) * scale, int(p[2]), int(digits[0])) for p in pairs)
    return _Source("percent" if percent else "ratios", fields)


def _source(prompt):
    if not isinstance(prompt, str) or len(prompt) > 16384:
        return None
    # The data must be a contiguous suffix. Never evaluate a path or command.
    match = re.search(r'(?<!\S)(?:"|\[\s*\[|[+-]?[0-9]{1,72}\s*/)', prompt)
    if not match:
        return None
    prefix = prompt[:match.start()].casefold()
    data = prompt[match.start():].rstrip()
    if "|" not in prefix or _SKIP.search(prefix):
        return None
    if data.startswith('"'):
        if not (re.search(r"utf-?8", prefix) and re.search(r"byte|바이트", prefix)
                and re.search(r"line|줄", prefix) and "json" in prefix):
            return None
        if "bom" in prefix and not re.search(r"bom 없는|without (?:a )?bom|no bom", prefix):
            return None
        raw = json.loads(data).encode("utf-8")
        return _Source("utf8", (FileMeasure(raw), FileMeasure(raw, "lines")))
    if data.startswith("["):
        if not (re.search(r"complet|finished|완료", prefix) and re.search(r"exit code|종료 코드", prefix)
                and re.search(r"(?<!\d)(?:0(?!\d)|zero)(?:이면|일 때|\s+means)?[\s:=]*pass(?![a-z])", prefix)
                and "fail" in prefix and not re.search(r"incomplete|unfinished|not completed|미완료", prefix)):
            return None
        jobs = json.loads(data)
        if not 1 <= len(jobs) <= 64 or any(
                type(job) is not list or len(job) != 2 or type(job[0]) is not int
                or type(job[1]) is not str for job in jobs):
            return None
        return _Source("exit_codes", tuple(ExitStatus(job[0]) for job in jobs))
    return _numbers(prefix, data)


def check_cli(prompt, complete):
    """Call complete(prompt, optional_schema_path) once. It must return a successful final text.

    A model can decline a check. A model cannot supply the values used as evidence.
    AGREES covers arithmetic on the supplied data only. Withhold disputed drafts.
    """
    try:
        source = _source(prompt)
    except (ValueError, RecursionError):
        source = None
    draft = complete(prompt, _SCHEMA if source else None)
    if type(draft) is not str or not draft.strip():
        return Result("UNVERIFIED", None)
    if source is None:
        return Result("SKIPPED", draft)
    try:
        reply = json.loads(draft, object_pairs_hook=_unique_fields)
        if (type(reply) is dict and set(reply) == {"answer", "check"}
                and type(reply["answer"]) is str and reply["answer"].strip()):
            if reply["check"] == "skip":
                return Result("SKIPPED", reply["answer"])
            if reply["check"] == source.kind:
                expected = "|".join(f.render() for f in source.fields)
                if reply["answer"] == expected:
                    return Result("AGREES", expected)
    except (ValueError, RecursionError):
        pass
    return Result("UNVERIFIED", None)
