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
    "normal": "Handle routine choices and checks yourself. Verify the change and preserve existing behavior.",
    "thorough": "Resolve available steps yourself. Check every requirement, prior result and regression.",
    "strict": "Check authority, exact target, evidence and recovery before effects. Verify the result.",
}


# Interface work is independent of the level of authority it requires. A target
# alone (e.g. "check website uptime") or "design" alone is not a visual task.
WEB = re.compile(
    r"웹\s*(?:사이트|페이지|앱|화면|디자인|접근성|ui)|홈페이지|랜딩\s*페이지|프론트엔드|반응형|"
    r"\b(?:web\s*(?:sites?|pages?|apps?|ui|design|accessibility)|home\s?page|landing page|front[- ]?end|"
    r"responsive|viewport|browser)\b|(?<![a-z])(?:html|css|aria|wcag)(?![a-z])"
)
DESKTOP = re.compile(
    r"데스크[톱탑]|프로그램|(?:설정|환경설정|대화|메인|팝업|로그인)\s*창|제목\s*표시줄|"
    r"\b(?:desktop (?:app\w*|ui|client|tool)|settings window|title ?bar|pyqt\d*|pyside\d*|tkinter|wpf)\b"
)
INTERFACE = re.compile(
    r"(?<![a-z])(?:ui|ux|gui|css|wcag|aria)(?![a-z])|사용자\s*인터페이스|디자인\s*(?:지침|토큰|시스템)|"
    r"다크\s*(?:모드|테마)|제목\s*표시줄|\b(?:dark (?:mode|theme)|title ?bar|"
    r"design (?:system|tokens?)|screen reader|keyboard focus|tab order)\b"
)
DESKTOP_INTERACTION = re.compile(
    r"풀\s*다운(?!\s*저항)|드롭\s*다운|드랍\s*다운|콤보\s*(?:박스|상자)|(?:다크|라이트|시스템)\s*(?:모드|테마)|"
    r"업\s*다운\s*버튼|스핀\s*(?:박스|버튼)|(?:원형|재생)\s*(?:버튼|하이라이트)|"
    r"\b(?:spin[- ]?(?:box|buttons?)|up[-/ ]?down buttons?|transport controls?|circular highlights?)\b|"
    r"\b(?:pull[- ]?down(?!\s+resistors?\b)|drop[- ]?down|combo[- ]?box|(?:system|light|dark) (?:mode|theme)|appearance settings)\b"
)
CONTROL = re.compile(
    r"버튼|입력\s*창|사이드바|툴바|아이콘|대화상자|설정\s*창|"
    r"\b(?:buttons?(?! (?:cells?|batteries))|dialogs?|sidebar|toolbar|icons?|settings window)\b"
)
CONTROL_CHANGE = re.compile(
    r"만들|추가|제작|변경|수정|적용|구현|개선|바꾸|바꿔|고쳐|정렬|크기|높이|너비|"
    r"\b(?:create|add|build|move|change|fix|improve|update|replace|size|width|height)\b"
)
VISUAL = re.compile(
    r"디자인|화면.{0,12}구성|간격|여백|글꼴|글자\s*(?:크기|간격)|폰트|색상|배치|레이아웃|가독성|반응형|접근성|"
    r"테마|명암|잘림|잘려|겹치|겹쳐|넘침|정돈|꾸며|예쁘|보기\s*좋|"
    r"\b(?:redesign|design|style|visual|responsive|layout|spacing|gaps?|alignment|viewport|"
    r"padding|margins?|fonts?|typography|colou?rs?|contrast|theme|overflow|clipp\w*|"
    r"overlap\w*|usability|accessib\w*|reflow|resize)\b"
)
UI_TARGET = re.compile(
    r"화면|메뉴|앱|페이지|"
    r"\b(?:app|application|menu|screen|panel|page|dashboard|modal|form|navigation)\b"
)
NEW_VIEW = re.compile(
    r"(?:프로그램|앱|웹\s*사이트|화면|페이지|설정\s*창)(?:을|를|도|만)?\s*"
    r"(?:새로\s*)?(?:만들|제작|개발|구현|추가)|"
    r"\b(?:create|build|make|develop|implement) (?:an? |new |the )?(?:\w+ ){0,3}"
    r"(?:app|application|web ?site|homepage|page|dashboard|screen|desktop tool|settings window)\b"
)


def _design(clean):
    # Inline identifiers survive prose() so a translation can still contain "UI".
    if re.match(r"^\s*translate\b", clean) and not re.search(r"\b(?:and|then)\b", clean):
        return ""
    web, desktop, control = WEB.search(clean), DESKTOP.search(clean), CONTROL.search(clean)
    interaction = DESKTOP_INTERACTION.search(clean)
    if not (INTERFACE.search(clean) or NEW_VIEW.search(clean)
            or (interaction and (web or desktop or control or UI_TARGET.search(clean)
                                 or CONTROL_CHANGE.search(clean) or re.search(
                                     r"안\s*(?:보|열|되|바뀌)|끊기|반영|누락|사라|클릭|선택|"
                                     r"\b(?:missing|invisible|stuck|open|opens|select|click)\b", clean)))
            or (control and CONTROL_CHANGE.search(clean))
            or ((web or desktop or control or UI_TARGET.search(clean)) and VISUAL.search(clean))):
        return ""
    parts = [
        "Apply Engineering_Standards/UI_STANDARD.md and Engineering_Standards/ICONS.md.",
        "Use approved project styles and Design_Tokens.json if present.",
    ]
    if web:
        parts.append("Web: check narrow and wide renders, overflow, keyboard, touch and accessibility.")
    if desktop:
        parts.append("Desktop: check body and window controls separately. Use current Core --desktop "
                     "for automatic selector and appearance checks.")
    if interaction and (desktop or not web):
        parts.append("Use --desktop-interactions for affected desktop controls. Check rendered arrows, "
                     "step changes, popup selection, button states and live palettes where applicable.")
    parts.append("For authorized UI changes compare rendered results with Design_Reference.json "
                 "and require verify --repo PROJECT_ROOT --design before claiming a match.")
    return " " + " ".join(parts)


def route(prompt, *, minimum="light"):
    """Return the risk level and any additional domain guidance."""
    if minimum not in LEVELS:
        raise ValueError("Unknown minimum scope")
    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("Expected a nonempty task")
    if len(prompt) > MAX_TEXT:
        return "strict", ""
    raw = unicodedata.normalize("NFKC", prompt).casefold()
    if len(raw) > MAX_TEXT:
        return "strict", ""
    clean = prose(raw)
    return _level(raw, clean, minimum), _design(clean)


def select_scope(prompt, *, minimum="light"):
    """Choose the highest applicable level. A trusted host can raise the floor."""
    return route(prompt, minimum=minimum)[0]


def _level(raw, clean, minimum):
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
    level, extra = route(prompt, minimum=minimum)
    if level == "strict":
        return starter + extra
    return (
        "Keep verified rules, sources and safeguards. Complete authorized work. Never infer approval. "
        f"{reminder(level)} Check silently. For exact output return ONLY the requested values in order. "
        "Match case, spacing and separators. No extra labels, explanation or Markdown for exact output."
    ) + extra
