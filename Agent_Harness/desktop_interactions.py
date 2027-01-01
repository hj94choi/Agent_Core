"""Check runtime desktop behavior separately from caption and static design evidence."""

import ast
import hashlib
import math
from pathlib import Path
import re
import struct

from .desktop import REPORT, _fields, _load, _Missing, _require
from .git_source import git

OBSERVATIONS = "_build/Desktop_Interactions.json"
_ACTIONS = ("arrow_visible", "arrow_open", "field_open", "keyboard_open",
            "popup_unclipped", "closed", "escape_closed")
_SELECTIONS = ("selected", "displayed", "reopened", "after_escape")
# Manual modes must survive an opposing OS change. System must follow both ways.
_SEQUENCE = (
    ("select", "light", "light"),
    ("system_change", "light", "dark"),
    ("select", "dark", "dark"),
    ("system_change", "dark", "light"),
    ("select", "system", "light"),
    ("system_change", "system", "dark"),
    ("system_change", "system", "light"),
)


def _id(value):
    return isinstance(value, str) and bool(value.strip())


def language_control(name):
    return isinstance(name, str) and name.partition(".")[0].casefold() == "ui_language"


def _pulldowns(expected, observed):
    _require(isinstance(expected, dict) and expected, "Declare at least one pulldown")
    _fields(observed, expected, "pulldowns")
    for name, choices in expected.items():
        _require(_id(name) and isinstance(choices, list) and len(choices) >= 2
                 and all(_id(value) for value in choices) and len(set(choices)) == len(choices),
                 f"{name}: declare distinct option IDs")
        if language_control(name) and name.casefold().split(".")[1:2] != ["custom"]:
            _require({"en", "ko", "ja"} <= set(choices),
                     f"{name}: include English (en), Korean (ko) and Japanese (ja)")
        row = observed[name]
        _fields(row, (*_ACTIONS, *_SELECTIONS, "items", "before", "chosen"), name)
        for action in _ACTIONS:
            _require(row[action] is True, f"{name}/{action}: expected a successful observation")
        _require(row["items"] == choices, f"{name}: popup options differ from the inventory")
        chosen = row["chosen"]
        _require(row["before"] in choices and chosen in choices and row["before"] != chosen,
                 f"{name}: choose a different listed option")
        for key in _SELECTIONS:
            _require(row[key] == chosen, f"{name}/{key}: expected {chosen!r}, got {row[key]!r}")


