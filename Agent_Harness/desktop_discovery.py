"""Conservative source hints inside an already identified desktop workspace."""

import io
import re
import tokenize

from .git_source import blob_batch, git

_PYTHON = {".py", ".pyw"}
_MARKUP = {".ui", ".xaml", ".axaml"}
_WEB = {".js", ".jsx", ".ts", ".tsx", ".html", ".vue", ".svelte"}
_NATIVE = {".cs", ".vb", ".cpp", ".h", ".qml"}
_SUFFIXES = _PYTHON | _MARKUP | _WEB | _NATIVE
_IGNORE = {"test", "tests", "fixtures", "node_modules", "vendor", "_build", "examples", "docs"}
_PICKER = re.compile(r"\b(?:(?:[A-Z]\w*)?ComboBox|CTkOptionMenu|OptionMenu|Combobox|"
                     r"DropDownList|ToolStripComboBox)\s*[\(\{]|\bnew\s+QComboBox\b")
_SPIN = r"(?:(?:[A-Z]\w*)?Spin[Bb]ox|(?:Numeric|Double|Integer)UpDown|NumberBox|SpinButton)"
_TRANSPORT = r"(?:\w*TransportButton|PlaybackButton|MediaTransportControls)"
_STEPPER = re.compile(rf"\b{_SPIN}\s*[\(\{{]|\bnew\s+{_SPIN}\b|"
                      rf"\bclass\s+\w+\s*\(\s*(?:\w+\s*\.\s*)*{_SPIN}\b")
_PLAYBACK = re.compile(rf"\b{_TRANSPORT}\s*[\(\{{]|\bnew\s+{_TRANSPORT}\b|"
                       r"\bclass\s+\w*Transport\s*\(\s*(?:\w+\s*\.\s*)*\w*Button\b")
_THEME = re.compile(r"theme|appearance|colou?r_?scheme|addItems\b|ComboBoxItem\b|테마", re.I)
_MODES = re.compile(r"(?<![a-z])(?:light|dark|system)(?![a-z])|라이트|다크|시스템", re.I)
_LABELS = {"라이트": "light", "다크": "dark", "시스템": "system"}
_STRINGS = re.compile(r"""//[^\n]*|/\*.*?(?:\*/|\Z)|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'""", re.S)
_LIMIT = 1_048_576


def _python(text):
    if not any(word in text for word in ("Combo", "OptionMenu", "시스템", "Spin", "UpDown",
                                         "NumberBox", "Transport", "Playback")) and "system" not in text.lower():
        return False, False, ""
    code, values = [], []
    try:
        for token in tokenize.generate_tokens(io.StringIO(text).readline):
            if token.type == tokenize.STRING:
                # Accept individual mode names, never examples embedded in prose.
                value = token.string.strip("'\"")
                if _MODES.fullmatch(value):
                    values.append(value)
            elif token.type not in (tokenize.COMMENT, tokenize.ENCODING):
                code.append(token.string)
    except (tokenize.TokenError, IndentationError, SyntaxError):
        pass
    code = " ".join(code)
    aliases = set(re.findall(r"\b(?:(?:[A-Z]\w*)?ComboBox|CTkOptionMenu|OptionMenu|Combobox)"
                             r"\s+as\s+(\w+)", code))
    picker = bool(_PICKER.search(code) or aliases.intersection(re.findall(r"\b(\w+)\s*\(", code)))
    steppers = set(re.findall(rf"\b{_SPIN}\s+as\s+(\w+)", code))
    spinner = bool(_STEPPER.search(code) or steppers.intersection(re.findall(r"\b(\w+)\s*\(", code)))
    return picker, spinner, code + " " + " ".join(values)


def _mode_literal(match):
    value = match.group()
    return value if not value.startswith("/") and (
        _MODES.fullmatch(value[1:-1]) or value[1:-1] == "number") else " "


