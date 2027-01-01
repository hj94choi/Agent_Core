"""Read project-produced desktop measurements. Never load or run the application."""

import hashlib
import json
import math
import re

from .contracts import _unique_fields
from .git_source import SourceError, blob_batch, git_bytes

PLAN = "Desktop_Windows.json"
INTERACTIONS = "Desktop_Interactions.json"
REPORT = "_build/Desktop_Controls.json"
_LIMIT = 1_048_576
_MAIN = {"normal": ("minimize", "maximize", "close"),
         "maximized": ("minimize", "restore", "close")}


class _Missing(ValueError):
    """The check has no usable evidence for these inputs."""


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _fields(row, expected, context):
    _require(isinstance(row, dict), f"{context}: expected an object")
    missing = set(expected) - row.keys()
    if missing:
        raise ValueError(f"{context}: missing {', '.join(sorted(missing))}")
    _require(row.keys() == set(expected), f"{context}: unexpected fields")


def _number(value, context):
    _require(type(value) in (int, float) and 0 <= value <= 1_000_000 and math.isfinite(value),
             f"{context}: invalid coordinate or size")
    return value


def _state(row, actions, metrics, context):
    _fields(row, ("width", "height", "controls"), context)
    width, height = (_number(row[key], context) for key in ("width", "height"))
    _fields(row["controls"], actions, context)
    boxes = []
    for i, action in enumerate(actions):
        name = f"{context}/{action}"
        control = row["controls"][action]
        _fields(control, ("rect", "hit"), name)
        _require(control["hit"] is True, f"{name}: hit test failed")
        rect = control["rect"]
        _require(isinstance(rect, list) and len(rect) == 4, f"{name}: invalid bounds")
        x, y, w, h = (_number(item, name) for item in rect)
        _require(w > 0 and h > 0 and x + w <= width and y + h <= height,
                 f"{name}: empty or clipped control")
        for left, top, right, bottom in boxes:
            _require(x >= right or x + w <= left or y >= bottom or y + h <= top,
                     f"{name}: overlapping controls")
        boxes.append((x, y, x + w, y + h))
        if metrics is not None:
            size = metrics["size"]
            right = width - metrics["right"] - (len(actions) - 1 - i) * (size + metrics["gap"])
            expected = (metrics["height"], size, size, right, metrics["height"] / 2)
            actual = (height, w, h, x + w, y + h / 2)
            _require(all(abs(a - b) <= 1 for a, b in zip(actual, expected)),
                     f"{name}: does not match the approved geometry")


def validate_windows(expected, observed):
    """Check every expected role, state and action independently of reported controls."""
    _require(isinstance(expected, dict) and expected, "Expected a nonempty window inventory")
    _fields(observed, expected, "windows")
    for name, spec in expected.items():
        _require(isinstance(name, str) and name.strip() and isinstance(spec, dict),
                 "Invalid window name or definition")
        keys = {"kind"}
        states = _MAIN
        if spec.get("kind") == "dialog":
            keys.add("reason")
            _require(isinstance(spec.get("reason"), str) and spec["reason"].strip(),
                     f"{name}: document why this dialog is close-only")
            states = {"normal": ("close",)}
        else:
            _require(spec.get("kind") == "main", f"{name}: unsupported window kind")
        metrics = spec.get("metrics")
        if "metrics" in spec:
            keys.add("metrics")
            _fields(metrics, ("height", "size", "gap", "right"), name)
            for value in metrics.values():
                _number(value, name)
            _require(0 < metrics["size"] <= metrics["height"], f"{name}: invalid target size")
        _fields(spec, keys, name)
        window = observed[name]
        _fields(window, ("effects", "states"), name)
        _fields(window["states"], states, name)
        actions = set().union(*states.values())
        _fields(window["effects"], actions, f"{name}/effects")
        for action in sorted(actions):
            _require(window["effects"][action] is True, f"{name}/{action}: action failed")
        for state, controls in states.items():
            _state(window["states"][state], controls, metrics, f"{name}/{state}")


def _load(path, label):
    if path is None:
        raise _Missing(f"Missing {label}")
    with path.open("rb") as stream:
        data = stream.read(_LIMIT + 1)
    _require(len(data) <= _LIMIT, f"{label}: larger than 1 MiB")
    obj = json.loads(data.decode("utf-8-sig"), object_pairs_hook=_unique_fields)
    _require(isinstance(obj, dict) and type(obj.get("version")) is int and obj["version"] == 1,
             f"{label}: expected version 1")
    return obj, data


