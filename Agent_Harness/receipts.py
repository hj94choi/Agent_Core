"""Read scoped test results without importing the execution machinery."""
import hashlib
import json
import re

from .contracts import _unique_fields
from .git_source import SourceError


def baseline_receipt(path):
    return _read(path, None)


def read_pinned(path, digest):
    if not isinstance(digest, str) or not re.fullmatch("[0-9a-f]{64}", digest):
        raise SourceError("Expected the original SHA-256 digest.")
    return _read(path, digest)


def _read(path, digest):
    with path.open("rb") as source:
        data = source.read(1_048_577)
    if len(data) > 1_048_576:
        raise SourceError("Baseline receipt exceeds 1 MiB.")
    proof = hashlib.sha256(data).hexdigest()
    if digest is not None and digest != proof:
        raise SourceError("Evidence differs from the reviewed bytes.")
    try:
        prior = json.loads(data.decode("utf-8-sig"), object_pairs_hook=_unique_fields)
    except (ValueError, RecursionError) as error:
        raise SourceError("Expected one baseline JSON receipt.") from error
    return prior, proof


def compare_outcomes(before, receipt):
    """Report lost coverage separately from observed changes in test results."""
    if "outcomes" not in receipt or receipt["status"] == "UNVERIFIED":
        return {"missing": receipt["missing"]} if receipt.get("missing") else {}
    after = receipt["outcomes"]
    return {
        "added": sorted(after.keys() - before.keys()),
        "regressed": sorted(k for k, v in before.items()
                            if v == "PASS" and after[k] in ("FAIL", "ERROR")),
        "recovered": sorted(k for k, v in before.items()
                            if v in ("FAIL", "ERROR") and after[k] == "PASS"),
        "still_failing": sorted(k for k, v in before.items()
                                if v in ("FAIL", "ERROR") and after[k] in ("FAIL", "ERROR")),
        "unconfirmed": sorted(k for k, v in after.items() if v not in ("PASS", "FAIL", "ERROR")),
    }
