"""Guidance cannot grant permission, close work or suppress a correction."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from Agent_Harness import feedback_hook as hook
from Agent_Harness import task_scope as scope

ROOT = Path(__file__).resolve().parents[2]


class TaskScope(unittest.TestCase):
    def test_selects_work_by_effect_across_languages(self):
        examples = {
            "light": ["3 * 17?", 'Translate "delete it" into French.', "이 문장을 번역해 줘", "42% 계산"],
            "normal": ["Fix the label in settings", "파일 이름 수정", "Run the test suite"],
            "thorough": ["Continue the migration", "여러 프로젝트를 수정해 줘", "다시 같은 오류야",
                         "Resume", "same as before", "계속해 줘"],
            "strict": ["How do I revoke a user token?", "결과를 외부에 공유해 줘", "앱을 게시해 줘",
                       "세션 키를 교체하고 접근을 막아 줘", "폴더를 없애 줘", "post the results publicly",
                       "배포 전 확인", "계산하고 PR을 병합해", "review permissions", "change the sandbox",
                       "Translate it and publish it", "ＲＥＳＥＴ the database", "run \x60git push\x60",
                       "계속하고 유료 결제도 해", "x" * scope.MAX_TEXT + " upload"],
        }
        for level, prompts in examples.items():
            for task in prompts:
                with self.subTest(task=task[:35]):
                    self.assertEqual(scope.select_scope(task), level)

    def test_only_a_translation_can_set_aside_a_quoted_effect(self):
        self.assertEqual(scope.select_scope('Translate "git push" into French.'), "light")
        for suffix in ("and execute it", "then do it", "and apply it", "and run it"):
            self.assertEqual(scope.select_scope('Translate "git push" ' + suffix), "strict")
        self.assertEqual(scope.select_scope("Calculate 2+2 then execute the script."), "normal")

    def test_floor_and_mixed_requests_cannot_downgrade(self):
        self.assertEqual(scope.select_scope("what now?", minimum="thorough"), "thorough")
        self.assertEqual(scope.select_scope("deploy now", minimum="normal"), "strict")
        for task in ("", "  ", None, {}):
            with self.assertRaises(ValueError):
                scope.select_scope(task)
        with self.assertRaises(ValueError):
            scope.select_scope("hi", minimum="none")
        self.assertEqual(scope.instructions("only light please. deploy", "FULL"), "FULL")
        self.assertEqual(scope.instructions("3+2", "FULL", minimum="strict"), "FULL")

    def test_cli_preserves_static_starter_and_rejects_bad_input(self):
        def call(*args, data=b""):
            return subprocess.run([sys.executable, "-IB", "Tools/core.py", "instructions", *args],
                                  input=data, cwd=ROOT, capture_output=True, timeout=20)
        full = call()
        self.assertEqual(full.returncode, 0, full.stderr)
        self.assertIn(b"SPECIFICATION.md", full.stdout)
        strict = call("--task-stdin", data=b"publish to production")
        self.assertEqual((strict.returncode, strict.stdout), (0, full.stdout))
        short = call("--task-stdin", data=b"Explain example_private_input")
        self.assertEqual(short.returncode, 0, short.stderr)
        self.assertLess(len(short.stdout), len(full.stdout))
        self.assertNotIn(b"example_private_input", short.stdout)
        for raw in (b"", b"\xff", b"X" * (4 * scope.MAX_TEXT + 1)):
            rejected = call("--task-stdin", data=raw)
            self.assertNotEqual(rejected.returncode, 0)
            self.assertFalse(rejected.stdout)

    def test_real_hook_routes_each_turn_without_remembering_grants(self):
        with tempfile.TemporaryDirectory() as directory:
            store = Path(directory).resolve()
            repo = store / "project"
            repo.mkdir()

            def fire(text, turn):
                event = dict(hook_event_name="UserPromptSubmit", session_id="test",
                             turn_id=str(turn), cwd=str(repo), prompt=text)
                return hook.handle(event, repo, store)

            for i, (task, expected) in enumerate([
                    ("Translate sample_canary", "light"), ("에디터 색상 수정", "normal"),
                    ("Compare multiple projects", "thorough"), ("Publish the update", "strict"),
                    ("Calculate 2+2", "light")]):
                result = fire(task, i)
                message = result["hookSpecificOutput"]["additionalContext"]
                self.assertIn(scope.FOCUS[expected], message)
                self.assertIn("FBK-040", message)
                self.assertNotIn("sample_canary", json.dumps(result))
                self.assertNotIn("decision", result)
            self.assertEqual(fire("Stop now", 6), {})
            self.assertEqual(fire("Only explain, do not edit the permission rules", 7),
                             hook.context(hook.SCREEN))
