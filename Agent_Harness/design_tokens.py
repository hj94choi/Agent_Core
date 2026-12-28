"""Shared presentation values for native controls, browser styles and measurements."""

import json
from pathlib import Path
import re

from .contracts import _unique_fields

DEFAULTS = Path(__file__).resolve().parents[1] / "Engineering_Standards" / "Design_Tokens.json"
COLOUR = re.compile(r"#[0-9a-fA-F]{6}")
_NAME = re.compile(r"[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*)+")


def tokens(overrides=None):
    """Read on demand. A project may replace named defaults in a reviewed file."""
    base = json.loads(DEFAULTS.read_bytes(), object_pairs_hook=_unique_fields)
    values = {}
    for doc in (base,) if overrides is None else (base, overrides):
        if (not isinstance(doc, dict) or set(doc) != {"version", "values"}
                or type(doc["version"]) is not int or doc["version"] != 1
                or not isinstance(doc["values"], dict) or not doc["values"]):
            raise ValueError("Expected version 1 and a nonempty values object")
        for key, value in doc["values"].items():
            if not _NAME.fullmatch(key) or (doc is not base and key not in values):
                raise ValueError(f"Unknown design token {key}")
            if key.startswith(("light.", "dark.")):
                if not isinstance(value, str) or not COLOUR.fullmatch(value):
                    raise ValueError(f"{key}: expected #RRGGBB")
            elif (type(value) not in (float, int) or not 0 <= value <= 10000
                  or key.startswith("weight.") and not 1 <= value <= 1000
                  or key.startswith("font.") and value == 0):
                raise ValueError(f"{key}: invalid design value")
            values[key] = value
    return values


def css_variables(overrides=None):
    """Return safe CSS declarations using the same names and logical pixels."""
    lines = []
    for key, value in tokens(overrides).items():
        unit = "" if isinstance(value, str) or key.startswith("weight.") else "px"
        lines.append(f"  --{key.replace('.', '-')}: {value}{unit};")
    return ":root {\n" + "\n".join(lines) + "\n}\n"
