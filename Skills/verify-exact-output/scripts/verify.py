"""Compute a complete answer from explicit data. Never open paths or run supplied commands."""

import json
from pathlib import Path
import sys

if __name__ == "__main__":
    # The installed skill carries its own reviewed copy of the Core renderer.
    scripts = Path(__file__).resolve().parent
    if not (scripts / "verified_output.py").is_file():
        raise SystemExit("Missing Core renderer. See the skill installation instructions.")
    sys.path.insert(0, str(scripts))
    from verified_output import Duration, ExitStatus, FileMeasure, Number, source_fields
else:
    from Agent_Harness.verified_output import Duration, ExitStatus, FileMeasure, Number, source_fields


LIMIT = 1024 * 1024


def _unique(items):
    obj = dict(items)
    if len(obj) != len(items):
        raise ValueError("Duplicate field")
    return obj


def _batch(values):
    if type(values) is not list or not 1 <= len(values) <= 64:
        raise ValueError("Expected a nonempty list of at most 64 items")
    return values


def _measure(data):
    return FileMeasure(data), FileMeasure(data, "lines")


def _fields(obj):
    if type(obj) is not dict:
        raise ValueError("Expected an object")
    if "items" in obj or "start" in obj:
        return source_fields(obj)
    if set(obj) == {"utf8"} and type(obj["utf8"]) is str:
        return _measure(obj["utf8"].encode("utf8"))
    if set(obj) == {"exit_codes"}:
        return [ExitStatus(n) for n in _batch(obj["exit_codes"])]
    if set(obj) == {"milliseconds"}:
        return [Duration(n) for n in _batch(obj["milliseconds"])]
    for name, multiplier in (("percent", 100), ("ratios", 1)):
        if set(obj) != {name, "places"}:
            continue
        numbers = []
        for pair in _batch(obj[name]):
            if type(pair) is not list or len(pair) != 2 or type(pair[0]) is not int:
                raise ValueError("Expected integer pairs")
            numbers.append(Number(pair[0] * multiplier, pair[1], obj["places"]))
        return numbers
    raise ValueError("Unsupported or mixed request")


def compute(data, *, binary=False):
    """Report values of the given inputs only. Never issue a trusted execution receipt."""
    if type(data) is not bytes or len(data) > LIMIT:
        raise ValueError("Input exceeds the local check limit")
    fields = _measure(data) if binary else _fields(json.loads(data.decode("utf8"), object_pairs_hook=_unique))
    return "|".join(item.render() for item in fields)


def main(args, source):
    if args not in ([], ["--bytes"]):
        return 2
    try:
        result = compute(source.read(LIMIT + 1), binary=bool(args))
    except (OSError, ValueError, RecursionError):
        print("UNVERIFIED", file=sys.stderr)
        return 1
    print(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:], sys.stdin.buffer))
