"""Bounded, local response coverage for distinct correction targets. No transcript I/O."""

import re
import unicodedata
from hashlib import blake2s
from itertools import pairwise

MAX_ITEMS = 16
MAX_TEXT = 48_000
WORD = r"(?:[a-zA-Z0-9_][a-zA-Z0-9_+-]*(?:\.[a-zA-Z0-9_+-]+)*|[가-힣]{2,})"
TOKENS = re.compile(WORD)
MARK = re.compile(r"(?:^|\s)(?:\d{1,2}[.)]|\(\d{1,2}\))\s+|^[ \t]*[-*+•]\s+", re.MULTILINE)
JOIN = re.compile(
    r"\s*(?:버튼|메뉴|항목|기능)?\s*(?:[,、·/&]|및|그리고|and|와|과|하고|이?랑)\s*", re.IGNORECASE
)
QUOTED = re.compile(r""""[^"\n]*"|“[^”\n]*”|「[^」\n]*」|‘[^’\n]*’|(?<!\w)'[^'\n]*'(?!\w)""")
K_SUFFIX = re.compile(r"(?:에서|으로|까지|하고|이랑|은|는|이|가|도|와|과|을|를|만|의|에|랑)$")
NOISE = {
    "and",
    "or",
    "both",
    "the",
    "error",
    "missing",
    "fix",
    "fixed",
    "please",
    "again",
    "still",
    "you",
    "have",
    "did",
    "not",
    "two",
    "issues",
    "test",
    "tests",
    "file",
    "format",
    "support",
    "add",
    "check",
    "first",
    "second",
    "cause",
    "failed",
    "update",
    "failure",
    "output",
    "다시",
    "누락",
    "누락됐어",
    "누락했어",
    "누락된",
    "빠졌어",
    "빠져",
    "빠진",
    "요청",
    "지적",
    "조건",
    "문제",
    "가지",
    "모두",
    "항목",
    "형식",
    "파일",
    "확장자",
    "대문자",
    "소문자",
    "확인",
    "처리",
    "결과",
    "검증",
    "테스트",
    "오류",
    "수정",
    "적용",
    "반영",
    "지원",
    "작동",
    "고쳐줘",
    "개선해줘",
    "포함",
    "추가",
    "빠뜨렸어",
    "여전히",
    "자꾸",
    "계속",
    "때문",
    "기능",
    "되지",
    "그리고",
    "안돼",
    "되고",
    "하고",
    "이랑",
    "버튼",
    "메뉴",
    "빠졌습니다",
    "누락됐습니다",
    "누락되었습니다",
    "빼먹었어",
}
# A comma before a Korean yes/no alternative separates clauses. It does
# not join two requested features. Keep real failures in the rest of the line.
STATUS_PAIR = re.compile(
    r"(?<![가-힣])(?:되는 *(?:건)?지|됐는지|될 *(?:건)?지|되나|됐나)"
    r" *[,/]? *안 *(?:되는 *(?:건)?지|됐는지|될 *(?:건)?지|되나|됐나)(?![가-힣])"
)
CLAIM = re.compile(
    r"누락|빠졌|빠져|빼먹|안\s*(?:돼|되)|잘못|실패(?!작)|missed|omitted|missing|forgot|still fails", re.IGNORECASE
)
EXTRA_CUE = re.compile(
    r"누락(?:됐|되었|되었습|되어|되어있|되었습니다)|빠졌(?:습|네|어요)|빼먹었|안\s*(?:돼[요.?!\s]|됩니|되잖|되는|돼$)|\b(?:are|is) (?:still )?missing\b",
    re.IGNORECASE,
)
LIMIT_SCOPE = re.compile(
    r"설명만|이유만|원인만|설명해\s*줘.{0,8}끝|explain only|only explain|do not (?:fix|edit|change)",
    re.IGNORECASE,
)
EXCLUDE = re.compile(
    r"(?:건드리|수정하|변경하|고치|바꾸)지\s*마|제외해|그대로\s*(?:유지|둬)|leave .{0,60} unchanged",
    re.IGNORECASE,
)
ACTION = re.compile(
    r"(?:활성화|비활성화|저장)(?:했|하고|하였|됐|함|하여|\s*완료)|\b(?:enabled|disabled|saved)\b|"
    r"(?:수정|변경|개선|반영|정정|처리|복구|해결|추가|적용|보완|제거|교체|지원|해제)(?:했|함|하였|됐|되었|해|하고|하여|완료|\s+완료|[,.·/]|$)|고쳤|고쳐|바꿨|바꿔|넣었|포함했|허용했|\b(?:fixed|added|updated|changed|corrected|resolved|restored|implemented|removed)\b",
    re.IGNORECASE,
)
CHECK = re.compile(
    r"통과|확인했|확인함|검증했|검증함|검증\s*완료|정상\s*(?:동작|작동|출력|표시)|테스트\s*성공|\b(?:passed|verified|confirmed|passes|tested)\b",
    re.IGNORECASE,
)
NEGATIVE = re.compile(
    r"(?:검증|확인|병합)\s*전(?:입니다|인|이었|[.\s]|$)|진행\s*중|\b(?:never (?:tested|verified|merged)|in progress)\b|"
    r"차단|확인할 수 없|권한이? 없|불일치|보류(?!\s*0\s*[개건])|하지 않|확인하지 못|검증하지 못|"
    r"미(?:완료|수정|처리|반영|검증|확인)|남겨|남았|남아|나중|추후|예정|못했|않았|않음|실패|생략|제외했|필요합|"
    r"안\s*(?:했|됐|했어|고쳤)|\b(?:pending|unverified|blocked|skipped|failed|fails|untested|not|unfixed|later|todo|unsaved)\b",
    re.IGNORECASE,
)
BLOCKED = re.compile(
    r"권한이?\s*없|검증\s*불가|확인할 수 없|실행하지 못|차단|불가능|blocked by|could not verify",
    re.IGNORECASE,
)
REASON = re.compile(
    r"때문|없어|필요|권한|장치|제한|환경|부족|because|blocked by|missing|unavailable", re.IGNORECASE
)
ALL = re.compile(r"모두|모든\s*(?:테스트|검사)|둘\s*다|전부|전체|각각|\ball\b|\bboth\b", re.IGNORECASE)
BREAK = re.compile(r"(?<=[.!?。])(?:\s+|$)|\n+|[;；]|(?:하지만|반면|그러나|\bbut\b)", re.IGNORECASE)
DIRECT_OMISSION = re.compile(
    r"(?:(?:빠졌|누락됐|누락되었|누락했|빼먹었)(?:어|어요|네|네요|습니다|잖아)?"
    r"|\b(?:(?:is|was)\s+)?(?:still\s+)?(?:missing|omitted))[.!?。]*$",
    re.IGNORECASE,
)