def _check_hash(path, name, claimed, digest):
    if path is None or not path.stat().st_size:
        raise _Missing(f"{name}: missing or empty file")
    if not isinstance(claimed, str) or digest(path) != claimed.lower():
        raise _Missing(f"{name}: stale or invalid SHA-256, rebuild and repeat the window checks")


def _validate(plan, raw, report, tracked, locate, digest):
    _fields(plan, ("version", "sources", "builds", "windows"), PLAN)
    _fields(report, ("version", "inputs", "builds"), REPORT)
    sources, builds = plan["sources"], plan["builds"]
    _require(isinstance(sources, list) and sources and
             all(isinstance(s, str) and s in tracked for s in sources),
             f"{PLAN}: list the tracked source and test inputs")
    _require(isinstance(builds, dict) and "development" in builds and
             builds.keys() <= {"development", "packaged"} and
             all(isinstance(name, str) and name for name in builds.values()),
             f"{PLAN}: expected development and optional packaged paths")
    names = [PLAN, REPORT, *sources, *builds.values()]
    _require(len(set(n.casefold() for n in names)) == len(names), "Duplicate desktop input or output")
    _fields(report["inputs"], [PLAN, *sources], "inputs")
    for name, sha in report["inputs"].items():
        if name == PLAN:
            if not isinstance(sha, str) or hashlib.sha256(raw).hexdigest() != sha.lower():
                raise _Missing(f"{PLAN}: stale inventory, rebuild and repeat the window checks")
        else:
            _check_hash(locate(name), name, sha, digest)
    _fields(report["builds"], builds, "builds")
    for label, filename in builds.items():
        build = report["builds"][label]
        _fields(build, ("sha256", "windows"), label)
        _check_hash(locate(filename), filename, build["sha256"], digest)
        try:
            validate_windows(plan["windows"], build["windows"])
        except ValueError as exc:
            raise type(exc)(f"{label}/{exc}") from exc


def _python_entry(text, *, named_launcher=False):
    """Ignore imports and calls in comments and examples without importing the project."""
    import io
    import tokenize

    code = []
    try:
        stream = io.StringIO(text.decode("utf-8-sig", errors="replace"))
        for token in tokenize.generate_tokens(stream.readline):
            if token.type not in (tokenize.STRING, tokenize.COMMENT):
                code.append(token.string)
    except (tokenize.TokenError, IndentationError, SyntaxError):
        pass  # A truncated prefix can still contain a complete entry point.
    code = " ".join(code)
    # A product launcher can import a project's window module that re-exports Qt.
    if named_launcher and re.search(r"\bQApplication\s*\(", code):
        return True
    if not re.search(r"\b(?:from|import)\s+(?:tkinter|customtkinter|PySide[26]|PyQt[56])\b", code):
        return False
    constructors = {"Tk", "CTk", "QApplication"}
    constructors.update(re.findall(r"\b(?:Tk|CTk|QApplication)\s+as\s+(\w+)", code))
    return any(call in constructors for call in re.findall(r"\b(\w+)\s*\(", code))


def desktop_source(path, data=None):
    """Conservative hints for unregistered desktop projects. Other stacks use a plan."""
    suffix, entry = path.suffix.lower(), path.name.lower()
    if data is None:
        with path.open("rb") as src:
            data = src.read(65536)
    text = data[:65536].replace(b"\0", b"")
    if entry == "package.json":
        try:
            config = json.loads(text.decode("utf-8-sig"))
        except (ValueError, RecursionError):
            return False
        return (isinstance(config, dict) and bool(config.get("main"))
                and any(isinstance(config.get(key), dict) and "electron" in config[key]
                        for key in ("dependencies", "devDependencies")))
    if suffix in {".py", ".pyw"}:
        return _python_entry(text)
    text = re.sub(rb"<!--.*?(?:-->|\Z)", b"", text, flags=re.S)
    if suffix in {".xaml", ".axaml"}:
        return bool(re.search(rb"<(?:\w+:)?Window(?:\s|/?>)", text))
    return bool(re.search(rb"<Use(?:WPF|WindowsForms)>\s*true\s*</", text, re.I)
                and re.search(rb"<OutputType>\s*WinExe\s*</", text, re.I))


def desktop_inputs(root, files, before, index, sizes):
    """A worktree edit must not hide a marker in HEAD or the index."""
    found, pending = set(), []
    for name, path in files.items():
        if (path.suffix.lower() not in {".xaml", ".axaml", ".csproj", ".vbproj", ".fsproj", ".pyw"}
                and path.name.lower() not in {"app.py", "main.py", "__main__.py", "package.json"}):
            continue
        if desktop_source(path):
            found.add(name)
            continue
        versions = {index[name]}
        if name in before:
            versions.add(before[name][0])
        for oid in versions:
            if sizes[oid] <= _LIMIT:
                pending.append((name, path, oid))
    for start in range(0, len(pending), 8):
        group = pending[start:start + 8]
        blobs = blob_batch(root, [oid for _, _, oid in group])
        for data, (name, path, _) in zip(blobs, group):
            if desktop_source(path, data):
                found.add(name)
    return found


