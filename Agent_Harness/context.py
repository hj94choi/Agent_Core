"""Load the public Core rules for a caller before it requests a model response."""

import base64
import hashlib
from http.client import HTTPException
import json
import re
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .git_source import SourceError, git, is_git_id, resolve_commit


SPECIFICATION = "Specification/SPECIFICATION.md"
GITHUB_REPOSITORY = "hj94choi/Agent_Core"
REPO_URL = f"https://github.com/{GITHUB_REPOSITORY}"
SPECIFICATION_URL = f"{REPO_URL}/blob/main/{SPECIFICATION}"
GITHUB_API = f"https://api.github.com/repos/{GITHUB_REPOSITORY}"
GITHUB_REPOSITORY_ID = 1482368766
MAX_RESPONSE_BYTES = 128_000
GUIDE = "CHATGPT.md"
INSTRUCTION_LIMIT = 1500


def specification_version(text):
    versions = re.findall(r"^\*\*Version:\*\* (\d+\.\d+\.\d+)$", text, flags=re.MULTILINE)
    if len(versions) != 1:
        raise SourceError("The committed specification must declare one version.")
    return versions[0]


def read_context(root, ref):
    commit = resolve_commit(root, ref)
    guide = git(root, "show", f"{commit}:{GUIDE}")
    specification = git(root, "show", f"{commit}:{SPECIFICATION}")
    blocks = re.findall(r"^```text\n(.*?)^```[ \t]*$", guide, flags=re.MULTILINE | re.DOTALL)
    if len(blocks) != 1:
        raise SourceError("The chat guide must contain exactly one text instruction block.")
    instructions = blocks[0].strip()
    if len(instructions) > INSTRUCTION_LIMIT or SPECIFICATION_URL not in instructions.split():
        raise SourceError("The instructions must fit 1,500 characters and include the canonical URL.")
    return commit, specification_version(specification), instructions, specification


class RejectRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise SourceError("Unexpected redirect from the public GitHub source.")


def github_http_error(error):
    with error:
        headers = error.headers or {}
        if error.code == 429 or (error.code == 403 and (
                headers.get("X-RateLimit-Remaining") == "0" or headers.get("Retry-After"))):
            return SourceError(f"GitHub API rate limit reached (HTTP {error.code}).")
        if error.code == 403:
            # Secondary limits may be reported in the response body without a retry header.
            try:
                record = json.loads(error.read(4096))
            except (OSError, ValueError, HTTPException):
                record = None
            message = record.get("message") if isinstance(record, dict) else None
            if isinstance(message, str) and "rate limit" in message.casefold():
                return SourceError("GitHub API rate limit reached (HTTP 403).")
    return SourceError(f"GitHub API request failed (HTTP {error.code}).")


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate JSON field")
    return result


def read_public_json(url):
    request = Request(url, headers={"Accept": "application/vnd.github+json", "User-Agent": "Agent-Core-context"})
    try:
        with build_opener(RejectRedirects()).open(request, timeout=8) as response:
            data = response.read(MAX_RESPONSE_BYTES + 1)
    except HTTPError as error:
        raise github_http_error(error) from error
    except HTTPException as error:
        raise SourceError("GitHub returned an incomplete or invalid HTTP response.") from error
    except OSError as error:
        reason = error.reason if isinstance(error, URLError) else error
        if isinstance(reason, TimeoutError):
            raise SourceError("The public GitHub request timed out.") from error
        raise SourceError("A network error prevented reading the public GitHub source.") from error
    if len(data) > MAX_RESPONSE_BYTES:
        raise SourceError("The public GitHub response exceeded the size limit.")
    try:
        result = json.loads(data, object_pairs_hook=_unique)
    except (ValueError, RecursionError) as error:
        raise SourceError("GitHub returned malformed JSON.") from error
    if not isinstance(result, dict):
        raise SourceError("GitHub returned an unexpected source record.")
    return result


def blob_id(data):
    return hashlib.sha1(f"blob {len(data)}\0".encode("ascii") + data).hexdigest()


def context_record(source, commit, blob, data):
    if not is_git_id(blob) or blob_id(data) != blob:
        raise SourceError("The supplied specification bytes do not match the Git blob.")
    try:
        text = data.decode("utf-8")
    except UnicodeError as error:
        raise SourceError("The specification is not UTF-8.") from error
    return {
        "status": "READY",
        "source": source,
        "commit": commit,
        "blob": blob,
        "path": SPECIFICATION,
        "version": specification_version(text),
        "text": text,
    }


def _record(fetch, url):
    """Accept a GitHub object or an explicit MCP result carrying that object."""
    result = fetch(url)
    if isinstance(result, dict) and ("isError" in result or "structuredContent" in result):
        if result.get("isError", False) is not False or result.get("nextCursor"):
            raise SourceError("MCP read failed or returned a partial result.")
        result = result.get("structuredContent")
    if (not isinstance(result, dict) or "error_code" in result or result.get("truncated")
            or result.get("nextCursor") or result.get("isError")):
        raise SourceError("Expected one complete GitHub source object.")
    return result


