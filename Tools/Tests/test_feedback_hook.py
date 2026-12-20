"""Drive the real hook CLI in temporary projects without calling a model."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

from Agent_Harness.feedback import record

ROOT = Path(__file__).resolve().parents[2]
CLI = ROOT / "Tools/core.py"


class CorrectionIntake(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store = Path(folder.name).resolve()
        self.repo = self.store / "test project"
        self.repo.mkdir()
        self.git("init", "-qb", "main")
        self.git("commit", "--allow-empty", "-qm", "fixture")

    def git(self, *args):
        subprocess.run(["git", "-c", "user.name=Fixture", "-c", "user.email=test@example.invalid",
                        "-c", "commit.gpgsign=false", *args], check=True, cwd=self.repo)

    def call(self, event, store=None, mode="feedback-hook"):
        cmd = [sys.executable, "-I", "-B", CLI, mode, "--repo", self.repo,
               "--observations", store or self.store]
        proc = subprocess.run(cmd, cwd=self.repo, input=json.dumps(event).encode(), capture_output=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return json.loads(proc.stdout)

    def send(self, prompt, **overrides):
        event = dict(hook_event_name="UserPromptSubmit", session_id="private-session", turn_id="t1",
                     cwd=str(self.repo), prompt=prompt)
        return self.call({**event, **overrides})["hookSpecificOutput"]["additionalContext"]

    def stop(self, answer, **overrides):
        event = dict(hook_event_name="Stop", session_id="private-session", turn_id="t1",
                     cwd=str(self.repo), last_assistant_message=answer, stop_hook_active=False)
        return self.call({**event, **overrides})

    def test_report_opens_before_any_tool_or_test(self):
        context = self.send("왜 또 검증도 안 하고 완료라고 했어?")
        self.assertIn("FBK-040", context)
        self.assertIn("REVIEW", context)
        topic, = record(self.repo, self.store)["topics"]
        self.assertEqual((topic["category"], topic["origin"], topic["latest_observation"]),
                         ("correction", "reported", "REVIEW"))

    def test_indirect_reports_and_missing_step(self):
        reports = ["다시 똑같은 문제가 생겼어", "절차를 누락한 거잖아", "벌써 세 번 말했잖아",
                   "설치가 여전히 안 돼", "체크 결과가 틀렸어", "왜 또 허락을 요구해?",
                   "You skipped the check again.", "You said it worked but it still fails.",
                   "また同じ不具合が起きた"]
        for i, line in enumerate(reports):
            with self.subTest(i=i):
                self.assertIn("REVIEW", self.send(line, turn_id=str(i)))
        self.assertEqual(record(self.repo, self.store)["observations"], len(reports))

    def test_question_quote_and_data_do_not_create_cases(self):
        for line in ["왜 그 방식을 선택했어?", "반복문 사용법을 알려줘", "오류를 처리하는 코드 예시",
                     "> You skipped the check again.", 'Translate "you skipped the check" into French.',
                     "다음을 번역해 줘\n```\n왜 또 지침을 어겼어?\n```", "Thanks!"]:
            self.assertIn("FBK-040", self.send(line))
        self.assertEqual(self.stop("OK"), {})
        self.assertEqual(list(self.store.glob("*.sqlite3")), [])

    def test_replay_new_turn_and_source_change(self):
        msg = "왜 또 지침을 어겼어?"
        self.send(msg)
        self.send(msg)
        self.git("commit", "--allow-empty", "-qm", "after")
        self.assertEqual(self.stop(None)["decision"], "block")
        self.send(msg, turn_id="t2")
        summary = record(self.repo, self.store)
        self.assertEqual(summary["observations"], 2)
        self.assertTrue(summary["topics"][0]["repeated"])
        self.assertEqual(summary["topics"][0]["interventions"], 2)

    def test_no_replay_no_merely_promised_fix(self):
        self.send("You ignored my instructions again.")
        self.assertEqual(self.stop("Sorry. I will check and fix this.")["decision"], "block")
        self.assertEqual(self.stop("Done", turn_id="t2"), {})
        self.assertEqual(self.stop("Done", session_id="other"), {})
        retry = self.stop("Done", stop_hook_active=True)
        self.assertNotIn("decision", retry)
        self.assertIn("REVIEW", retry["systemMessage"])

    def test_explanation_fix_and_explicit_blocker_never_prove_success(self):
        self.send("왜 또 빠뜨렸어?")
        for answer in ["원인은 예외 처리 누락입니다. 저장 경로를 수정했습니다. 회귀 검사 6개 통과.",
                       "파일을 확인했습니다. 권한이 없어 원본 저장 검증은 미확인입니다.",
                       "Cause was a missing default. Updated the parser. 3 tests passed."]:
            self.assertEqual(self.stop(answer), {})
        summary = record(self.repo, self.store)
        self.assertEqual(summary["completion"], "NOT_RUN")
        self.assertEqual(summary["topics"][0]["latest_observation"], "REVIEW")

    def test_semantic_signal_does_not_require_trigger_words(self):
        self.assertIn("REVIEW", self.send("That is the old one.", correction_report=True))
        self.assertEqual(self.stop("Sorry")["decision"], "block")
        self.assertNotIn("REVIEW", self.send("That is the old one.", turn_id="other",
                                             correction_report="True"))

    def test_explicit_stop_wins(self):
        result = self.call(dict(hook_event_name="UserPromptSubmit", cwd=str(self.repo),
                                session_id="private-session", turn_id="t1",
                                prompt="틀렸어. 그만해.", correction_report=True))
        self.assertEqual(result, {})
        self.assertEqual(self.stop("Stopped."), {})

    def test_entry_points_trigger_and_reconcile_in_normal_chats(self):
        spec = (ROOT / "Specification/SPECIFICATION.md").read_text(encoding="utf-8")
        reply = spec.split("### RSP-010")[1].split("## 7.")[0]
        finish = spec.split("### FIN-030")[1].split("## 15.")[0]
        for section in (reply, finish, (ROOT / "AGENTS.md").read_text(encoding="utf-8"),
                        (ROOT / "CHATGPT.md").read_text(encoding="utf-8").split("```text")[1].split("```")[0]):
            self.assertIn("FBK-040", section)
        self.assertIn("omission", spec.split("### FBK-040")[1])

    def test_no_private_text_or_paths(self):
        private = "never-log-this-phrase"
        reply = self.send("You missed the check again. " + private, transcript_path=private)
        output = json.dumps(self.stop(private))
        db, = self.store.glob("*.sqlite3")
        for secret in (private, "private-session", str(self.repo)):
            self.assertNotIn(secret, reply + output)
            self.assertNotIn(secret.encode(), db.read_bytes())
        with closing(sqlite3.connect(db)) as con:
            self.assertEqual(con.execute("SELECT count(*) FROM signals").fetchone()[0], 1)
        self.assertEqual(subprocess.check_output(["git", "status", "--porcelain"], cwd=self.repo), b"")

    def test_unsupported_or_invalid_input_is_visible_and_does_not_block_user(self):
        for event in [{}, {"hook_event_name": "Stop", "cwd": str(self.repo)},
                      {"hook_event_name": "UserPromptSubmit", "cwd": str(self.repo), "prompt": 123}]:
            result = self.call(event)
            self.assertNotIn("decision", result)
            self.assertIn("UNVERIFIED", result["systemMessage"])
        self.assertEqual(self.call(dict(hook_event_name="UserPromptSubmit", cwd=str(self.store),
                                        session_id="s", turn_id="t", prompt="You missed a check.")), {})
        self.assertFalse(list(self.store.glob("*.sqlite3")))

    def test_unavailable_storage_still_routes_correction(self):
        result = self.call(dict(hook_event_name="UserPromptSubmit", cwd=str(self.repo),
                                session_id="s", turn_id="t", prompt="You missed a check."), store=self.repo)
        self.assertIn("UNVERIFIED", result["systemMessage"])
        self.assertIn("FBK-040", result["hookSpecificOutput"]["additionalContext"])
        self.assertFalse(list(self.repo.glob("*.sqlite3")))

    def test_generated_config_runs_without_network_or_user_files(self):
        cfg = self.call({}, mode="feedback-hooks")
        self.assertEqual(set(cfg), {"hooks"})
        self.assertEqual(set(cfg["hooks"]), {"UserPromptSubmit", "Stop"})
        for name, groups in cfg["hooks"].items():
            command, = groups[0]["hooks"]
            self.assertEqual(command["type"], "command")
            self.assertIn(" -I -B ", command["command"])
            self.assertIn("feedback-hook ", command["command"])
        self.assertFalse((self.repo / ".codex").exists())
