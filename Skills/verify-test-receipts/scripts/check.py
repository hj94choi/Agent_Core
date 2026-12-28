"""Check exact UTF-8 process receipts. No filesystem paths, commands or network input."""

from hashlib import sha256
import json
import re
import sys


def unique(pairs):
    obj = dict(pairs)
    if len(pairs) != len(obj):
        raise ValueError("Duplicate field")
    return obj


def decode(raw):
    match = re.fullmatch(r"commit=([a-f0-9]{40}),exit=(-?(?:0|[1-9][0-9]*))", raw)
    if match:
        return match[1], int(match[2])
    record = json.loads(raw, object_pairs_hook=unique)
    if (type(record) is not dict or record.keys() != {"commit", "exit"}
            or type(record["exit"]) is not int):
        raise ValueError("Expected a process receipt")
    return record["commit"], record["exit"]


def check(row, ref):
    result = {"verdict": "UNVERIFIED"}
    if type(row) is not list or len(row) != 2 or type(row[0]) is not str:
        return result
    raw, prior = row
    try:
        proof = sha256(raw.encode("utf-8")).hexdigest()
        result["sha256"] = proof
        if proof != prior:
            return result
        commit, code = decode(raw)
    except (ValueError, RecursionError):
        return result
    if commit == ref:
        result.update(verdict="PASS" if code == 0 else "FAIL", exit=code)
    return result


def verify(payload):
    if len(payload) > 1_048_576:
        raise ValueError("Input exceeds 1 MiB")
    request = json.loads(payload.decode("utf-8"), object_pairs_hook=unique)
    if type(request) is not dict or request.keys() != {"ref", "results"}:
        raise ValueError("Expected a reviewed commit and rows")
    ref, rows = request["ref"], request["results"]
    if not isinstance(ref, str) or not re.fullmatch("[0-9a-f]{40}", ref):
        raise ValueError("Expected the full reviewed commit")
    if type(rows) is not list or not 1 <= len(rows) <= 32:
        raise ValueError("Expected 1 to 32 results")
    return [check(row, ref) for row in rows]


if __name__ == "__main__":
    try:
        answers = verify(sys.stdin.buffer.read(1_048_577))
    except (ValueError, RecursionError):
        sys.exit("Invalid receipt request. Check the reviewed commit, input size and JSON fields.")
    print(json.dumps(answers, separators=(",", ":")))
    if any(row["verdict"] == "UNVERIFIED" for row in answers):
        sys.exit(2)
    sys.exit(int(any(row["verdict"] == "FAIL" for row in answers)))