def _colour(value, where):
    _require(isinstance(value, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", value),
             f"{where}: expected opaque #RRGGBB")
    return value.upper()


def _appearance(roles, trace):
    _require(isinstance(roles, dict) and len(roles) >= 2,
             "Measure at least two independent appearance surfaces")
    for name, palette in roles.items():
        _require(_id(name), "Name each appearance surface")
        _fields(palette, ("light", "dark"), name)
        _require(_colour(palette["light"], name) != _colour(palette["dark"], name),
                 f"{name}: choose a surface that distinguishes the two palettes")
    _require(isinstance(trace, list) and len(trace) == len(_SEQUENCE),
             "Expected seven ordered appearance observations")
    instance = None
    for step, (row, event) in enumerate(zip(trace, _SEQUENCE), 1):
        where = f"appearance/{step}"
        _fields(row, ("instance", "event", "selected", "system", "effective", "surfaces"), where)
        if step == 1:
            instance = row["instance"]
        _require(_id(instance) and row["instance"] == instance,
                 f"{where}: keep the same running application")
        _require((row["event"], row["selected"], row["system"]) == event,
                 f"{where}: expected event/selection/system {event}")
        _, selected, system = event
        effective = system if selected == "system" else selected
        _require(row["effective"] == effective, f"{where}: expected effective {effective}")
        _fields(row["surfaces"], roles, where)
        for name, palette in roles.items():
            actual = _colour(row["surfaces"][name], f"{where}/{name}")
            expected = palette[effective].upper()
            _require(actual == expected, f"{where}/{name}: expected {expected}, observed {actual}")


def _numeric(value, where):
    _require(type(value) in (int, float) and abs(value) <= 1e18 and math.isfinite(value),
             f"{where}: expected a finite number")
    return value


def _spinners(expected, observed):
    _require(isinstance(expected, dict) and expected, "Declare at least one numeric spinner")
    _fields(observed, expected, "spinners")
    for name, bounds in expected.items():
        _require(_id(name), "Name each spinner")
        spec = ("minimum", "maximum", "step")
        _fields(bounds, spec, name)
        low, high, step = (_numeric(bounds[k], f"{name}/{k}") for k in spec)
        _require(0 < step <= high - low, f"{name}: invalid step or bounds")
        _fields(observed[name], ("light", "dark"), name)
        for theme, row in observed[name].items():
            where = f"{name}/{theme}"
            visible = ("up_visible", "down_visible", "separate_targets")
            _fields(row, (*visible, "before", "up", "down", "key_up", "key_down",
                          "at_minimum", "at_maximum"), where)
            for key in visible:
                _require(row[key] is True, f"{where}/{key}: inspect glyphs and distinct targets")
            start = _numeric(row["before"], where)
            _require(low <= start < high, f"{where}: choose a start below the maximum")
            for key, target in (("up", start + step), ("down", start), ("key_up", start + step),
                                ("key_down", start), ("at_minimum", low), ("at_maximum", high)):
                value = _numeric(row[key], f"{where}/{key}")
                _require(low <= value <= high and abs(value - target) <= step * 1e-7
                         and (key not in ("up", "key_up") or value > start),
                         f"{where}/{key}: expected {target}, observed {value}")


def _transports(expected, observed):
    _require(isinstance(expected, list) and expected and all(map(_id, expected))
             and len(set(expected)) == len(expected), "Declare distinct transport button IDs")
    _fields(observed, expected, "transports")
    for name in expected:
        _fields(observed[name], ("light", "dark"), name)
        for theme, states in observed[name].items():
            where = f"{name}/{theme}"
            _fields(states, ("normal", "hover", "pressed", "focus"), where)
            for state, radius in states.items():
                if state == "normal" and radius is None:
                    continue  # An idle icon-only action may have no painted backdrop.
                _require(abs(_numeric(radius, where) - 6) <= 1,
                         f"{where}/{state}: expected a 6 logical px corner, got {radius}")


def _version_constants(raw, name):
    try:
        nodes = ast.parse(raw.decode("utf-8-sig")).body
    except SyntaxError as exc:
        raise ValueError(f"{name}: cannot read Python version constants") from exc
    for node in nodes:
        if not isinstance(node, (ast.Assign, ast.AnnAssign)):
            continue
        targets = node.targets if isinstance(node, ast.Assign) else [node.target]
        if any(isinstance(t, ast.Name) and t.id in ("VERSION", "__version__", "APP_VERSION")
               for t in targets):
            _require(isinstance(node.value, ast.Constant) and isinstance(node.value.value, str)
                     and re.fullmatch(r"v?\d+\.\d+\.\d+(?:-[\w.-]+)?(?:\+[\w.-]+)?", node.value.value),
                     f"{name}: expected a literal application version")
            yield node.value.value.removeprefix("v")


def _checkout_matches(root, folder, product):
    """A linked review can have its own name. Verify its actual primary checkout."""
    names = {folder, product}
    if root.name in names:
        return True
    paths = git(root, "rev-parse", "--path-format=absolute", "--git-common-dir", "--git-dir").splitlines()
    if len(paths) != 2:
        return False
    common, active = map(Path, paths)
    return (common.name == ".git" and common.parent.name in names
            and active.parent == common / "worktrees")


def _version_files(stem):
    package = re.sub(r"[^a-zA-Z0-9_]", "_", stem).lower()
    yield stem + ".py"
    yield f"_project/src/{stem}.py"
    for directory in ("", "src/", "_project/src/", "SourceCode/"):
        yield f"{directory}{package}/__init__.py"


def _project_version(raw):
    try:
        import tomllib
    except ImportError as exc:
        raise _Missing("Use Python 3.11+ to check a pyproject.toml version") from exc
    project = tomllib.loads(raw.decode("utf-8-sig")).get("project", {})
    _require(isinstance(project, dict), "identity: invalid pyproject.toml project")
    version = project.get("version")
    _require(version is None or isinstance(version, str), "identity: invalid pyproject.toml version")
    return {version.strip().removeprefix("v")} if version is not None else set()


def _identity(spec, root, aliases, windows, locate):
    """Resolve a checked-in Python launcher, version and icon without executing the application."""
    _fields(spec, ("folder", "product", "version_file", "icon"), "identity")
    folder, product = spec["folder"], spec["product"]
    _require(all(isinstance(name, str) and re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", name)
                 for name in (folder, product))
             and re.sub(r"[-_.]", "", folder).casefold() == re.sub(r"[-_.]", "", product).casefold()
             and (not aliases or aliases == {product}) and _checkout_matches(root, folder, product),
             "identity: wrong checkout or ambiguous product")
    wrapper, launcher = f"Build_{product}.cmd", product + ".py"
    wrappers = {entry.name for entry in root.iterdir() if entry.name.casefold().startswith("build_")
                and entry.name.casefold().endswith(".cmd")}
    _require(wrappers == {wrapper}, "identity: missing or conflicting Build wrapper")
    module, icon = spec["version_file"], spec["icon"]
    package = re.sub(r"[^a-zA-Z0-9_]", "_", product).lower()
    _require(module == f"_project/src/{package}/__init__.py"
             and icon == f"_project/assets/icons/{product}.ico", "identity: package or icon stem differs")
    packaged = windows["builds"].get("packaged")
    _require(not packaged or packaged.rsplit("/", 1)[-1] == product + ".exe",
             "identity: packaged name differs from product")
    bound = set(windows["sources"]) | set(windows["builds"].values())
    _require({wrapper, launcher, module, icon} <= bound, "identity: bind all identity files in Desktop_Windows.json")

    def read(name, *, optional=False):
        path = locate(name)
        if path is None:
            raise _Missing(f"identity: missing {name}")
        with path.open("rb") as stream:
            raw = stream.read(1_048_577)
        _require((optional or raw) and len(raw) <= 1_048_576, f"identity: empty or oversized {name}")
        return raw

    entries = re.findall(r"(?im)^[ \t]*rem[ \t]+Agent-Studio-Source:[ \t]*([^\r\n]*)",
                         read(wrapper).decode("utf-8-sig"))
    _require([s.strip() for s in entries] == [launcher], "identity: conflicting or missing source declaration")
    versions = set(_version_constants(read(module), module))
    _require(len(versions) == 1, "identity: missing or conflicting application version")
    # Both product and checkout can be inspected by a project list. Bind any
    # coexisting source declarations, even when the launcher has no literal.
    candidates = {file for stem in {product, folder, root.name} for file in _version_files(stem)}
    for name in sorted((candidates - {module}) | {"pyproject.toml"}):
        if locate(name) is not None:
            raw = read(name, optional=name != launcher)
            other = _project_version(raw) if name == "pyproject.toml" else set(_version_constants(raw, name))
            _require(not other or (name in bound and other <= versions),
                     f"identity: unbound or conflicting version source {name}")
    image = read(icon)
    count = int.from_bytes(image[4:6], "little")
    start = 6 + count * 16
    _require(image[:4] == b"\0\0\1\0" and count and start < len(image), "identity: invalid ICO directory")
    for i in range(count):
        size, offset = struct.unpack_from("<II", image, 14 + i * 16)
        _require(size and offset >= start and offset + size <= len(image), "identity: invalid ICO frame")
    return dict(folder=root.name, product=product, version=versions.pop(),
                icon_sha256=hashlib.sha256(image).hexdigest(), icon_visible=True)


def _control_states(plan, observed):
    """Only reviewed state changes may differ from the accepted control traces."""
    _fields(plan, ("baseline", "controls", "changes"), "control_states")
    controls, changes = plan["controls"], plan["changes"]
    _require(_id(plan["baseline"]) and isinstance(controls, dict) and len(controls) >= 2
             and all(map(_id, controls)), "control_states: identify the baseline and neighboring controls")
    _require(isinstance(changes, dict) and changes and changes.keys() <= controls.keys(),
             "control_states: declare the requested changes against known controls")
    _fields(observed, controls, "control_states")
    phases = {"enter", "leave", "click_close", "keyboard", "escape", "reactivate"}
    for name, accepted in controls.items():
        where = f"control_states/{name}"
        _fields(accepted, phases, where)
        _require(all(map(_id, accepted.values())), f"{where}: missing baseline state")
        expected = accepted.copy()
        if name in changes:
            change = changes[name]
            _fields(change, ("request", "states"), where)
            states = change["states"]
            _require(_id(change["request"]) and isinstance(states, dict) and states
                     and states.keys() <= phases and all(map(_id, states.values())),
                     f"{where}: identify the request and its changed states")
            expected.update(states)
        actual = observed[name]
        _fields(actual, phases | {"focus_visible"}, where)
        _require(actual["focus_visible"] is True, f"{where}: keyboard focus is not visible")
        for phase, value in expected.items():
            _require(actual[phase] == value, f"{where}/{phase}: unexpected rendered state")


def validate_interactions(plan, data, *, identity=None):
    """Check every requested section, with no implied success for absent evidence."""
    sections = set(plan) - {"version"}
    validators = {"pulldowns": _pulldowns, "appearance": _appearance,
                  "spinners": _spinners, "control_states": _control_states,
                  "transports": _transports}
    _require(bool(sections) and sections <= {*validators, "identity"},
             "Declare supported desktop interaction sections")
    _fields(data, {"sha256", *sections}, "interaction build")
    for name, check in validators.items():
        if name in sections:
            check(plan[name], data[name])
    if "identity" in sections:
        row = data["identity"]
        _require(identity is not None and row == identity and row["icon_visible"] is True,
                 "identity: verify checkout name, product, displayed version and visible icon against source")


def verify_interactions(name, plan, raw, caption, caption_raw, locate, *, root, aliases, windows):
    """Bind the companion observations to the verified caption report and builds."""
    report, _ = _load(locate(OBSERVATIONS), OBSERVATIONS)
    _fields(report, ("version", "inputs", "builds"), OBSERVATIONS)
    inputs = {name: raw, REPORT: caption_raw}
    _fields(report["inputs"], inputs, OBSERVATIONS)
    for path, source in inputs.items():
        if report["inputs"][path] != hashlib.sha256(source).hexdigest():
            raise _Missing(f"{path}: stale interaction evidence")
    _fields(report["builds"], caption["builds"], "interaction builds")
    identity = _identity(plan["identity"], root, aliases, windows, locate) if "identity" in plan else None
    for label, verified in caption["builds"].items():
        build = report["builds"][label]
        if not isinstance(build, dict) or build.get("sha256") != verified["sha256"]:
            raise _Missing(f"{label}: missing or stale interaction build")
        try:
            validate_interactions(plan, build, identity=identity)
        except ValueError as error:
            raise ValueError(f"{label}/{error}") from error