def prose(text):
    """Discard quotations, fenced examples and quoted assignments; keep inline identifiers."""
    fence = ""
    lines = []
    for line in text[:MAX_TEXT].splitlines():
        stripped = line.lstrip()
        if fence:
            if stripped.startswith(fence):
                fence = ""
            continue
        if stripped.startswith(("~~~", chr(96) * 3)):
            fence = stripped[:3]
            continue
        if stripped.startswith(">"):
            continue
        line = QUOTED.sub(" ", line)
        line = re.sub(r"\x60([^\x60]*)\x60", lambda m: m[1] if re.fullmatch(r"[.\w+-]+", m[1]) else " ", line)
        line = re.sub("[①-⑳]", lambda m: " " + str(ord(m[0]) - 9311) + ") ", line)
        lines.append(unicodedata.normalize("NFKC", line).replace("**", "").replace("__", ""))
    return re.sub(r"[ \t]+", " ", "\n".join(lines))


def canonical(word):
    if len(word) > 2 and "가" <= word[0] <= "힣":
        shorter = K_SUFFIX.sub("", word)
        if len(shorter) >= 2:
            word = shorter
    return word.casefold()


def candidates(text):
    for match in TOKENS.finditer(text):
        value = canonical(match[0])
        if 1 < len(value) <= 96 and not value.isdigit() and value not in NOISE:
            yield match, value


def primary(text):
    # Prefer a filename or symbol over a generic noun in a numbered item.
    words = list(candidates(text[:400]))
    for m, value in words:
        if "." in value or "_" in value:
            return value
    for m, value in words:
        if value.isascii():
            return value
    return words[0][1] if words else None


def direct_omission(block):
    """Admit only an unambiguous, standalone omission across a paragraph break."""
    if EXCLUDE.search(block):
        return None
    line = MARK.sub("", block, count=1) if MARK.match(block) else block
    match = DIRECT_OMISSION.search(line)
    if not match or len([s for s in BREAK.split(line) if s.strip()]) != 1:
        return None
    names = [value for _, value in candidates(line[:match.start()])]
    return names[0] if len(names) == 1 else None


def joined(line, prev, cur):
    gap = line[prev.end():cur.start()].replace(".", "")
    return JOIN.fullmatch(gap) or (not gap.strip() and prev[0].endswith(("와", "과", "하고", "랑")))


