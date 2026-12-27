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
        if type(item) not in (Number, Duration, FileMeasure, ExitStatus):
            return unavailable
        try:
            values.append(item.render())
        except ValueError:
            return unavailable
    expected = contract.separator.join(values)
    return Result("MATCH" if draft == expected else "CORRECTED", expected)