def _inventory(root, before, index, locate, name):
    if name not in before or name not in index or index[name] != before[name][0]:
        raise _Missing(f"Commit the reviewed {name} inventory before verification")
    spec, raw = _load(locate(name), name)
    if before[name][1] > _LIMIT or (git_bytes(root, "cat-file", "blob", index[name]).replace(b"\r\n", b"\n")
                                  != raw.replace(b"\r\n", b"\n")):
        raise _Missing(f"Review and commit changes to {name}")
    return spec, raw


def _clone_aliases(folder, index):
    """Recognize conventional packaged Python apps whose checkout uses different separators."""
    def key(name):
        return re.sub(r"[-_.]", "", name).casefold()

    products = set()
    for name in index:
        if not name.startswith("Build_") or not name.endswith(".cmd") or "/" in name:
            continue
        product = name[6:-4]
        package = re.sub(r"[^a-zA-Z0-9_]", "_", product).lower()
        if (product.casefold() != folder.casefold() and key(product) == key(folder)
                and product + ".py" in index and f"_project/assets/icons/{product}.ico" in index
                and f"_project/src/{package}/__init__.py" in index):
            products.add(product)
    return products


def _desktop_launcher(aliases, files):
    for product in aliases:
        path = files.get(product + ".py")
        if path is not None:
            with path.open("rb") as stream:
                if _python_entry(stream.read(65536), named_launcher=True):
                    return True
    return False


def inspect_desktop(root, before, index, required, desktop_files, locate, digest, *,
                    files, sizes, interactions=False):
    """A positive finding blocks the existing workspace verdict, including Core Desk."""
    try:
        aliases = _clone_aliases(root.name, index)
        extra = (interactions or INTERACTIONS in before or INTERACTIONS in index
                 or locate(INTERACTIONS) is not None)
        if not (required or desktop_files or extra or PLAN in before or PLAN in index
                or locate(PLAN) or _desktop_launcher(aliases, files)):
            return None
        from .desktop_discovery import discover
        spec, raw = _inventory(root, before, index, locate, PLAN)
        if not isinstance(spec.get("sources"), list) or not all(s in spec["sources"] for s in desktop_files):
            raise _Missing(f"{PLAN}: include all detected desktop inputs in sources")
        report, caption_raw = _load(locate(REPORT), REPORT)
        _validate(spec, raw, report, index, locate, digest)
        sources = set(spec["sources"])
        detected, changed = discover(root, files, before, index, sizes, sources, desktop_files)
        if extra or detected or aliases:
            from .desktop_interactions import language_control, verify_interactions
            required_sections = set().union(*detected.values())
            if aliases:
                required_sections.add("identity")
            if detected.keys() - sources:
                missing = ", ".join(sorted(detected.keys() - sources))
                raise _Missing(f"{PLAN}: include interaction sources: {missing}")
            if required_sections and not extra:
                raise _Missing(f"Commit {INTERACTIONS} for detected {', '.join(sorted(required_sections))} "
                               "and run the native interaction tests")
            plan, data = _inventory(root, before, index, locate, INTERACTIONS)
            if "language" in required_sections:
                selectors = plan.get("pulldowns")
                if not isinstance(selectors, dict) or not any(map(language_control, selectors)):
                    raise _Missing(f"{INTERACTIONS}: include the detected language selector in pulldowns")
                required_sections.remove("language")
            if required_sections - plan.keys():
                missing = ", ".join(sorted(required_sections - plan.keys()))
                raise _Missing(f"{INTERACTIONS}: missing detected sections: {missing}")
            staged = {s for s in sources if s not in before or before[s][0] != index[s]}
            if staged & changed:
                raise _Missing("Staged and measured desktop sources differ")
            verify_interactions(INTERACTIONS, plan, data, report, caption_raw, locate,
                                root=root, aliases=aliases, windows=spec)
            return {"status": "PASS", "interactions": "PASS"}
        return {"status": "PASS"}
    except _Missing as error:
        return {"status": "UNVERIFIED", "reason": str(error)}
    except (ValueError, OSError, SourceError, RecursionError) as error:
        return {"status": "FAIL", "reason": str(error)}
