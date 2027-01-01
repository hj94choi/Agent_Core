"""Verify source provenance using a fake GitHub transport."""

import base64
import hashlib
from http.client import IncompleteRead
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timedelta
from io import BytesIO, StringIO
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
from urllib.error import HTTPError, URLError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import core
from Agent_Harness.context import (
    GITHUB_API, GITHUB_REPOSITORY_ID, GUIDE, SPECIFICATION, SPECIFICATION_URL,
    github_context, live_index, prepare_context, read_public_json,
)
from Agent_Harness.git_source import SourceError


class LiveContextTests(unittest.TestCase):
    def setUp(self):
        self.commit = "a" * 40
        self.specification = b"# Agent Operations Specification\n**Version:** 0.10.1\n"
        self.blob = hashlib.sha1(
            f"blob {len(self.specification)}\0".encode("ascii") + self.specification
        ).hexdigest()
        self.urls = []
        self.repository = {"id": GITHUB_REPOSITORY_ID, "full_name": "hj94choi/Agent_Core"}
        self.file = {
            "type": "file",
            "path": SPECIFICATION,
            "size": len(self.specification),
            "sha": self.blob,
            "content": base64.b64encode(self.specification).decode("ascii"),
            "encoding": "base64",
        }

    def fetch(self, url):
        self.urls.append(url)
        if url == GITHUB_API:
            return self.repository
        if url.endswith("/git/ref/heads/main"):
            return {"ref": "refs/heads/main", "object": {"type": "commit", "sha": self.commit}}
        return self.file

    def test_copyable_instructions_point_to_metadata_before_the_specification(self):
        guide = (core.ROOT / GUIDE).read_text(encoding="utf-8")
        instructions = guide.partition("```text\n")[2].partition("\n```")[0]
        self.assertIn(SPECIFICATION_URL, instructions.split())
        before_source = instructions.partition(SPECIFICATION_URL)[0]
        self.assertRegex(before_source, rf"\brepository ID {GITHUB_REPOSITORY_ID}\b")
        self.assertIn(GITHUB_API, before_source.split())
        # Test the copyable block itself, including the order of the live read.
        live = instructions.splitlines()[-1]
        self.assertIn("GitHub app first", live)
        self.assertRegex(live, r"After discovery call get_repo .*verify ID.*fetch_commit\(main\).*fetch_file at SHA")
        self.assertIn("Require fresh pin", live)
        self.assertLessEqual(len((instructions + "\n").replace("\n", "\r\n")), 1500)

    def test_pinned_read_transports_the_rule_and_provenance(self):
        result = github_context(self.fetch)
        self.assertEqual(self.urls, [
            GITHUB_API,
            f"{GITHUB_API}/git/ref/heads/main",
            f"{GITHUB_API}/contents/{SPECIFICATION}?ref={self.commit}",
        ])
        self.assertEqual(result["version"], "0.10.1")
        self.assertEqual(result["source"], "GITHUB_MAIN")
        self.assertEqual(result["repository_id"], GITHUB_REPOSITORY_ID)
        self.assertEqual(result["commit"], self.commit)
        self.assertEqual(result["blob"], self.blob)
        self.assertEqual(result["text"].encode("utf-8"), self.specification)
        self.assertIn(f"/blob/{self.commit}/", result["url"])

    def test_recheck_matches_pinned_git_text_without_fetching_the_file(self):
        accepted = prepare_context(core.ROOT, False, "HEAD")
        self.commit = accepted["commit"]
        result = prepare_context(core.ROOT, True, self.commit, fetch=self.fetch, recheck=True)
        self.assertEqual(self.urls, [GITHUB_API, f"{GITHUB_API}/git/ref/heads/main"])
        self.assertEqual(result, dict(accepted, previous_commit=self.commit, main_commit=self.commit,
                                      repository_id=GITHUB_REPOSITORY_ID, revision="UNCHANGED"))

    def test_recheck_requires_live_identity_and_exact_pin_before_reuse(self):
        for live, ref in ((False, self.commit), (True, None), (True, "HEAD"), (True, self.commit[:8])):
            with self.subTest(ref=ref), self.assertRaises(SourceError):
                prepare_context(core.ROOT, live, ref, fetch=self.fetch, recheck=True)
        self.assertFalse(self.urls)
        for metadata in ({"id": 123}, {"full_name": None}, {"full_name": "other/Agent_Core"},
                         {"full_name": "hj94choi/other"}):
            with self.subTest(metadata=metadata), patch("Agent_Harness.context.local_context") as local:
                self.urls.clear()
                self.repository = {"id": GITHUB_REPOSITORY_ID, "full_name": "hj94choi/Agent_Core", **metadata}
                result = prepare_context(core.ROOT, True, self.commit, fetch=self.fetch, recheck=True)
                self.assertEqual(self.urls, [GITHUB_API])
                local.assert_not_called()
                self.assertEqual((result["status"], result["revision"]), ("UNVERIFIED", "UNKNOWN"))
                self.assertIsNone(result["main_commit"])
                self.assertNotIn("text", result)

    def test_recheck_reads_new_main_even_when_the_old_pin_is_available(self):
        previous = "b" * 40
        with patch("Agent_Harness.context.local_context") as local:
            result = prepare_context(core.ROOT, True, previous, fetch=self.fetch, recheck=True)
            local.assert_not_called()
        self.assertEqual(result["revision"], "CHANGED")
        self.assertEqual(result["previous_commit"], previous)
        self.assertEqual(result["main_commit"], self.commit)
        self.assertEqual(result["source"], "GITHUB_MAIN")
        self.assertEqual(result["text"].encode(), self.specification)
        self.assertEqual(self.urls[-1], f"{GITHUB_API}/contents/{SPECIFICATION}?ref={self.commit}")

    def test_recheck_invalid_local_snapshot_uses_the_verified_remote_file(self):
        with patch("Agent_Harness.context.local_context", side_effect=[
                SourceError("Invalid blob"), {"commit": "b" * 40}]):
            for _ in range(2):
                result = prepare_context(core.ROOT, True, self.commit, fetch=self.fetch, recheck=True)
                self.assertEqual((result["source"], result["revision"]), ("GITHUB_MAIN", "UNCHANGED"))
                self.assertEqual(result["commit"], self.commit)
                self.assertIn("local_unavailable", result)

    def test_recheck_cli_does_not_fall_back_after_a_change(self):
        self.file["sha"] = "0" * 40
        args = ["prepare", "--live", "--recheck", "--ref", "b" * 40]
        with patch("Agent_Harness.context.build_opener") as opener, redirect_stdout(StringIO()) as output:
            response = opener.return_value.open.return_value.__enter__.return_value
            response.read.side_effect = [json.dumps(self.fetch(url)).encode() for url in
                                         (GITHUB_API, "mock/git/ref/heads/main", "mock/file")]
            self.assertEqual(core.main(args), 2)
        result = json.loads(output.getvalue())
        self.assertEqual((result["status"], result["revision"]), ("UNVERIFIED", "CHANGED"))
        self.assertEqual(result["main_commit"], self.commit)
        self.assertNotIn("text", result)
        self.assertNotIn("commit", result)

    def test_unverified_repository_never_reads_the_ref_or_file(self):
        for metadata in ({}, {"id": 123}, {"id": str(GITHUB_REPOSITORY_ID)}):
            with self.subTest(metadata=metadata), patch("Agent_Harness.context.build_opener") as opener:
                response = opener.return_value.open.return_value.__enter__.return_value
                response.read.return_value = json.dumps(metadata).encode()
                with redirect_stdout(StringIO()) as output:
                    self.assertEqual(core.main(["prepare", "--live"]), 2)
                record = json.loads(output.getvalue())
                self.assertEqual(record["status"], "UNVERIFIED")
                self.assertIn("repository ID", record["reason"])
                opener.return_value.open.assert_called_once()

    def test_structured_mcp_requires_complete_results_in_identity_order(self):
        def structured(url):
            return {"isError": False, "structuredContent": self.fetch(url)}
        self.assertEqual(github_context(structured)["blob"], self.blob)
        self.assertEqual(len(self.urls), 3)
        for failure in ({"isError": True, "structuredContent": self.repository},
                        {"error_code": "INVALID_ARGUMENT"}, {"truncated": True, **self.repository},
                        {"nextCursor": "partial", "structuredContent": self.repository}, []):
            requests = []
            with self.assertRaises(SourceError):
                github_context(lambda url: requests.append(url) or failure)
            self.assertEqual(requests, [GITHUB_API])

    def test_duplicate_json_fields_refused(self):
        with patch("Agent_Harness.context.build_opener") as opener:
            response = opener.return_value.open.return_value.__enter__.return_value
            response.read.return_value = b'{"id":1,"id":1482368766}'
            with self.assertRaisesRegex(SourceError, "malformed JSON"):
                read_public_json(GITHUB_API)

    def test_tampered_bytes_do_not_get_ready_status(self):
        self.file["content"] = base64.b64encode(self.specification.replace(b"0.10.1", b"9.10.1")).decode()
        with self.assertRaisesRegex(SourceError, "do not match the Git blob"):
            prepare_context(core.ROOT, True, None, fetch=self.fetch)

    def test_incomplete_http_response_is_unverified_or_explicit_fallback(self):
        with patch("Agent_Harness.context.build_opener") as opener:
            response = opener.return_value.open.return_value.__enter__.return_value
            response.read.side_effect = IncompleteRead(b"partial", 10)
            with redirect_stdout(StringIO()) as output:
                self.assertEqual(core.main(["prepare", "--live"]), 2)
            record = json.loads(output.getvalue())
            self.assertEqual(record["status"], "UNVERIFIED")
            self.assertIn("incomplete", record["reason"])
            with patch("Agent_Harness.context.local_context", return_value={
                "status": "READY", "source": "LOCAL_COMMIT", "commit": "b" * 40,
            }) as local:
                result = prepare_context(core.ROOT, True, "HEAD")
                local.assert_called_once_with(core.ROOT, "HEAD")
                self.assertEqual(result["source"], "LOCAL_COMMIT")
                self.assertIn("github_unavailable", result)

    def test_explicit_fallback_preserves_its_source_label(self):
        with patch("Agent_Harness.context.local_context", return_value={
            "status": "READY", "source": "LOCAL_COMMIT", "commit": "b" * 40,
        }) as local:
            self.repository["id"] = 123
            result = prepare_context(core.ROOT, True, "HEAD", fetch=self.fetch)
        local.assert_called_once_with(core.ROOT, "HEAD")
        self.assertEqual(result["source"], "LOCAL_COMMIT")
        self.assertEqual(result["commit"], "b" * 40)
        self.assertIn("repository ID", result["github_unavailable"])
        self.assertEqual(self.urls, [GITHUB_API])

    def test_transport_diagnostics_distinguish_rate_limits_http_and_network(self):
        cases = (
            (HTTPError(GITHUB_API, 403, "", {"X-RateLimit-Remaining": "0"}, BytesIO()),
             r"rate limit reached \(HTTP 403\)"),
            (HTTPError(GITHUB_API, 403, "", {"Retry-After": "30"}, BytesIO()),
             r"rate limit reached \(HTTP 403\)"),
            (HTTPError(GITHUB_API, 403, "", {}, BytesIO(b'{"message":"Secondary rate limit"}')),
             r"rate limit reached \(HTTP 403\)"),
            (HTTPError(GITHUB_API, 429, "", {}, BytesIO()), r"rate limit reached \(HTTP 429\)"),
            (HTTPError(GITHUB_API, 403, "", {}, BytesIO(b'{"message":"Forbidden"}')),
             r"request failed \(HTTP 403\)"),
            (HTTPError(GITHUB_API, 503, "", {}, BytesIO()), r"request failed \(HTTP 503\)"),
            (URLError(TimeoutError()), "timed out"),
            (URLError("test DNS failure"), "network error"),
        )
        for error, message in cases:
            with self.subTest(message=message), patch("Agent_Harness.context.build_opener") as opener:
                opener.return_value.open.side_effect = error
                with self.assertRaisesRegex(SourceError, message):
                    read_public_json(GITHUB_API)

    def test_malformed_json_is_distinct_from_http_or_network_failure(self):
        with patch("Agent_Harness.context.build_opener") as opener:
            response = opener.return_value.open.return_value.__enter__.return_value
            response.read.return_value = b'{"id":'
            with self.assertRaisesRegex(SourceError, "malformed JSON"):
                read_public_json(GITHUB_API)

    def index_file(self, headings="### CAN-010 — Example\n### FBK-040 — Feedback\n"):
        self.repository["default_branch"] = "main"
        data = self.specification + headings.encode()
        blob = hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()
        self.file.update(size=len(data), sha=blob, content=base64.b64encode(data).decode())

    def test_live_index_returns_only_verified_metadata_and_ordered_rule_ids(self):
        self.index_file()
        result = live_index(fetch=self.fetch)
        self.assertEqual(self.urls, [
            GITHUB_API, f"{GITHUB_API}/git/ref/heads/main",
            f"{GITHUB_API}/contents/{SPECIFICATION}?ref={self.commit}",
        ])
        observed = result.pop("observed_at")
        self.assertIn("T", observed)
        self.assertEqual(datetime.fromisoformat(observed.replace("Z", "+00:00")).utcoffset(), timedelta(0))
        self.assertEqual(result, {
            "status": "READY", "source": "GITHUB_MAIN", "kind": "RULE_INDEX",
            "repository_id": GITHUB_REPOSITORY_ID, "commit": self.commit, "blob": self.file["sha"],
            "path": SPECIFICATION, "url": SPECIFICATION_URL.replace("/main/", f"/{self.commit}/"),
            "version": "0.10.1", "rule_ids": ["CAN-010", "FBK-040"],
        })

    def test_live_index_rejects_incomplete_or_wrong_identity_before_reading_main(self):
        self.index_file()
        valid = self.repository.copy()
        for field, wrong in (("id", 123), ("full_name", "other/Agent_Core"), ("default_branch", "dev")):
            for value in (None, wrong):
                with self.subTest(field=field, value=value):
                    self.repository = valid.copy()
                    if value is None:
                        del self.repository[field]
                    else:
                        self.repository[field] = value
                    self.urls.clear()
                    with self.assertRaises(SourceError):
                        live_index(fetch=self.fetch)
                    self.assertEqual(self.urls, [GITHUB_API])

    def test_live_index_rejects_bad_blob_and_invalid_headings(self):
        self.index_file()
        self.file["sha"] = "0" * 40
        with self.assertRaises(SourceError):
            live_index(fetch=self.fetch)
        for headings in ("", "### CAN-010 — First\n### CAN-010 — Second\n",
                         "### CAN-010 — First\n### FBK-04 — Malformed\n",
                         "### CAN-010 — First\n###\tFBK-040 — Feedback\n",
                         "### CAN-010 — First\n~~~\n### FBK-040 — Example\n~~~\n"):
            with self.subTest(headings=headings), self.assertRaises(SourceError):
                self.index_file(headings)
                live_index(fetch=self.fetch)

    def test_live_index_cli_routes_only_explicit_live_index_requests(self):
        args = ["prepare", "--live", "--index"]
        self.index_file()
        record = live_index(fetch=self.fetch)
        with patch("Agent_Harness.context.live_index", return_value=record) as index, \
                patch("Agent_Harness.context.prepare_context") as prepare:
            with redirect_stdout(StringIO()) as output:
                self.assertEqual(core.main(args), 0)
            index.assert_called_once_with()
            self.assertEqual(json.loads(output.getvalue()), record)
            index.side_effect = SourceError("network error")
            with redirect_stdout(StringIO()) as output:
                self.assertNotEqual(core.main(args), 0)
            self.assertEqual(json.loads(output.getvalue()), {"status": "UNVERIFIED", "reason": "network error"})
            index.reset_mock()
            for invalid in (["prepare", "--index"], args + ["--ref", self.commit],
                            args + ["--recheck"], ["snapshot", "--index"]):
                with self.subTest(args=invalid), redirect_stderr(StringIO()), self.assertRaises(SystemExit) as error:
                    core.main(invalid)
                self.assertEqual(error.exception.code, 2)
            index.assert_not_called()
            prepare.assert_not_called()