def items(prompt):
    """Keep unrelated paragraphs separate. Never infer items from the response itself."""
    text = prose(prompt)
    if LIMIT_SCOPE.search(text):
        return []
    blocks = [b.strip() for b in re.split(r"\n[ \t]*\n", text) if b.strip()]
    if not blocks:
        return []
    block = next((b for b in blocks if CLAIM.search(b)), blocks[0])
    index = blocks.index(block)
    if index + 1 < len(blocks) and not MARK.search(block) and MARK.match(blocks[index + 1]):
        block += "\n" + blocks[index + 1]
    # After a status question, admit only short explicit omission
    # clauses. Do not turn unrelated examples or quotes into subjects.
    if STATUS_PAIR.search(block) and not MARK.search(block):
        extra_claims = []
        for extra in blocks[index + 1:]:
            if MARK.search(extra) or EXCLUDE.search(extra):
                continue
            for line in BREAK.split(extra):
                claim = DIRECT_OMISSION.search(line) or re.search(r"안 *돼(?:요)?[.!?。]*$", line)
                if not claim:
                    continue
                subject = line[:claim.start()].strip()
                if not subject:
                    continue
                names = list(candidates(subject))
                if names and len(names) <= MAX_ITEMS and all(
                    joined(subject, prev, cur) for (prev, _), (cur, _) in pairwise(names)
                ):
                    extra_claims.append(line)
        if extra_claims:
            block += "\n" + "\n".join(extra_claims)
    parts = MARK.split(block)
    if len(parts) >= 3:
        rows = [BREAK.split(part, maxsplit=1)[0] for part in parts[1:]]
        names = [primary(row) for row in rows if not EXCLUDE.search(row)]
    else:
        # Prefer named lists ("A and B", "A와 B") and independent complaints.
        names = []
        # Keep the original paragraph boundary so dropping a status question
        # cannot promote a later paragraph of unrelated commentary.
        block = STATUS_PAIR.sub("; ", block)
        block = re.sub(r"(?<=는데),|(?<=지만),|(?<=더니),", "; ", block)
        for line in BREAK.split(block):
            if EXCLUDE.search(line):
                continue
            line = re.sub(r"(?:가|이|도|은|는)?\s*안\s*되고\s*,?\s*", " 및 ", line)
            words = list(candidates(line))
            chain = []
            for (prev, a), (cur, b) in pairwise(words):
                if joined(line, prev, cur):
                    if not chain:
                        chain.append(a)
                    chain.append(b)
                elif chain:
                    break
            if chain:
                names.extend(chain)
            elif CLAIM.search(re.sub(r"누락\s*알림", "", line)):
                name = primary(line)
                if name:
                    names.append(name)
    if len(names) == 1 and index + 1 < len(blocks) and direct_omission(block) == names[0]:
        for extra in blocks[index + 1:]:
            target = direct_omission(extra)
            if target:
                names.append(target)
    if not names or not all(names):
        return []
    names = list(dict.fromkeys(names))
    if not 2 <= len(names) <= MAX_ITEMS:
        return []
    # An extension is an alias only when unique. Never collapse x.py and y.py.
    suffixes = [name.rsplit(".", 1)[-1] for name in names]
    return [
        {name, suffix} if suffixes.count(suffix) == 1 else {name} for name, suffix in zip(names, suffixes)
    ]


def digest(secret, value):
    return blake2s(value.encode("utf-8"), key=secret, digest_size=16).hexdigest()


# A merge and its verification are distinct signals. Scope both to Git
# subjects so a mention of a PR cannot settle unrelated tasks.
MERGE = re.compile(r"병합(?:했|됐|되었|된|\s*완료|[. ]*$)|\bmerged\b", re.I)
MERGE_ID = re.compile(r"^\s*(?:[-*]\s*)?병합 커밋\s+[0-9a-f]{7,40}\s*$", re.I)
MATCH = re.compile(r"(?:커밋|소스|트리)\s*(?:이|가|와|과)?\s*일치(?:했|함|합니다|\s*확인|\s*[.|]|$)")
CONFIRMED = re.compile(r"확인(?:\s*[.|]|$)")
# A hypothetical outcome is neither a check nor a later failure.
CONDITION = re.compile(
    r"(?:미완료|미검증|미확인|보류|실패|누락|차단|완료|통과)"
    r"(?:이면|라면|일\s*경우|하면|한다면|했다면|할\s*경우|되면|된다면|될\s*경우|했을\s*때)(?=[\s,.:]|$)"
)
FOLLOW_UP = re.compile(
    r"^\s*(?:[-*]\s*)?(?:테스트|검증|확인|수정|변경|반영|처리|추가|적용|고쳤|통과|검사|실패|미완료|미검증|보류|"
    r"아직|실제로|이후|하지만|다만|다시|최종|미확인|권한|차단|남은|나머지|"
    r"\d+\s*[/개건]|tests?|verified|passed|fixed|failed|pending|not\b|still\b|later\b)", re.I,
)


