"""Verify a complete, structured text reply from host facts without changing model input."""

from dataclasses import dataclass, field
from fractions import Fraction
from typing import Optional


@dataclass(frozen=True)
class Number:
    """A ratio with fixed decimal places, rounded to nearest with ties to even."""

    numerator: int
    denominator: int = 1
    places: int = 0

    def render(self):
        if (type(self.places) is not int or not 0 <= self.places <= 12
                or not _integer(self.numerator) or not _integer(self.denominator)
                or self.denominator == 0):
            raise ValueError("Invalid numeric evidence")
        scale = 10 ** self.places
        units = round(Fraction(self.numerator * scale, self.denominator))
        whole, part = divmod(abs(units), scale)
        suffix = f".{part:0{self.places}d}" if self.places else ""
        return ("-" if units < 0 else "") + str(whole) + suffix


@dataclass(frozen=True)
class Duration:
    """Elapsed milliseconds as cumulative minutes, seconds and milliseconds."""

    milliseconds: int

    def render(self):
        if not _integer(self.milliseconds) or self.milliseconds < 0:
            raise ValueError("Invalid elapsed time")
        minutes, remainder = divmod(self.milliseconds, 60000)
        return f"{minutes:02d}:{remainder // 1000:02d}.{remainder % 1000:03d}"


@dataclass(frozen=True)
class ClockTime:
    """A same-day wall clock reading, distinct from elapsed time."""

    minutes: int

    def render(self):
        if not _integer(self.minutes) or not 0 <= self.minutes < 24 * 60:
            raise ValueError("Clock reading outside the supplied day")
        return f"{self.minutes // 60:02d}:{self.minutes % 60:02d}"


def _quantity(value):
    if not _integer(value) or value < 0:
        raise ValueError("Expected a bounded nonnegative integer")
    return value


def _pair(row):
    if type(row) is not list or len(row) != 2:
        raise ValueError("Expected an integer pair")
    return _quantity(row[0]), _quantity(row[1])


def source_fields(source):
    """Build two fields from complete, single-unit inputs supplied by the host.

    Never use a draft subtotal as evidence. Validate the entire object before
    returning any field. The caller must check units, completeness and freshness.
    """
    if type(source) is not dict or len(source) > 4 or any(type(k) is not str for k in source):
        raise ValueError("Expected source data")
    if source.keys() == {"start", "minutes"}:
        hour, minute = _pair(source["start"])
        stages = source["minutes"]
        if hour >= 24 or minute >= 60 or type(stages) is not list or not 2 <= len(stages) <= 64:
            raise ValueError("Expected a valid start and 2 to 64 consecutive stages")
        end = hour * 60 + minute + sum(_quantity(t) for t in stages)
        if end >= 24 * 60:
            raise ValueError("Ambiguous day boundary")
        return ClockTime(end - stages[-1]), ClockTime(end)

    rows = source.get("items")
    if type(rows) is not list or not 1 <= len(rows) <= 64:
        raise ValueError("Expected 1 to 64 line items")
    subtotal = _quantity(sum(count * unit for count, unit in map(_pair, rows)))
    if source.keys() == {"items", "shipping"}:
        total = _quantity(subtotal + _quantity(source["shipping"]))
        return Number(subtotal), Number(total)
    if source.keys() in ({"items", "capacity"}, {"items", "capacity", "used", "removed"}):
        capacity = _quantity(source["capacity"])
        used = _quantity(source.get("used", 0))
        removed = _quantity(source.get("removed", 0))
        final = used - removed + subtotal
        if not removed <= used <= capacity or final > capacity:
            raise ValueError("Inconsistent capacity or removal")
        return Number(final), Number(capacity - final)
    raise ValueError("Unsupported or incomplete source data")


@dataclass(frozen=True)
class FileMeasure:
    """Measure bytes from an authorized snapshot. No path is opened."""

    data: bytes = field(repr=False)
    unit: str = "bytes"

    def render(self):
        if type(self.data) is not bytes or type(self.unit) is not str:
            raise ValueError("Missing snapshot")
        if self.unit == "bytes":
            return str(len(self.data))
        if self.unit == "lines":
            return str(len(self.data.splitlines()))
        raise ValueError("Unsupported file measure")


@dataclass(frozen=True)
class ExitStatus:
    """For a completed process whose contract defines zero as success."""

    returncode: int

    def render(self):
        if not _integer(self.returncode):
            raise ValueError("Missing process outcome")
        return "PASS" if self.returncode == 0 else "FAIL"


def _integer(value):
    return type(value) is int and value.bit_length() <= 256


@dataclass(frozen=True)
class ExactOutput:
    """Host-only specification for the entire answer at one input revision."""

    binding: str
    fields: tuple
    separator: str = "|"


@dataclass(frozen=True)
class Result:
    status: str
    text: Optional[str] = field(repr=False)


def verify_output(draft, contract=None, *, current):
    """Resolve only predeclared, fully computable outputs. Never parse model instructions.

    The host supplies an opaque binding for the request, evidence and format, and
    independently checks freshness at delivery. An unavailable check blocks use
    of a contracted draft. Without a contract the original path stays untouched.
    """
    if type(draft) is not str:
        raise TypeError("Expected a text draft")
    if contract is None:
        return Result("SKIPPED", draft)
    unavailable = Result("UNVERIFIED", None)
    if (type(contract) is not ExactOutput or type(current) is not str or not current.strip()
            or type(contract.binding) is not str or contract.binding != current
            or type(contract.separator) is not str or contract.separator not in ("|", ",", "/", "\n")
            or type(contract.fields) is not tuple or not 1 <= len(contract.fields) <= 64):
        return unavailable
    values = []
    for item in contract.fields:
        if type(item) not in (Number, Duration, ClockTime, FileMeasure, ExitStatus):
            return unavailable
        try:
            values.append(item.render())
        except ValueError:
            return unavailable
    expected = contract.separator.join(values)
    return Result("MATCH" if draft == expected else "CORRECTED", expected)
