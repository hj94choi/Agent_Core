"""Load the public Core rules for a caller before it requests a model response."""

import base64
import hashlib
from http.client import HTTPException
import json
import re
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .git_source import SourceError, git, is_git_id, resolve_commit


SPECIFICATION = "Specification/SPECIFICATION.md"
REPO_URL = "https://github.com/hj94choi/Agent_Core"
SPECIFICATION_URL = f"{REPO_URL}/blob/main/{SPECIFICATION}"
GITHUB_API = "https://api.github.com/repos/hj94choi/Agent_Core"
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


def read_public_json(url):
    request = Request(url, headers={"Accept": "application/vnd.github+json", "User-Agent": "Agent-Core-context"})
    try:
        with build_opener(RejectRedirects()).open(request, timeout=8) as response:
            data = response.read(MAX_RESPONSE_BYTES + 1)
        if len(data) > MAX_RESPONSE_BYTES:
            raise SourceError("The public GitHub response exceeded the size limit.")
        result = json.loads(data)
    except (OSError, ValueError, HTTPException) as error:
        raise SourceError("Could not read the public Agent Core source from GitHub.") from error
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


def github_context(fetch):
    branch = fetch(f"{GITHUB_API}/git/ref/heads/main")
    target = branch.get("object")
    if (branch.get("ref") != "refs/heads/main" or not isinstance(target, dict)
            or target.get("type") != "commit" or not is_git_id(target.get("sha"))):
        raise SourceError("Could not establish the current public main commit.")
    commit = target["sha"]
    file = fetch(f"{GITHUB_API}/contents/{SPECIFICATION}?ref={commit}")
    if (file.get("type") != "file" or file.get("path") != SPECIFICATION
            or file.get("encoding") != "base64" or not isinstance(file.get("content"), str)):
        raise SourceError("GitHub returned an invalid specification file record.")
    try:
        data = base64.b64decode("".join(file["content"].split()), validate=True)
    except ValueError as error:
        raise SourceError("GitHub returned an invalid specification payload.") from error
    if len(data) != file.get("size"):
        raise SourceError("The specification size does not match the GitHub record.")
    result = context_record("GITHUB_MAIN", commit, file.get("sha"), data)
    result["url"] = f"{REPO_URL}/blob/{commit}/{SPECIFICATION}"
    return result


def local_context(root, ref):
    commit = resolve_commit(root, ref)
    source = f"{commit}:{SPECIFICATION}"
    blob = git(root, "rev-parse", "--verify", source).strip()
    data = git(root, "show", source).encode("utf-8")
    return context_record("LOCAL_COMMIT", commit, blob, data)


def prepare_context(root, live, ref, *, fetch=read_public_json):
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