def missing(answer, secret, groups):
    return assess(answer, secret, groups)[0]


def assess(answer, secret, groups):
    """Return one-based gaps in the reply and separately the items safe to retire."""
    lookup = {v: i for i, g in enumerate(groups) for v in g}
    actions, checks, blocked = set(), set(), set()
    all_ids = set(range(len(groups)))
    git = {lookup[h] for word in ("pr", "main") if (h := digest(secret, "item:" + word)) in lookup}
    owners = set()
    merged = set()
    for line in BREAK.split(prose(answer or "")):
        if not line.strip():
            continue
        # A short commit ID may sit between the merge and its tree comparison.
        if merged and MERGE_ID.fullmatch(line):
            continue
        # A URL path is not a second named subject.
        line = re.sub(r"\]\(https?://[^\s)]+\)", "]", line)
        # Past failures belong to the before state. A later explicit failure
        # still invalidates the corresponding success.
        if re.match(r"^\s*(?:[-*]\s*)?(?:수정\s*전|변경\s*전|before)\s*[:：]", line, re.IGNORECASE):
            owners = set()
            merged = set()
            continue
        # Do not lend one clause's evidence to a different named subject.
        clauses = re.split(
            r"(?<=했고)\s+|(?<=했고,)\s*|(?<=으며,)\s*|(?<=했으며)\s+|(?<=지만)\s*|(?<=통과),\s*|(?<=습니다),\s*",
            line,
        )
        for part in clauses:
            condition = CONDITION.search(part)
            if condition and not NEGATIVE.search(part[:condition.start()]):
                owners = set()
                merged = set()
                # Still inspect an explicit failure after the condition.
                part = part[condition.end():].lstrip(" ,:")
                if not NEGATIVE.search(part):
                    continue
            # Lists before "among" describe the request, not a successful fix.
            part = re.split(r"\s+(?:중에서|중|가운데)\s+|\bonly\s+", part, flags=re.IGNORECASE)[-1]
            ids = set()
            exclusive = set()
            for m in TOKENS.finditer(part):
                if len(m[0]) > 96:
                    continue
                word = canonical(m[0])
                for alias in {word, word.rsplit(".", 1)[-1]}:
                    hit = lookup.get(digest(secret, "item:" + alias))
                    if hit is not None:
                        ids.add(hit)
                        if m[0].endswith("만") or part[m.end() :].startswith("만"):
                            exclusive.add(hit)
            if exclusive:
                ids = exclusive
            if ids:
                owners = ids
            elif ALL.search(part) and (CHECK.search(part) or NEGATIVE.search(part)):
                owners = actions.copy()
            elif NEGATIVE.search(part) and re.search(r"하나(?:는|가)|일부(?:는|가| 항목| 작업)|(?:one|some) of (?:them|these)", part, re.I):
                # An unresolved subset with no names is ambiguous.
                owners = actions.copy()
            elif not FOLLOW_UP.search(part) and not re.search(
                r"(?:검증|확인|테스트).{0,30}(?:실패|못했|하지 않)|\b(?:verification|checks?|tests?)\s+failed\b",
                part, re.I,
            ):
                owners = set()
            # A source match can verify the immediately preceding joint PR/main
            # merge. A different named check never inherits that association.
            if merged and owners <= merged and owners and MATCH.search(part) and not exclusive:
                owners = merged
            merged = set()
            if not owners:
                continue
            if BLOCKED.search(part) and REASON.search(part):
                blocked.update(owners)
            elif NEGATIVE.search(part):
                actions.difference_update(owners)
                checks.difference_update(owners)
                blocked.difference_update(owners)
            else:
                if MERGE.search(part):
                    merged = owners & git
                    actions.update(merged)
                if re.search(r"이력에.{0,50}포함(?:된|됐|되었)", part):
                    actions.update(owners & git)
                if MATCH.search(part) or CONFIRMED.search(part):
                    checks.update(owners & git)
                if ACTION.search(part):
                    actions.update(owners)
                if CHECK.search(part):
                    checks.update(owners)
    complete = (actions & checks) - blocked
    return [i + 1 for i in sorted(all_ids - complete - blocked)], {i + 1 for i in complete}
