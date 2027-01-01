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


class CorrectionSubjects(unittest.TestCase):
    def test_status_alternatives_do_not_name_conjunctions_or_modifiers(self):
        from Agent_Harness.feedback_items import items
        for phrase in ("되는건지 안되는건지", "되는 건지 안 되는 건지", "되는건지 안 되는 건지",
                       "되는 건지 안되는건지", "됐는지, 안 됐는지"):
            with self.subTest(phrase=phrase):
                report = f"설명이 긴 상태는 여전하고, {phrase} 모르겠다.\n뭘 위한 기능인지 모르면 실패작이다."
                self.assertEqual(items(report), [])
                self.assertEqual(items(report + "\n검색과 인쇄가 빠졌어."), [{"검색"}, {"인쇄"}])

    def test_prose_cannot_become_a_list_in_a_later_paragraph(self):
        from Agent_Harness.feedback_items import items
        text = ("안내가 부족한 건 여전하고, 되는건지 안되는건지 모르겠다.\n\n"
                "작업하려 했는데, 불필요한 변경으로 잘못 수정한 부분이 생겼다.")
        self.assertEqual(items(text), [])
        self.assertEqual(items("검색과 인쇄가 빠졌어.\n\n" + text), [{"검색"}, {"인쇄"}])
        self.assertEqual(items(text + "\n\n검색과 인쇄가 빠졌어."), [{"검색"}, {"인쇄"}])
        self.assertEqual(items(text + "\n\n> PDF와 CSV가 빠졌어."), [])

    def test_only_later_direct_omissions_join_the_status_report(self):
        from Agent_Harness.feedback_items import items
        text = "되는건지 안 되는 건지 모르겠다.\n\n"
        for later in ("검색이 빠졌어.\n\n인쇄가 빠졌어.", "저장과 내보내기 예시다. 검색과 인쇄가 빠졌어.",
                      "검색과 인쇄가 안 돼.", "검색이 빠졌어.\n\n> 예시와 기타가 빠졌어.\n\n인쇄가 빠졌어."):
            self.assertEqual(items(text + later), [{"검색"}, {"인쇄"}])
        self.assertEqual(items(text + "검색과 인쇄는 그대로 유지해."), [])

    def test_direct_failures_and_separate_evidence_survive(self):
        from Agent_Harness import feedback_items as subjects
        self.assertEqual(subjects.items("닫기, 저장, 인쇄가 안돼."), [{"닫기"}, {"저장"}, {"인쇄"}])
        self.assertEqual(subjects.items("검색도 안 되고, 인쇄도 안 돼."), [{"검색"}, {"인쇄"}])
        self.assertEqual(subjects.items("검색 실패. 저장 실패."), [{"검색"}, {"저장"}])
        secret = bytes(16)
        groups = [[subjects.digest(secret, "item:" + word)] for word in ("검색", "인쇄")]
        self.assertEqual(subjects.missing("검색을 수정했고 테스트 통과.", secret, groups), [2])
        self.assertEqual(subjects.missing("검색과 인쇄를 수정했고 테스트 통과.", secret, groups), [])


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

    def test_status_check_preserves_separate_corrections(self):
        question = "실행이 되는지 안 되는지 확인해줘"
        self.assertNotIn("REVIEW", self.send(question))
        self.assertEqual(record(self.repo, self.store)["observations"], 0)
        self.assertEqual(self.stop("실행을 확인했습니다."), {})
        self.assertIn("REVIEW", self.send(question + ". 검색이 빠졌어.", turn_id="t2"))
        self.assertIn("REVIEW", self.send(question + ". 인쇄가 안 돼.", turn_id="t3"))
        self.assertIn("REVIEW", self.send(question, turn_id="t4", correction_report=True))
        self.assertEqual(record(self.repo, self.store)["observations"], 3)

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

    def test_one_corrected_item_cannot_clear_another(self):
        for n, prompt in enumerate(["PNG와 JPEG를 또 누락했어.", "PNG가 빠졌어.\n\nJPEG도 빠졌어.",
                                    "PNG와 JPEG를 추가하고 테스트해 줘."]):
            turn = str(n)
            self.assertIn("2 possible items", self.send(prompt, turn_id=turn))
            partial = "원인은 필터 누락입니다. PNG를 수정했고 테스트를 통과했습니다."
            self.assertIn("2 of 2", self.stop(partial, turn_id=turn)["reason"])
            warning = self.stop(partial, turn_id=turn, stop_hook_active=True)
            self.assertNotIn("decision", warning)
            self.assertIn("SCOPE", warning["systemMessage"])
            full = "원인은 필터 누락입니다. PNG와 JPEG를 수정했고 모두 테스트를 통과했습니다."
            self.assertEqual(self.stop(full, turn_id=turn, stop_hook_active=True), {})

    def test_resumes_only_unfinished_items_in_the_same_conversation(self):
        self.send("1. Alpha를 고쳐줘.\n2. Beta를 고쳐줘.")
        partial = "Alpha를 수정했고 테스트를 통과했습니다."
        self.assertIn("2 of 2", self.stop(partial)["reason"])
        self.assertNotIn("unresolved", self.send("continue", turn_id="u", session_id="other"))
        self.assertNotIn("unresolved", self.send("일반 질문입니다.", turn_id="q"))
        self.assertEqual(self.stop("일반 답변입니다.", turn_id="q"), {})
        self.assertIn("1 earlier unresolved", self.send("이어서 남은 작업을 진행해.", turn_id="next"))
        self.assertIn("1 of 1", self.stop(partial, turn_id="next")["reason"])
        self.assertEqual(self.stop("Beta를 수정했고 테스트를 통과했습니다.", turn_id="next",
                                   stop_hook_active=True), {})
        self.assertNotIn("unresolved", self.send("continue", turn_id="later"))

    def test_verified_merge_survives_status_and_unrelated_caveat(self):
        self.send("PR과 main을 검증해줘.")
        answer = ("목표 2개 중 2개 완료 · 보류 0개.\n"
                  "| PR 및 main 병합 | [PR #7](https://example.org/pull/7) 병합 완료. "
                  "원격·로컬 main 커밋과 검증한 소스 일치 |\n"
                  "일부 응답은 실패 항목으로 분류했습니다. 설치된 실행 파일은 변경하지 않았습니다.")
        self.assertEqual(self.stop(answer), {})
        self.assertNotIn("unresolved", self.send("continue", turn_id="next"))

    def test_blocker_accounts_for_one_item_without_completing_it(self):
        self.send("Alpha와 Beta를 수정해줘.")
        self.assertEqual(self.stop("Alpha를 수정했고 검증했습니다. Beta는 권한이 없어서 검증 불가입니다."), {})
        self.assertIn("1 earlier unresolved", self.send("continue", turn_id="next"))
        self.assertIn("1 of 1", self.stop("Alpha를 수정했고 검증했습니다.", turn_id="next")["reason"])
        self.assertEqual(self.stop("Beta를 수정했고 검증했습니다.", turn_id="next", stop_hook_active=True), {})
        self.assertNotIn("unresolved", self.send("continue", turn_id="later"))

    def test_unconfirmed_merge_or_later_failure_does_not_clear_gaps(self):
        self.send("PR과 main을 검증해줘.")
        for reply in ("목표 2개 중 2개 완료 · 보류 0개.", "PR #7을 main에 병합했습니다.",
                      "PR과 main 병합을 검증할 예정입니다.", "> PR과 main 병합 완료 확인"):
            self.assertIn("1, 2 of 2", self.stop(reply)["reason"])
        self.assertIn("2 of 2", self.stop("PR과 main 병합 완료 확인. main 검증 실패.")["reason"])
        self.assertIn("1 earlier unresolved", self.send("continue", turn_id="next"))
        self.assertEqual(self.stop("main에 병합된 것을 확인했습니다.", turn_id="next"), {})
        self.assertNotIn("unresolved", self.send("continue", turn_id="later"))

    def test_new_task_cannot_clear_an_earlier_same_named_item(self):
        self.send("Alpha와 Beta를 수정해줘.")
        self.assertIn("2 of 2", self.stop("Alpha를 수정했고 검증했습니다.")["reason"])
        self.send("Beta와 Delta를 수정해줘.", turn_id="other")
        self.assertEqual(self.stop("Beta와 Delta를 수정했고 검증했습니다.", turn_id="other"), {})
        self.assertNotIn("unresolved", self.send("continue", turn_id="next"))
        self.assertIn("1 earlier unresolved", self.send("이전 작업을 재개해줘.", turn_id="older"))

    def test_new_work_does_not_inherit_or_resolve_blocked_items(self):
        self.send("Alpha와 Beta를 수정해줘.")
        self.assertEqual(self.stop("Alpha를 수정했고 검증했습니다. Beta는 권한이 없어서 검증 불가입니다."), {})
        for turn, prompt in [
            ("history", "이전 작업의 중단 기록이 다른 작업에 영향을 주지 않도록 코어를 수정해줘."),
            ("delegate", "다른 프로젝트에서 Gamma를 알아서 처리해."),
            ("report", "왜 또 질문하는 거야? Gamma를 수정해줘."),
            ("goal", "Goal: fix the build and verify the upgrade."),
        ]:
            with self.subTest(turn=turn):
                hint = self.send(prompt, turn_id=turn)
                self.assertNotIn("earlier unresolved", hint)
                if turn == "report":
                    self.assertIn("REVIEW", hint)
                self.assertEqual(self.stop("원인을 확인했습니다. Gamma와 Beta를 수정했고 검증했습니다. "
                                           "Build fixed and tested. Upgrade updated and verified.", turn_id=turn), {})
        self.assertIn("1 earlier unresolved", self.send("이전 작업을 재개해줘.", turn_id="resume"))
        self.assertIn("1 of 1", self.stop("Alpha를 검증했습니다.", turn_id="resume")["reason"])

    def test_in_flight_legacy_stop_keeps_only_own_obligations(self):
        from Agent_Harness import feedback_scope as scope
        self.send("Alpha와 Beta를 수정해줘.")
        db = self.store / "feedback-scope-v1.sqlite3"
        event = dict(session_id="private-session", turn_id="legacy")
        session, legacy = scope.keys(event, self.repo)
        with closing(sqlite3.connect(db)) as con, con:
            items, = con.execute("SELECT items FROM turns WHERE session=?", (session,)).fetchone()
            con.execute("DROP TABLE origins")
            con.execute("INSERT INTO turns VALUES(?,?,?,?,?,?,?)", (session, legacy, 0, items, 2, 0, items))
        self.assertIsNone(scope.resumed_items(self.store, self.repo, event))
        self.assertEqual(self.stop("Gamma를 수정했고 검증했습니다.", turn_id="legacy"), {})
        with closing(sqlite3.connect(db)) as con, con:
            con.execute("UPDATE turns SET resume=1 WHERE id=?", (legacy,))
        self.assertIn("1 of 1", self.stop("Gamma를 검증했습니다.", turn_id="legacy")["reason"])
        self.assertEqual(self.stop("Alpha를 수정했고 검증했습니다.", turn_id="legacy"), {})
        self.assertIn("2 earlier unresolved", self.send("이전 작업을 재개해줘.", turn_id="earlier"))

    def test_continue_stays_with_the_latest_unnamed_task(self):
        self.send("Alpha와 Beta를 수정해줘.")
        self.assertIn("2 of 2", self.stop("Alpha를 수정했고 검증했습니다.")["reason"])
        self.send("Create a color palette.", turn_id="new")
        self.assertNotIn("unresolved", self.send("계속해", turn_id="next"))
        self.assertIn("1 earlier unresolved", self.send("이전 작업을 재개해줘.", turn_id="old"))

    def test_only_explicit_continuations_resume_scope(self):
        from Agent_Harness.feedback_scope import is_continuation
        for prompt in ("계속해", "이어서 남은 작업을 진행해.", "마저 해줘.", "이전 작업 계속해줘",
                       "Please continue.", "Resume the previous task", "finish the rest"):
            self.assertTrue(is_continuation(prompt), prompt)
        for prompt in ("계속 질문해?", "계속 진행하지 마", "이전 작업은 설명만 해줘", "중단된 작업의 표시를 수정해",
                       "다른 프로젝트를 끝까지 진행해", "Continue testing Gamma", "Don't continue.", "Resume?"):
            self.assertFalse(is_continuation(prompt), prompt)

    def test_resume_keeps_pending_tasks_separate_even_with_shared_names(self):
        self.send("Alpha와 Beta를 수정해줘.")
        self.assertEqual(self.stop("Alpha와 Beta는 권한이 없어서 검증 불가입니다."), {})
        self.send("Beta와 Gamma를 수정해줘.", turn_id="second")
        # The previous adapter stored inherited copies as fresh obligations.
        with closing(sqlite3.connect(self.store / "feedback-scope-v1.sqlite3")) as con, con:
            first, second = con.execute("SELECT session,remaining FROM turns ORDER BY rowid").fetchall()
            combined = json.dumps(json.loads(second[1]) + [json.loads(first[1])[0]])
            con.execute("INSERT INTO turns VALUES(?,?,?,?,?,?,?)", (first[0], "legacy", 0, combined, 3, 0, combined))
        self.assertIn("2 earlier unresolved", self.send("Resume the previous task", turn_id="recent"))
        partial = "Beta를 수정했고 검증했습니다."
        self.assertIn("2 of 2", self.stop(partial, turn_id="recent")["reason"])
        self.assertIn("1 earlier unresolved", self.send("이어서 진행해.", turn_id="remaining"))
        self.assertEqual(self.stop("Gamma를 수정했고 검증했습니다.", turn_id="remaining"), {})
        # A delayed Stop for the later task cannot settle the older Beta.
        self.assertEqual(self.stop("Beta와 Gamma를 수정했고 검증했습니다.", turn_id="recent"), {})
        self.assertNotIn("unresolved", self.send("continue", turn_id="finished"))
        self.assertIn("2 earlier unresolved", self.send("이전 작업 계속해줘", turn_id="older"))
        self.assertEqual(self.stop("Alpha와 Beta를 수정했고 검증했습니다.", turn_id="older"), {})
        self.assertNotIn("unresolved", self.send("continue", turn_id="empty"))

    def test_merge_receipt_only_covers_the_named_targets(self):
        self.send("PR과 main을 검증해줘.")
        self.assertIn("2 of 2", self.stop("[PR #7](https://example.org/main) 병합 완료 확인.")["reason"])
        answer = ("- PR #7 생성 및 main 병합\n- 병합 커밋 abc1234\n"
                  "- 로컬·원격 main과 검증한 수정본의 소스 일치 확인")
        self.assertEqual(self.stop(answer, stop_hook_active=True), {})
        self.assertNotIn("unresolved", self.send("continue", turn_id="next"))

    def test_later_uncertainty_does_not_confirm_a_named_result(self):
        self.send("Alpha와 Beta를 수정해줘.")
        done = "Alpha and Beta fixed and verified. "
        for tail in ("However, the verification failed.", "하나는 미완료입니다."):
            self.assertIn("1, 2 of 2", self.stop(done + tail)["reason"])
        for tail in ("Beta는 진행 중입니다.", "Beta was never tested.", "Beta는 검증 전입니다."):
            self.assertIn("2 of 2", self.stop(done + tail)["reason"])
        self.assertIn("1 earlier unresolved", self.send("continue", turn_id="next"))

    def test_request_verbs_are_not_separate_targets(self):
        prompt = "그럼 누락 알림의 원인을 분석하고 개선해줘. PR과 main도 검증해줘."
        self.assertIn("2 possible items", self.send(prompt))
        self.assertIn("2 of 2", self.stop("원인을 확인해 수정했고 검증했습니다. PR 병합 완료 확인.")["reason"])

    def test_historical_condition_does_not_revoke_checked_merge(self):
        self.send("PR과 main을 검증해줘.")
        reply = ("[PR #7](https://example.org/pull/7)가 main에 병합된 것을 확인했습니다.\n"
                 "## 원인\n- 일부 항목이 미완료이면 완료한 항목도 다시 추적했습니다.")
        self.assertEqual(self.stop(reply), {})
        self.assertNotIn("unresolved", self.send("continue", turn_id="next"))

    def test_condition_cannot_prove_success_or_mask_an_actual_gap(self):
        self.send("Alpha와 Beta를 수정해줘.")
        partial = "Alpha fixed and verified. Beta 검증이 실패하면 다시 검사합니다."
        self.assertIn("2 of 2", self.stop(partial)["reason"])
        done = "Alpha and Beta fixed and verified. "
        self.assertIn("1, 2 of 2", self.stop(done + "일부 항목이 미완료입니다.")["reason"])
        self.assertIn("2 of 2", self.stop(done + "오류가 발생하면 재검사합니다. Beta는 미완료입니다.")["reason"])
        self.assertIn("2 of 2", self.stop(done + "실패하면 다시 시도하지만 Beta 검증은 실패했습니다.")["reason"])
        self.assertEqual(self.stop(done + "Beta 검증이 실패하면 다시 시도합니다."), {})

    def test_long_goal_keeps_pending_work_with_the_agent(self):
        for index, (prompt, offer) in enumerate([
            ("매번 지시하지 않아도 끝까지 진행해줘.", "테스트가 남았습니다. 이어서 진행할까요?"),
            ("Keep working until the goal is verified.", "The build is pending. Should I continue?"),
            ("목표는 빌드 오류를 해결하고 회귀 검증해줘.", "수정했습니다. 검증도 진행할까요?"),
            ("Goal: fix the build and verify the upgrade.", "Should I proceed?"),
        ]):
            session = dict(session_id=str(index))
            self.assertIn("authorized subagents", self.send(prompt, **session))
            self.assertIn("handoff", self.stop(offer, **session)["reason"])
            self.assertNotIn("decision", self.stop(offer, stop_hook_active=True, **session))
            self.assertIn("Observe active work", self.send("continue", turn_id="next", **session))
            self.assertEqual(self.stop("Build fixed and tested. Upgrade updated and verified.",
                                       turn_id="next", **session), {})
            self.assertNotIn("handoff", self.send("Update the title.", turn_id="new", **session))
            self.assertNotIn("Observe active work", self.send("continue", turn_id="another", **session))

    def test_pending_decision_or_stop_is_not_a_routine_handoff(self):
        hint = self.send("병렬 세션 없이 목표를 달성할 때까지 계속해줘.")
        self.assertIn("Observe active work", hint)
        self.assertNotIn("subagents", hint)
        self.assertIn("handoff", self.stop("계속 진행할까요?")["reason"])
        for reply in ("관리자 승인이 필요합니다. 계속 진행할까요?",
                      "추가 비용이 발생합니다. 그래도 진행할까요?",
                      "Access blocked by policy. Should I proceed?",
                      "A decision is pending. Should I continue?"):
            self.assertEqual(self.stop(reply), {})
        self.assertNotIn("handoff", self.send("먼저 물어봐.", turn_id="ask"))
        self.assertNotIn("handoff", self.send("continue", turn_id="later"))

    def test_multiple_goal_items_respect_decisions_and_explicit_limits(self):
        goal = "Goal: fix the build and verify the upgrade. "
        for limit in ("Pause for now.", "Pause until I confirm.", "Pause this work.", "Stop here.",
                      "Ask me first.", "지금은 보류.", "지금은 중지해."):
            hint = self.send(goal + limit, turn_id=limit)
            self.assertNotIn("subagents", hint)
            self.assertNotIn("possible items", hint)
            self.assertEqual(self.stop("Paused as requested.", turn_id=limit), {})
        for limit in ("Don't use subagents.", "Do not delegate.", "No parallelism.",
                      "서브에이전트 사용하지 말아줘."):
            self.assertNotIn("subagents", self.send(goal + limit, turn_id=limit))
        self.send(goal, session_id="pending")
        self.assertEqual(self.stop("Approval is pending. Should I continue?", session_id="pending"), {})
        hint = self.send("continue", session_id="pending", turn_id="resume")
        self.assertIn("2 earlier unresolved", hint)
        result = self.stop("Approval already received. Should I continue?", session_id="pending",
                           turn_id="resume")
        self.assertIn("handoff", result["reason"])
        self.assertIn("1, 2 of 2", result["reason"])
        self.assertIn("handoff", self.stop("No approval needed. Should I continue?",
                                           session_id="pending", turn_id="resume")["reason"])

    def test_goal_discussion_and_limits_do_not_start_work(self):
        for prompt in ("끝까지 진행해 주는 방식이야?", "끝까지 진행해줘. 지금은 보류해.",
                       "Explain how to keep working until done.", "Don't continue until the tests pass.",
                       'Translate "work until done".',
                       "Only explain. Continue until all tests pass.", "장기 작업을 설명해줘."):
            self.assertNotIn("handoff", self.send(prompt))
        self.assertEqual(self.call(dict(hook_event_name="UserPromptSubmit", cwd=str(self.repo),
                                        session_id="private-session", turn_id="stop",
                                        prompt="끝까지 진행해줘. 지금은 잠시 멈춰.")), {})
        self.assertEqual(list(self.store.glob("*.sqlite3")), [])

    def test_delegation_and_cancellation(self):
        self.assertIn("REVIEW", self.send("내 의뢰를 전부 수행하지 않았는데 질문을 하고있어. 자율적으로 진행해."))
        offer = "원인은 확인 누락이었습니다. 한 곳을 수정했고 검사에 통과했습니다. 나머지도 진행할까요?"
        self.assertIn("handoff", self.stop(offer)["reason"])
        self.assertNotIn("decision", self.stop(offer, stop_hook_active=True))
        self.assertEqual(self.stop("권한이 없어서 원격 확인은 검증 불가입니다."), {})
        self.assertIn("handoff", self.send("검증해 줘.", turn_id="two"))
        self.assertIn("handoff", self.stop("나머지도 진행할까요?", turn_id="two")["reason"])
        self.assertEqual(self.call(dict(hook_event_name="UserPromptSubmit", cwd=str(self.repo),
                                        session_id="private-session", turn_id="three", prompt="작업 취소")), {})
        self.assertNotIn("handoff", self.send("검증해 줘.", turn_id="four"))

    def test_an_exclusion_does_not_hide_other_subjects(self):
        prompt = "1. PNG를 수정해.\n2. JPEG를 수정해.\n3. GIF는 제외해."
        self.assertIn("2 possible items", self.send(prompt))
        self.assertIn("2 of 2", self.stop("PNG를 수정했고 테스트를 통과했습니다.")["reason"])
        report = "PNG와 JPEG를 수정했고 모든 테스트가 통과했습니다."
        self.assertEqual(self.stop(report, stop_hook_active=True), {})

    def test_no_scope_for_explanations_or_quoted_data(self):
        for prompt in ["PNG와 JPEG가 빠졌어. 설명만 해줘.", "‘PNG와 JPEG를 추가해’ 이걸 번역해 줘.",
                       "왜 PNG와 JPEG를 추가해야 하나요?", "Just explain how to fix PNG and JPEG."]:
            self.assertNotIn("possible items", self.send(prompt))
            self.assertEqual(self.stop("설명입니다."), {})
        self.assertEqual(list(self.store.glob("*.sqlite3")), [])

    def test_before_and_after_rows_do_not_share_failures(self):
        self.send("CSV와 TSV를 추가하고 테스트해 줘.")
        answer = "CSV와 TSV를 활성화하고 저장 결과를 확인했습니다.\n- 수정 전: 이전 검사 실패."
        self.assertEqual(self.stop(answer), {})
        self.assertIn("2 of 2", self.stop(answer + "\n- 수정 후: TSV 검사 실패.")["reason"])

    def test_no_raw_pending_subjects_or_duplicate_submit(self):
        prompt = "QuartzExample와 IndigoExample를 수정해 줘. 자율적으로 진행해."
        self.assertEqual(self.send(prompt), self.send(prompt))
        db = self.store / "feedback-scope-v1.sqlite3"
        with closing(sqlite3.connect(db)) as con:
            self.assertEqual(con.execute("SELECT count(*) FROM turns").fetchone()[0], 1)
        for value in ("quartzexample", "indigoexample", "private-session", str(self.repo)):
            self.assertNotIn(value.lower().encode(), db.read_bytes().lower())

    def test_only_exact_local_coverage_can_reconcile_a_resumed_table(self):
        from Agent_Harness import feedback_scope
        self.send("CSV와 TSV를 추가하고 테스트해 줘.")
        self.assertIn("2 earlier unresolved", self.send("이어서 진행해.", turn_id="more"))
        event = dict(session_id="private-session", turn_id="more", stop_hook_active=False,
                     last_assistant_message="| CSV | 저장 확인 |\n| TSV | 저장 확인 |")
        values = feedback_scope.resumed_items(self.store, self.repo, event)
        self.assertTrue(values)
        self.assertEqual(feedback_scope.finish(self.store, self.repo, event, {}, linked=(b"x", []))["decision"], "block")
        partial = dict(event, last_assistant_message="CSV 저장 확인")
        self.assertEqual(feedback_scope.finish(self.store, self.repo, partial, {}, linked=values)["decision"], "block")
        self.assertEqual(feedback_scope.finish(self.store, self.repo, event, {}, linked=values), {})
        self.assertNotIn("unresolved", self.send("이어서 진행해.", turn_id="later"))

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
