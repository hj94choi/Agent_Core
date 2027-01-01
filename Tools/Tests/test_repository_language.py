"""Exercise repository prose review with disposable, local Git objects."""

from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from Agent_Harness.context import SPECIFICATION_URL
from Agent_Harness.verification import verify_core
from Agent_Harness.workspace import audit_workspace


class RepositoryLanguageTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.git("init", "-q")
        self.git("config", "core.autocrlf", "false")
        self.write("README.md", "# Read me\n")
        self.write("AGENTS.md", "Review the change.\n")
        self.write("CHATGPT.md", f"# Setup\n```text\nUse {SPECIFICATION_URL}\n```\n")
        self.base = self.commit()

    def git(self, *args):
        return subprocess.check_output(
            ["git", "-C", str(self.root), "-c", "user.name=Fixture",
             "-c", "user.email=fixture@example.invalid", "-c", "commit.gpgsign=false", *args],
            text=True).strip()

    def write(self, name, content):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content.encode("utf-8"))

    def commit(self):
        self.git("add", ".")
        self.git("commit", "-qm", "Fixture")
        return self.git("rev-parse", "HEAD")

    def test_cli_reports_locations_without_disclosing_prose(self):
        self.write("README.md", "\ufeff# Read me\r\n\r\n한글 문장이 섞였습니다.\r\n")
        self.write("AGENTS.md", "Review the change.\n追加の手順を確認します。\n")
        cli = Path(__file__).resolve().parents[1] / "core.py"
        result = subprocess.run([sys.executable, "-B", cli, "verify", "--repo", self.root],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 1, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["status"], "REVIEW")
        self.assertEqual(report["findings"], [
            ["REPOSITORY_LANGUAGE", "worktree AGENTS.md:2"],
            ["REPOSITORY_LANGUAGE", "worktree README.md:3"]])

    def test_clean_working_copy_cannot_hide_staged_prose(self):
        self.write("QUICKSTART.md", "Check the result. 다음 단계를 진행합니다.\n")
        self.git("add", "QUICKSTART.md")
        self.write("QUICKSTART.md", "Check the result. Continue with the next step.\n")
        self.assertEqual(audit_workspace(self.root)["findings"],
                         [["REPOSITORY_LANGUAGE", "index QUICKSTART.md:1"]])
        self.git("add", "QUICKSTART.md")
        self.assertEqual(audit_workspace(self.root)["status"], "PASS")

    def test_active_prompt_is_prose_in_working_and_committed_checks(self):
        self.write("CHATGPT.md", f"# Setup\n```text\nUse {SPECIFICATION_URL}\n"
                   "Name the skipped item. 한 줄이어도 ‘항목명 최초 실행’ 명시.\n```\n")
        self.assertEqual(audit_workspace(self.root)["findings"],
                         [["REPOSITORY_LANGUAGE", "worktree CHATGPT.md:4"]])
        candidate = self.commit()
        with patch("Agent_Harness.verification.run_checks") as suite, redirect_stdout(StringIO()) as out:
            self.assertEqual(verify_core(self.root, self.base, candidate), 1)
        suite.assert_not_called()
        self.assertIn("REVIEW REPOSITORY_LANGUAGE candidate CHATGPT.md:4", out.getvalue())

    def test_literal_examples_translations_and_fixtures_remain_allowed(self):
        self.write("README.md", """# Read me
[한국어](README.ko.md) · Choose **설정 → 저장**, `다시 시작` or 「設定」.
The exact text is “최초 실행”, ‘실패’ or "テスト".
> 한 줄 그대로 인용

```text
한국어 문장 예시
```
~~~~python
print("かな")
~~~
추가 입력
~~~~
""")
        self.write("CHATGPT.md", f"```text\nUse {SPECIFICATION_URL}. Quote `설정` exactly.\n```\n"
                   "```python\n# 테스트 입력\n```\n")
        for path in ("README.ko.md", "AGENTS.ja.md", "Tests/README.md", "Tests/example.py"):
            self.write(path, "한국어 테스트 입력과 かな\n")
        self.git("add", ".")
        self.assertEqual(audit_workspace(self.root)["status"], "PASS")
        self.write("README.md", (self.root / "README.md").read_text(encoding="utf-8")
                   + "Use `설정` before continuing. 다음은 예시가 아닙니다.\n")
        self.assertEqual(audit_workspace(self.root)["status"], "REVIEW")