def _github_main(fetch, *, check_name=False, check_default=False):
    repository = _record(fetch, GITHUB_API)
    repository_id = repository.get("id")
    if type(repository_id) is not int or repository_id != GITHUB_REPOSITORY_ID:
        raise SourceError(f"Could not verify the public GitHub repository ID ({GITHUB_REPOSITORY_ID}).")
    if check_name and repository.get("full_name") != GITHUB_REPOSITORY:
        raise SourceError("Could not verify the public GitHub owner and repository name.")
    if check_default and repository.get("default_branch") != "main":
        raise SourceError("Could not verify main as the default branch.")
    branch = _record(fetch, f"{GITHUB_API}/git/ref/heads/main")
    target = branch.get("object")
    if (branch.get("ref") != "refs/heads/main" or not isinstance(target, dict)
            or target.get("type") != "commit" or not is_git_id(target.get("sha"))):
        raise SourceError("Could not establish the current public main commit.")
    return target["sha"]


def github_context(fetch):
    return _github_specification(fetch, _github_main(fetch))


def _github_specification(fetch, commit):
    file = _record(fetch, f"{GITHUB_API}/contents/{SPECIFICATION}?ref={commit}")
    if (file.get("type") != "file" or file.get("path") != SPECIFICATION
            or file.get("encoding") != "base64" or not isinstance(file.get("content"), str)
            or len(file["content"]) > MAX_RESPONSE_BYTES or type(file.get("size")) is not int):
        raise SourceError("GitHub returned an invalid specification file record.")
    try:
        data = base64.b64decode("".join(file["content"].split()), validate=True)
    except ValueError as error:
        raise SourceError("GitHub returned an invalid specification payload.") from error
    if len(data) != file.get("size"):
        raise SourceError("The specification size does not match the GitHub record.")
    result = context_record("GITHUB_MAIN", commit, file.get("sha"), data)
    result["repository_id"] = GITHUB_REPOSITORY_ID
    result["url"] = f"{REPO_URL}/blob/{commit}/{SPECIFICATION}"
    return result


def live_index(fetch=read_public_json):
    """Return public provenance and rule IDs for a chat without a repository reader."""
    from datetime import datetime, timezone

    commit = _github_main(fetch, check_name=True, check_default=True)
    observed_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    record = _github_specification(fetch, commit)
    # Ignore prose and reject ambiguous headings. Never send document bodies,
    # local fallbacks or error text as evidence of a current revision.
    ids = []
    for line in record.pop("text").splitlines():
        if line.lstrip().startswith(("```", "~~~")):
            raise SourceError("Cannot infer rule headings across a code fence.")
        if line.lstrip().startswith("###"):
            match = re.fullmatch(r"### ([A-Z]{3}-[0-9]{3}) — \S.*", line)
            if not match or match[1] in ids:
                raise SourceError("Malformed or duplicate rule heading.")
            ids.append(match[1])
    if not ids:
        raise SourceError("No rule headings in the verified specification.")
    return {**record, "kind": "RULE_INDEX", "observed_at": observed_at, "rule_ids": ids}


def local_context(root, ref):
    commit = resolve_commit(root, ref)
    source = f"{commit}:{SPECIFICATION}"
    blob = git(root, "rev-parse", "--verify", source).strip()
    data = git(root, "show", source).encode("utf-8")
    return context_record("LOCAL_COMMIT", commit, blob, data)


def _recheck_context(root, ref, fetch):
    """Compare an accepted pin to main before reading any local text."""
    comparison = {"previous_commit": ref, "main_commit": None, "revision": "UNKNOWN"}
    try:
        commit = _github_main(fetch, check_name=True)
        comparison.update(main_commit=commit, revision="UNCHANGED" if commit == ref else "CHANGED",
                          repository_id=GITHUB_REPOSITORY_ID)
        if commit == ref:
            try:
                local = local_context(root, ref)
                if local["commit"] != commit:
                    raise SourceError("The local ref did not resolve to the verified commit.")
                return {**local, **comparison}
            except SourceError as error:
                comparison["local_unavailable"] = str(error)
        return {**_github_specification(fetch, commit), **comparison}
    except SourceError as error:
        return {"status": "UNVERIFIED", "reason": str(error), **comparison}


def prepare_context(root, live, ref, *, fetch=read_public_json, recheck=False):
    if recheck:
        if not live or not is_git_id(ref):
            raise SourceError("--recheck requires --live and --ref with a verified full commit ID.")
        return _recheck_context(root, ref, fetch)
    if not live:
        return local_context(root, ref or "HEAD")
    try:
        return github_context(fetch)
    except SourceError as error:
        if ref is None:
            raise
        result = local_context(root, ref)
        result["github_unavailable"] = str(error)
        return result
