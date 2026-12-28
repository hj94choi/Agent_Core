"""Select extra guidance for a host that already enforces the verified Core rules.

Routing is advisory. It has no access to grants, gates, settings or project files.
"""

import re
import unicodedata

from .feedback_items import MAX_TEXT, prose


LEVELS = ("light", "normal", "thorough", "strict")

# High-impact cues win even in mixed requests. Scan the original for effects
# hidden inside command literals. A false positive can only add guidance.
SENSITIVE = re.compile(
    r"권한|보안|기밀|접근\s*(?:제어|차단|허용)|영구\s*허용|인증|비밀|암호|키\s*발급|세션\s*키|"
    r"토큰\s*(?:폐기|무효|발급|회수)|자격\s*증명|개인정보|민감|결제|유료|비용|과금|구매|송금|"
    r"승인|관리자|샌드박스|배포|출시|릴리스|병합|(?<![a-z])pr(?![a-z])|푸시|업로드|공유|전송|공개|발송|게시|"
    r"(?:파일|폴더|계정|프로그램|앱|데이터)(?:을|를)?\s*(?:제거|없애)|지워|삭제|초기화|덮어|"
    r"\b(?:pr|pull request|merge|deploy\w*|publish\w*|releas\w*|push|production|upload\w*|send|"
    r"bill\w*|paid|pay\w*|costs?|purchas\w*|charg\w*|security|sandbox|permissions?|privileg\w*|"
    r"access control|revok\w*|publicly|external(?:ly)?|shar(?:e|ing)|rotate keys?|uninstall|sudo|admin\w*|"
    r"authori[sz]\w*|approv\w*|secrets?|credentials?|passwords?|(?:access|auth|session|user) tokens?|api[ _-]?key|"
    r"private|delete\w*|deletions?|drop|erase|destroy|overwrite|reset|wipe|rm|rmdir|remove-item)\b"
)
COMPLEX = re.compile(
    r"정정|틀렸|회귀|재발|반복|여전히|복구|중단|이어서|이어가|계속|남은\s*작업|오류|복잡|재시도|마이그레이션|리팩터링|"
    r"(?:여러|다중|복수|모든|전체|두|세|\b[0-9]{1,5}개)\s*(?:저장소|프로젝트|모듈|단계|파일)|"
    r"\b(?:regress\w*|recurr\w*|again|still fail\w*|recover\w*|resume|continue|retry|migrat\w*|"
    r"refactor\w*|multi[- ]?(?:stage|step|project|repo)\w*|projects|repositories)\b"
)
PROJECT = re.compile(
    r"수정|추가|저장|설정|구현|갱신|개발|실행|설치|변경|작성|코드|검사|테스트|빌드|개선|파일|저장소|프로젝트|"
    r"\b(?:edit|fix|config\w*|implement|install|change|run|update|write|create|build|test\w*|"
    r"project|repo|repository|files?|code|commit|patch|audit|verify|debug|execute|apply|save)\b"
)
DIRECT = re.compile(
    r"번역|요약|계산|변환|정렬|어떻게|무엇|뜻|알려|설명|몇|얼마|출력|안녕|고마워|"
    r"\b(?:translate|summari[sz]e|calculate|convert|sort|how|what|why|explain|define|thanks|hello)\b"
)
SCREEN = (
    "FBK-040: Review implied corrections and missed checks now. Respect stops, scope and quotes. "
    "Verify fixes or explain blockers."
)
FOCUS = {
    "light": "Answer directly. Check supplied values.",
    "normal": "Check the changed result and preserve existing behavior.",
    "thorough": "Check every requirement, prior result and regression.",
    "strict": "Check authority, exact target, evidence and recovery before effects. Verify the result.",
}


def select_scope(prompt, *, minimum="light"):
    """Choose the highest applicable level. A trusted host can raise the floor."""
    if minimum not in LEVELS:
        raise ValueError("Unknown minimum scope")
    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("Expected a nonempty task")
    if len(prompt) > MAX_TEXT:
        return "strict"
    raw = unicodedata.normalize("NFKC", prompt).casefold()
    if len(raw) > MAX_TEXT:
        return "strict"
    clean = prose(raw)
    translating = re.match(r"^\s*(?:translate\b|번역)", clean)
    # Quoted examples are data. Commands embedded in an action request can
    # still describe real effects, so scan those again without stripping quotes.
    if SENSITIVE.search(clean) or (SENSITIVE.search(raw) and not re.fullmatch(
            r"translate(?: (?:this|the (?:following )?(?:sentence|text)))?"
            r"(?: (?:into|to) [a-z]+)?[.!: ]*", clean.strip())):
        return "strict"
    if COMPLEX.search(clean) or len(clean) > 2000:
        level = "thorough"
    elif translating and not re.search(
            r"\b(?:and|then|run|execute|apply|save|change|edit|install)\b|수정|실행|저장|변경", clean):
        level = "light"
    elif PROJECT.search(clean):
        level = "normal"
    elif DIRECT.search(clean) or re.fullmatch(r"[\d\s.,%()+*/=?-]+", clean):
        level = "light"
    else:
        # Ambiguous follow-ups must not be treated as standalone questions.
        level = "thorough"
    return LEVELS[max(LEVELS.index(minimum), LEVELS.index(level))]


def reminder(level):
    return f"{SCREEN} {level.capitalize()}: {FOCUS[level]}"


def instructions(prompt, starter, *, minimum="light"):
    """Return a per-task supplement, never a replacement for host enforcement."""
    level = select_scope(prompt, minimum=minimum)
    if level == "strict":
        return starter
    return (
        "Keep verified rules, sources and safeguards. Complete authorized work. Never infer approval. "
        f"{reminder(level)} Check silently. For exact output return ONLY the requested values in order. "
        "Match case, spacing and separators. No extra labels, explanation or Markdown for exact output."
    )
