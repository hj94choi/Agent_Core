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
    def test_requested_check_stays_with_executor_for_this_turn(self):
        with tempfile.TemporaryDirectory() as directory:
            store = Path(directory).resolve()
            repo = store / "project"
            repo.mkdir()

            def submit(text, turn="check"):
                return hook.handle(dict(hook_event_name="UserPromptSubmit", session_id="test",
                                        turn_id=turn, cwd=str(repo), prompt=text), repo, store)

            def finish(text, turn="check", active=False):
                return hook.handle(dict(hook_event_name="Stop", session_id="test", turn_id=turn,
                                        cwd=str(repo), last_assistant_message=text,
                                        stop_hook_active=active), repo, store)

            submit("수정하고 검증해줘.")
            for reply in ("직접 명령을 실행해 결과를 보내주세요.",
                          "추가 승인 필요 없음. 계속 진행할까요?",
                          "추가 비용이 발생하지 않습니다. 계속 진행할까요?",
                          "Please run the tests and send me the output.",
                          "No extra cost. Should I continue?"):
                with self.subTest(reply=reply):
                    self.assertIn("handoff", finish(reply).get("reason", ""))
                    self.assertNotIn("decision", finish(reply, active=True))

            for reply in ("수정 후 검증을 마쳤습니다.", "기기에서 직접 들어보고 알려주세요.",
                          "관리자 승인이 필요합니다. 계속 진행할까요?",
                          "비용은 없습니다. 공개 승인이 필요합니다. 진행할까요?",
                          "추가 비용이 발생합니다. 계속 진행할까요?",
                          "추가 비용이 발생하지 않는다는 보장이 없습니다. 계속 진행할까요?",
                          "I cannot guarantee no extra cost. Should I continue?",
                          "If no extra cost applies, should I continue?",
                          "로그인이 필요합니다. 직접 명령을 실행해 결과를 보내주세요.",
                          "I cannot access the device. Please run the tests and send me the output.",
                          "No extra cost. Permission is required. Should I continue?",
                          'The example says "Please run the tests and send me the output."'):
                self.assertEqual(finish(reply), {}, reply)
            for i, prompt in enumerate(("이게 무슨 뜻이야?", "검증 방법만 설명해줘.",
                                        "먼저 물어봐.", 'Translate "run the tests".',
                                        "Don't run the tests.", "Stop now")):
                submit(prompt, str(i))
                self.assertEqual(finish("직접 명령을 실행해 결과를 보내주세요.", str(i)), {})
            submit("Run the tests.", "english")
            self.assertIn("handoff", finish("Please run the tests and send me the output.",
                                            "english").get("reason", ""))
            for turn, limit in enumerate(("Ask me first.", "Pause until I confirm.", "Only explain."), 20):
                submit("Run the tests.", str(turn))
                self.assertIn("handoff", finish("Should I run the tests?", str(turn))["reason"])
                submit(limit, str(turn))
                self.assertEqual(finish("Should I run the tests?", str(turn)), {})
            self.assertIn("handoff", finish("Should I run the tests?", "english")["reason"])
            for i, limit in enumerate(("Ask me first.", "Pause until I confirm.", "Only explain.")):
                turn = "goal" + str(i)
                submit("Goal: fix the build and verify the upgrade.", turn)
                submit(limit, turn)
                self.assertEqual(finish("Approval is pending. Should I continue?", turn), {})
                self.assertEqual(finish("Paused as requested.", turn), {})
                again = submit("continue", "resume" + str(i))
                self.assertIn("2 earlier unresolved", again["hookSpecificOutput"]["additionalContext"])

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
