"""Validate browser observations from the project's existing interaction tests."""

from .design_tokens import COLOUR


def _number(value):
    return type(value) in (int, float) and 0 < value <= 100000


def _luminance(colour):
    if not isinstance(colour, str) or not COLOUR.fullmatch(colour):
        raise ValueError("Measure composited foreground and background as #RRGGBB")
    channels = [int(colour[i:i+2], 16) / 255 for i in (1, 3, 5)]
    return sum(c * (x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4)
               for c, x in zip((0.2126, 0.7152, 0.0722), channels))


def _target(name, kind, item, viewport):
    if kind not in ("inline", "control") or not isinstance(item, dict):
        raise ValueError(f"{name}: expected a measured inline link or control")
    if not isinstance(item.get("name"), str) or not item["name"].strip():
        raise ValueError(f"{name}: missing accessible name")
    for prop in ("tab_reached", "focus_visible", "unclipped", "hit_center", "activated"):
        if item.get(prop) is not True:
            raise ValueError(f"{name}: {prop} must be observed")
    minimum = 24 if kind == "control" else 1
    for key in ("width", "height"):
        if not _number(item.get(key)) or item[key] < minimum:
            raise ValueError(f"{name}: {key} below {minimum} CSS pixels")
    if item["width"] > viewport:
        raise ValueError(f"{name}: target wider than the viewport")
    dark, light = sorted(_luminance(item.get(x)) for x in ("foreground", "background"))
    if (light + 0.05) / (dark + 0.05) < 4.5:
        raise ValueError(f"{name}: text contrast below 4.5")


def check_browser(spec, result):
    """Compare each expected interaction at the viewport actually measured."""
    if not isinstance(spec, dict) or not isinstance(result, dict):
        raise ValueError("Missing web measurements")
    page = spec.get("page")
    width = spec.get("width")
    if not isinstance(page, str) or not page.strip() or not _number(width):
        raise ValueError("Specify page and width in CSS pixels")
    if not _number(result.get("width")) or result["width"] != width:
        raise ValueError(f"{page}: wrong viewport, expected {width}")
    if not _number(result.get("document_width")) or result["document_width"] != width:
        raise ValueError(f"{page}: document width mismatch or horizontal overflow")
    if result.get("unclipped") is not True:
        raise ValueError(f"{page}: check cropped descendants")
    expected, observed = spec.get("targets"), result.get("targets")
    if not isinstance(expected, dict) or not expected or not isinstance(observed, dict) or expected.keys() != observed.keys():
        raise ValueError(f"{page}: missing or unexpected interaction targets")
    for name, kind in expected.items():
        _target(name, kind, observed[name], width)
    return page, width
