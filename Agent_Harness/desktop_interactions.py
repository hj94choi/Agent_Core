"""Check runtime desktop behavior separately from caption and static design evidence."""

import hashlib
import re

from .desktop import REPORT, _fields, _load, _Missing, _require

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


def _pulldowns(expected, observed):
    _require(isinstance(expected, dict) and expected, "Declare at least one pulldown")
    _fields(observed, expected, "pulldowns")
    for name, choices in expected.items():
        _require(_id(name) and isinstance(choices, list) and len(choices) >= 2
                 and all(_id(value) for value in choices) and len(set(choices)) == len(choices),
                 f"{name}: declare distinct option IDs")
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


def validate_interactions(plan, data):
    """Check every requested section, with no implied success for absent evidence."""
    sections = set(plan) - {"version"}
    _require(bool(sections) and sections <= {"pulldowns", "appearance"},
             "Declare pulldowns, appearance or both")
    _fields(data, {"sha256", *sections}, "interaction build")
    if "pulldowns" in sections:
        _pulldowns(plan["pulldowns"], data["pulldowns"])
    if "appearance" in sections:
        _appearance(plan["appearance"], data["appearance"])


def verify_interactions(name, plan, raw, caption, caption_raw, locate):
    """Bind the companion observations to the verified caption report and builds."""
    report, _ = _load(locate(OBSERVATIONS), OBSERVATIONS)
    _fields(report, ("version", "inputs", "builds"), OBSERVATIONS)
    inputs = {name: raw, REPORT: caption_raw}
    _fields(report["inputs"], inputs, OBSERVATIONS)
    for path, source in inputs.items():
        if report["inputs"][path] != hashlib.sha256(source).hexdigest():
            raise _Missing(f"{path}: stale interaction evidence")
    _fields(report["builds"], caption["builds"], "interaction builds")
    for label, verified in caption["builds"].items():
        build = report["builds"][label]
        if not isinstance(build, dict) or build.get("sha256") != verified["sha256"]:
            raise _Missing(f"{label}: missing or stale interaction build")
        try:
            validate_interactions(plan, build)
        except ValueError as error:
            raise ValueError(f"{label}/{error}") from error