def detect_sections(suffix, data):
    """Hints require measurements. They never stand in for a measured result."""
    text = data.decode("utf-8-sig", errors="replace").replace("\0", "")
    if suffix in _PYTHON:
        picker, spinner, text = _python(text)
        transport = _PLAYBACK.search(text)
    elif suffix in _MARKUP:
        text = re.sub(r"<!--.*?(?:-->|\Z)", "", text, flags=re.S)
        text = re.sub(r"""\bxmlns(?::[\w.-]+)?\s*=\s*(?:"[^"]*"|'[^']*')""", "", text)
        picker = bool(re.search(r"""<(?:\w+:)?(?:(?:[A-Z]\w*)?ComboBox|DropDownList)\b|"""
                                r"""<widget\s+[^>]*\bclass=['"]QComboBox['"]""", text))
        spinner = re.search(rf"""<(?:\w+:)?{_SPIN}\b|<widget\s+[^>]*\bclass=['"]{_SPIN}['"]""", text)
        transport = re.search(rf"<(?:\w+:)?{_TRANSPORT}\b", text)
    else:
        if suffix in _WEB:
            text = re.sub(r"<!--.*?(?:-->|\Z)", "", text, flags=re.S)
        if suffix == ".vb":
            text = re.sub(r"(?m)^\s*'.*$", "", text)
        text = _STRINGS.sub(_mode_literal, text)
        if suffix in {".cs", ".vb"}:
            text = re.sub(r"\b(?:using\s+|Imports\s+)System\b|\bSystem\.", "", text)
        if suffix in _WEB:
            picker = bool(re.search(r"<(?:select|Select|ComboBox|Dropdown)\b", text))
            spinner = re.search(rf"""<{_SPIN}\b|<input\b[^>]*\btype\s*=\s*['"]number['"]""", text)
            transport = re.search(rf"<{_TRANSPORT}\b", text)
        else:
            picker = bool(_PICKER.search(text))
            spinner = _STEPPER.search(text)
            transport = _PLAYBACK.search(text)
    sections = {"pulldowns"} if picker else set()
    # A generic "language" picker may select programming or content languages.
    # Only a specifically named UI language control implies a locale test.
    # Use the same evidence format as ordinary pull-downs, including in
    # projects checked by earlier desktop verifiers.
    if picker and (
        (suffix in _PYTHON and re.search(
            r"\bui_language(?:_box|_combo|_selector)?\s*=\s*(?:\w+\s*\.\s*)*"
            r"\w*ComboBox\s*\(", text, re.I))
        or (suffix in _MARKUP and re.search(
            r"""<(?:\w+:)?\w*ComboBox\b[^>]*\b(?:x:)?Name\s*=\s*['"]uilanguage(?:box|combo|selector)?['"]""",
            text, re.I))
    ):
        sections.add("language")
    if spinner:
        sections.add("spinners")
    if transport:
        sections.add("transports")
    if picker or _THEME.search(text):
        modes = {_LABELS.get(word, word) for word in _MODES.findall(text.lower())}
        if modes == {"light", "dark", "system"}:
            sections.add("appearance")
    return sections


def discover(root, files, before, index, sizes, sources, desktop_files):
    """Inspect worktree sources and differing staged or committed counterparts."""
    found = {}
    pending = []
    electron = any(name.lower().endswith("package.json") for name in desktop_files)
    changed = set(git(root, "diff", "--no-ext-diff", "--no-textconv",
                      "--name-only", "-z", "--").split("\0"))
    for name, path in files.items():
        suffix = path.suffix.lower()
        if suffix not in _SUFFIXES:
            continue
        if suffix in _WEB and not (electron or name in sources):
            continue
        if (any(part.casefold() in _IGNORE for part in name.split("/")[:-1])
                or path.stem.lower().startswith("test_") or path.stem.lower().endswith("_test")):
            continue
        with path.open("rb") as stream:
            matches = detect_sections(suffix, stream.read(_LIMIT))
        if matches:
            found[name] = matches
        versions = {index[name]} if name in changed else set()
        if name in before and before[name][0] != index[name]:
            versions.add(before[name][0])
        pending.extend((name, suffix, oid) for oid in versions if sizes[oid] <= _LIMIT)
    for start in range(0, len(pending), 8):
        group = pending[start:start + 8]
        for (name, suffix, _), data in zip(group, blob_batch(root, [oid for _, _, oid in group])):
            matches = detect_sections(suffix, data)
            if matches:
                found.setdefault(name, set()).update(matches)
    return found, changed
