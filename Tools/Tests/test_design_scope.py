"""Design is a domain hint. It cannot override risk, limits or correction review."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from Agent_Harness import feedback_hook as hook
from Agent_Harness import task_scope as scope

ROOT = Path(__file__).resolve().parents[2]


class DesignScope(unittest.TestCase):
    def test_domain_is_independent_of_risk(self):
        for text, web, desktop in [
            ("웹사이트의 첫 화면을 모바일에서도 보기 좋게 수정해줘.", True, False),
            ("웹사이트를 만들 때 첫 화면을 어떻게 구성할지 알려줘.", True, False),
            ("프로그램 설정 창의 버튼과 글자 간격을 수정해줘.", False, True),
            ("버튼을 추가해줘.", False, False),
            ("Create a desktop app.", False, True),
            ("Build a web page and check keyboard focus.", True, False),
            ("Resize the title bar and improve responsive web design.", True, True),
            ("Change ＵＩ icons, then update the database.", False, False),
        ]:
            with self.subTest(text=text):
                guidance = scope.instructions(text, "START")
                for name in ("Engineering_Standards/UI_STANDARD.md", "Engineering_Standards/ICONS.md",
                             "Design_Tokens.json", "Design_Reference.json", "verify --repo PROJECT_ROOT --design"):
                    self.assertIn(name, guidance)
                self.assertEqual("Web:" in guidance, web)
                self.assertEqual("--desktop" in guidance, desktop)
        self.assertEqual(scope.select_scope("Explain responsive web design"), "light")
        self.assertEqual(scope.select_scope("Change the UI", minimum="thorough"), "thorough")

    def test_unrelated_targets_and_quoted_data_are_unchanged(self):
        for text in (
            "파일 이름을 수정해줘.", "프로그램의 메모리 크기를 알려줘.", "웹사이트에서 글자 수 세줘.",
            "Design a database schema", "Explain SQL window functions", "Check website uptime",
            "Test a web API", "Compare button batteries", "Open a maintenance window",
            "다음 버튼을 두 번 누르면 몇 번째 항목이야?", "Click the next button.",
            'Translate "Create a desktop app" into French.', "Translate UI into Korean",
            "다음 문구를 번역해줘. “웹사이트의 레이아웃을 변경해줘.”",
            "Summarize this:\n> Change the website buttons\n~~~\nBuild an app\n~~~",
        ):
            with self.subTest(text=text):
                self.assertEqual(scope.route(text)[1], "")
        self.assertEqual(scope.instructions("Deploy the API", "START"), "START")

    def test_strict_cli_retains_the_entire_starter(self):
        def call(*args, text=""):
            return subprocess.run([sys.executable, "-IB", "Tools/core.py", "instructions", *args],
                                  input=text.encode(), cwd=ROOT, capture_output=True,
                                  check=True, timeout=20).stdout
        static = call().rstrip()
        strict = call("--task-stdin", text="비공개_예시 웹사이트의 버튼을 바꾸고 PR을 병합해줘")
        self.assertTrue(strict.startswith(static))
        self.assertIn(b"UI_STANDARD.md", strict[len(static):])
        self.assertNotIn("비공개_예시".encode(), strict)

    def test_hook_keeps_scope_and_correction_checks(self):
        with tempfile.TemporaryDirectory() as directory:
            store = Path(directory).resolve()
            repo = store / "project"
            repo.mkdir()

            def send(text, turn):
                event = dict(hook_event_name="UserPromptSubmit", session_id="session",
                             turn_id=str(turn), cwd=str(repo), prompt=text)
                return hook.handle(event, repo, store)

            self.assertEqual(send("Fix the site UI. Stop now", 1), {})
            self.assertEqual(send("Only explain the website layout", 2), hook.context(hook.SCREEN))
            result = send("Change the desktop app buttons and deploy", 3)
            self.assertNotIn("decision", result)
            message = result["hookSpecificOutput"]["additionalContext"]
            self.assertIn(scope.FOCUS["strict"], message)
            self.assertIn("UI_STANDARD.md", message)
            self.assertIn("--desktop", message)
            self.assertEqual(send("Calculate 2+2", 4), hook.context(scope.reminder("light")))
            with patch.object(hook, "reported", return_value=True):
                review = send("You ignored the website layout.", 5)
            context = review["hookSpecificOutput"]["additionalContext"]
            self.assertIn("REVIEW", context)
            self.assertIn("UI_STANDARD.md", context)
            self.assertIn("Web:", context)
            self.assertIn(scope.FOCUS["thorough"], context)
