"""Verify source provenance using a fake GitHub transport."""

import base64
import hashlib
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
