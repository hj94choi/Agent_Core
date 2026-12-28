"""Check committed expectations against local render and interaction evidence."""

import re

from .design_tokens import COLOUR, tokens
from .design_web import check_browser
from .desktop import _fields, _load, _Missing
from .git_source import SourceError, git, git_bytes

PLAN = "Design_Reference.json"
TOKENS = "Design_Tokens.json"
REPORT = "_build/Design_Observations.json"
_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}")
_LENGTHS = {"font_size", "line_height", "width", "height", "gap", "radius", "padding",
            "border", "inset", "x", "y", "icon_size"}


def _reviewed(name, path, before, index, root):
    if name not in before or index.get(name) != before[name][0]:
        raise _Missing(f"Commit and review {name} before checking renders")
    doc, raw = _load(path, name)
    if before[name][1] > 1048576 or (git_bytes(root, "cat-file", "blob", index[name]).replace(b"\r\n", b"\n")
                                    != raw.replace(b"\r\n", b"\n")):
        raise _Missing(f"Unreviewed change to {name}")
    return doc


def _value(key, value):
    field = key.split(".")[-1]
    if "." not in key or not key.split(".")[0]:
        raise ValueError(f"Use role.property for {key}")
    if field in _LENGTHS or field == "weight":
        if (type(value) not in (int, float) or not 0 <= value <= 100000
                or field in {"font_size", "line_height", "height", "width", "icon_size"} and not value
                or field == "weight" and not 1 <= value <= 1000):
            raise ValueError(f"{key}: invalid measurement")
    elif field in ("foreground", "background", "border_color"):
        if not isinstance(value, str) or not COLOUR.fullmatch(value):
            raise ValueError(f"{key}: expected #RRGGBB")
        return value.upper()
    elif field != "family" or not isinstance(value, str) or not value.strip():
        raise ValueError(f"{key}: unsupported or invalid metric")
    return value


def compare_metrics(expected, observed, palette):
    """Numbers use logical pixels. Capture at the same scale as the reference."""
    if not isinstance(expected, dict) or not expected:
        raise ValueError("Missing role measurements")
    _fields(observed, expected, "metrics")
    for key, wanted in expected.items():
        if isinstance(wanted, str) and wanted.startswith("$"):
            if wanted[1:] not in palette:
                raise ValueError(f"{key}: unknown token {wanted}")
            wanted = palette[wanted[1:]]
        if _value(key, wanted) != _value(key, observed[key]):
            raise ValueError(f"{key}: expected {wanted!r}, observed {observed[key]!r}")


def _view(name, spec, data, palette, locate, digest):
    if not _NAME.fullmatch(name) or not isinstance(spec, dict):
        raise ValueError("Invalid view name or reference")
    web = spec.get("platform") == "web"
    if not web and spec.get("platform") != "desktop":
        raise ValueError("Expected web or desktop")
    keys = {"metrics", "size"} | ({"web"} if web else set())
    _fields(spec, keys | {"platform", "rgb_sha256"}, "reference")
    _fields(data, keys, "observation")
    size = spec["size"]
    for dims in (size, data["size"]):
        if not isinstance(dims, list) or len(dims) != 2 or any(type(x) is not int or not 0 < x <= 16384 for x in dims):
            raise ValueError("Invalid pixel dimensions")
    if size != data["size"]:
        raise ValueError(f"Expected frame {size}, observed {data['size']}")
    page = check_browser(spec["web"], data["web"]) if web else None
    compare_metrics(spec["metrics"], data["metrics"], palette)
    frame = locate(f"_build/Design/{name}.rgb")
    if frame is None or frame.stat().st_size != size[0] * size[1] * 3:
        raise _Missing("Missing or incomplete RGB capture")
    if digest(frame) != spec["rgb_sha256"]:
        raise ValueError("Rendered pixels differ from the reviewed reference")
    return page


def _check(root, before, index, locate, digest, required, entries):
    plan = _reviewed(PLAN, locate(PLAN), before, index, root)
    _fields(plan, ("version", "sources", "views"), PLAN)
    sources = plan["sources"]
    if (not isinstance(sources, list) or not sources or
            not all(isinstance(s, str) and s in index and s not in {PLAN, TOKENS, REPORT} for s in sources)
            or len(set(sources)) != len(sources)):
        raise ValueError(f"{PLAN}: list the tracked sources and tests")
    absent = entries.difference(sources)
    if absent:
        raise _Missing("Include detected UI sources: " + ", ".join(sorted(absent)))
    # A restored working copy must not hide a different staged change. Keep
    # ordinary unstaged development and fully staged, measured changes usable.
    staged = {s for s in sources if s not in before or before[s][0] != index[s]}
    if staged:
        changed = git(root, "diff", "--no-ext-diff", "--no-textconv", "--name-only", "-z", "--")
        hidden = staged.intersection(changed.split("\0"))
        if hidden:
            raise _Missing("Staged and measured sources differ: " + ", ".join(sorted(hidden)))
    inputs = {PLAN, *sources}
    custom = locate(TOKENS)
    if custom or TOKENS in before or TOKENS in index:
        inputs.add(TOKENS)
        custom = _reviewed(TOKENS, custom, before, index, root)
    palette = tokens(custom)
    report, _ = _load(locate(REPORT), REPORT)
    _fields(report, ("version", "inputs", "views"), REPORT)
    _fields(report["inputs"], inputs, "inputs")
    for name, sha in report["inputs"].items():
        path = locate(name)
        if not path or digest(path) != sha:
            raise _Missing(f"{name}: stale input, repeat the render checks")
    views = plan["views"]
    if not isinstance(views, dict) or not views:
        raise ValueError("No reviewed views")
    _fields(report["views"], views, "views")
    pages, platforms = {}, set()
    if len({key.casefold() for key in views}) != len(views):
        raise ValueError("Use distinct view names across platforms")
    for name, spec in views.items():
        try:
            result = _view(name, spec, report["views"][name], palette, locate, digest)
        except ValueError as error:
            raise type(error)(f"{name}: {error}") from error
        platforms.add(spec["platform"])
        if result:
            page, width = result
            pages.setdefault(page, set()).add(width)
    for page, widths in pages.items():
        if min(widths) > 480 or max(widths) < 1024:
            raise _Missing(f"{page}: cover phone and wide layouts")
    if required - platforms:
        raise _Missing("Missing design coverage for " + ", ".join(sorted(required - platforms)))
    return {"status": "PASS", "views": len(views)}


def inspect_design(root, before, index, locate, digest, required, entries):
    try:
        return _check(root, before, index, locate, digest, required, entries)
    except _Missing as error:
        return {"status": "UNVERIFIED", "reason": str(error)}
    except (ValueError, OSError, SourceError, RecursionError) as error:
        return {"status": "FAIL", "reason": str(error)}
