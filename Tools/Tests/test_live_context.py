"""Verify source provenance using a fake GitHub transport."""

import base64
import hashlib
from http.client import IncompleteRead
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import core
from Agent_Harness.context import GITHUB_API, SPECIFICATION, github_context, prepare_context
from Agent_Harness.git_source import SourceError


class LiveContextTests(unittest.TestCase):
    def setUp(self):
        self.commit = "a" * 40
        self.specification = b"# Agent Operations Specification\n**Version:** 0.10.1\n"
        self.blob = hashlib.sha1(
            f"blob {len(self.specification)}\0".encode("ascii") + self.specification
        ).hexdigest()
        self.urls = []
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
        if url.endswith("/git/ref/heads/main"):
            return {"ref": "refs/heads/main", "object": {"type": "commit", "sha": self.commit}}
        return self.file

    def test_pinned_read_transports_the_rule_and_provenance(self):
        result = github_context(self.fetch)
        self.assertEqual(self.urls, [
            f"{GITHUB_API}/git/ref/heads/main",
            f"{GITHUB_API}/contents/{SPECIFICATION}?ref={self.commit}",
        ])
        self.assertEqual(result["version"], "0.10.1")
        self.assertEqual(result["source"], "GITHUB_MAIN")
        self.assertEqual(result["commit"], self.commit)
        self.assertEqual(result["blob"], self.blob)
        self.assertEqual(result["text"].encode("utf-8"), self.specification)
        self.assertIn(f"/blob/{self.commit}/", result["url"])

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
            self.assertEqual(json.loads(output.getvalue())["status"], "UNVERIFIED")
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
            self.file["sha"] = "0" * 40
            result = prepare_context(core.ROOT, True, "HEAD", fetch=self.fetch)
        local.assert_called_once_with(core.ROOT, "HEAD")
        self.assertEqual(result["source"], "LOCAL_COMMIT")
        self.assertEqual(result["commit"], "b" * 40)
        self.assertIn("do not match", result["github_unavailable"])
