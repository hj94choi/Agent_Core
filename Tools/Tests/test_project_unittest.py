"""Real Git and child-process checks for source-bound unit verification."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from Agent_Harness.git_source import SourceError
from Agent_Harness.verification import read_role_review, verify_project_unittest


class ProjectUnitVerificationTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.git('init', '-q')
        self.git('config', 'user.name', 'Fixture')
        self.git('config', 'user.email', 'fixture@example.invalid')
        self.git('config', 'commit.gpgsign', 'false')
        self.git('config', 'core.autocrlf', 'false')

    def git(self, *args):
        return subprocess.check_output(['git', '-C', str(self.root), *args], text=True).strip()

    def commit(self, body):
        (self.root / 'fixture_test.py').write_text('import unittest\n' + body, encoding='utf-8')
        self.git('add', 'fixture_test.py')
        self.git('commit', '-qm', 'fixture')
        return self.git('rev-parse', 'HEAD')

    def verify(self, commit, expected=1):
        return verify_project_unittest(self.root, commit, ['fixture_test.Test'], expected)

    def test_observed_pass_is_bound_to_commit(self):
        from unittest import mock

        commit = self.commit('class Test(unittest.TestCase):\n    def test_ok(self): self.assertEqual(1, 1)\n')
        with mock.patch.object(subprocess, 'Popen', wraps=subprocess.Popen) as launch:
            result, code = self.verify(commit)
        self.assertEqual((code, result['status'], result['commit'], result['tests'], result['exit']),
                         (0, 'PASS', commit, 1, 0))
        commands = [call.args[0] for call in launch.call_args_list]
        tree_reads = [i for i, args in enumerate(commands)
                      if Path(args[0]).stem.lower() == 'git' and 'ls-tree' in args]
        runners = [i for i, args in enumerate(commands) if Path(args[-1]).name == 'unittest_runner.py']
        self.assertEqual(len(tree_reads), 2)
        self.assertEqual(len(runners), 1)
        self.assertLess(tree_reads[0], runners[0])
        self.assertLess(runners[0], tree_reads[1])

    def test_failure_skip_expected_failure_and_wrong_count(self):
        cases = [('    def test_bad(self): self.fail()\n', 1, 'failures'),
                 ('    @unittest.skip("fixture")\n    def test_skip(self): pass\n', 1, 'skips'),
                 ('    @unittest.expectedFailure\n    def test_expected(self): self.fail()\n', 1, 'expected_failures'),
                 ('    def test_ok(self): pass\n', 2, None)]
        for body, expected, key in cases:
            with self.subTest(key=key):
                commit = self.commit('class Test(unittest.TestCase):\n' + body)
                result, code = self.verify(commit, expected)
                self.assertEqual((code, result['status']), (1, 'FAIL'))
                if key:
                    self.assertEqual(result[key], 1)
                else:
                    self.assertNotEqual(result['tests'], result['expected_tests'])

    def test_zero_exit_without_receipt_is_unverified(self):
        commit = self.commit('import os\nclass Test(unittest.TestCase):\n    def test_exit(self): os._exit(0)\n')
        result, code = self.verify(commit)
        self.assertEqual((code, result['status'], result['exit']), (2, 'UNVERIFIED', 0))

    def test_shutdown_failure_cannot_supply_passing_proof(self):
        base = self.commit("class Test(unittest.TestCase): pass\n")
        head = self.commit("import atexit, os\natexit.register(os._exit, 7)\n"
                           "class Test(unittest.TestCase):\n    def test_ok(self): pass\n")
        test = "fixture_test.Test.test_ok"
        result = self.audit(base, head, 1, "--require-test", test,
                            *self.review_args(self.role_plan(base, head)), code=2)
        self.assertEqual((result["status"], result["stage"], result["reason"]),
                         ("UNVERIFIED", "process_exit", "nonzero_after_receipt"))
        self.assertEqual((result["exit"], result["exit_hex"], result["tests"]), (7, "0x00000007", 1))
        self.assertEqual(result["outcomes"], {test: "UNVERIFIED"})
        self.assertEqual(result["role_review"]["status"], "BLOCKED")
        self.assertEqual(result["role_review"]["findings"][0]["proof"], {test: "UNVERIFIED"})
        from Agent_Harness.verification import checked_outcomes
        with self.assertRaises(SourceError):
            checked_outcomes(result, head)

    def test_exit_without_matching_receipt_has_no_case_credit(self):
        from Agent_Harness.verification import project_receipt
        for code in (-1073741819, 3221225477):
            child = subprocess.CompletedProcess([], code, stdout=b'{"token":"wrong"}')
            result, status = project_receipt(child, dict(token="current", expected=1, required=[]), "a" * 40)
            self.assertEqual((status, result["status"], result["stage"]), (2, "UNVERIFIED", "child"))
            self.assertEqual((result["exit"], result["exit_hex"]), (code, "0xC0000005"))
            self.assertNotIn("outcomes", result)

    def test_ordinary_mixed_failure_retains_observed_case_results(self):
        commit = self.commit("class Test(unittest.TestCase):\n"
                             "    def test_a(self): pass\n    def test_b(self): self.fail()\n")
        result, code = self.verify(commit, expected=2)
        self.assertEqual((code, result["status"], result["stage"]), (1, "FAIL", "tests"))
        self.assertEqual(result["outcomes"], {"fixture_test.Test.test_a": "PASS",
                                              "fixture_test.Test.test_b": "FAIL"})

    def test_dirty_or_wrong_ref_prevents_execution(self):
        commit = self.commit('class Test(unittest.TestCase):\n    def test_ok(self): pass\n')
        with self.assertRaises(SourceError):
            self.verify('HEAD')
        (self.root / 'fixture_test.py').write_text('raise AssertionError("must not run")\n')
        with self.assertRaises(SourceError):
            self.verify(commit)

    def test_source_mutation_after_test_prevents_pass(self):
        commit = self.commit('from pathlib import Path\nclass Test(unittest.TestCase):\n'
                             '    def test_mutate(self): Path(__file__).write_text("changed\\n")\n')
        with self.assertRaises(SourceError):
            self.verify(commit)

    def test_invalid_selectors_and_counts_refused(self):
        commit = self.commit('class Test(unittest.TestCase):\n    def test_ok(self): pass\n')
        for selectors, count in (([], 1), (['-h'], 1), (['fixture_test.Test'], 0),
                                 (['fixture_test.Test'], True)):
            with self.subTest(selectors=selectors, count=count), self.assertRaises(SourceError):
                verify_project_unittest(self.root, commit, selectors, count)

    def test_overlapping_selectors_do_not_run_twice(self):
        commit = self.commit('from pathlib import Path\nclass Test(unittest.TestCase):\n'
                             '    def test_ok(self): Path("executed").touch()\n')
        receipt, code = verify_project_unittest(
            self.root, commit, ['fixture_test.Test', 'fixture_test.Test.test_ok'], 2)
        self.assertEqual((code, receipt['status']), (2, 'UNVERIFIED'))
        self.assertFalse((self.root / 'executed').exists())

    def test_distinct_ids_in_receipt(self):
        commit = self.commit('class Test(unittest.TestCase):\n'
                             '    def test_a(self): pass\n    def test_b(self): pass\n')
        receipt, code = self.verify(commit, 2)
        self.assertEqual(code, 0)
        self.assertEqual(receipt['test_ids'], ['fixture_test.Test.test_a', 'fixture_test.Test.test_b'])

    def test_cli_scope_and_execution(self):
        base = self.commit('class Test(unittest.TestCase):\n    def test_ok(self): pass\n')
        head = self.commit('class Test(unittest.TestCase):\n    def test_ok(self): self.assertTrue(True)\n')
        cli = Path(__file__).resolve().parents[1] / 'core.py'
        args = [sys.executable, '-B', str(cli), 'audit', '--repo', str(self.root),
                '--base-ref', base, '--ref', head]
        tests = ['--unit-test', 'fixture_test.Test', '--expected-tests']
        cases = ((['--allow-path', 'fixture_test.py'] + tests + ['1'], 0, 'PASS'),
                 (['--allow-path', 'fixture_test.py'] + tests + ['2'], 1, 'FAIL'),
                 (['--allow-path', 'other.py'] + tests + ['1'], 1, None),
                 (tests + ['1'], 2, None))
        for extra, code, status in cases:
            with self.subTest(extra=extra):
                child = subprocess.run(args + extra, capture_output=True, text=True)
                self.assertEqual(child.returncode, code, child.stdout + child.stderr)
                if status:
                    receipt = json.loads(child.stdout.splitlines()[-1])
                    self.assertEqual((receipt['status'], receipt['commit']), (status, head))
                    self.assertEqual(receipt['base'],base)
                    self.assertEqual(receipt['changed_paths'],['fixture_test.py'])
                    self.assertEqual(receipt['completion'],'NOT_RUN')
                else:
                    self.assertNotIn('"expected_tests"', child.stdout)

    def audit(self, base, head, count, *options, code=0):
        cli = Path(__file__).resolve().parents[1] / "core.py"
        result = subprocess.run(
            [sys.executable, "-B", str(cli), "audit", "--repo", str(self.root),
             "--base-ref", base, "--ref", head, "--allow-path", "fixture_test.py",
             "--unit-test", "fixture_test.Test", "--expected-tests", str(count), *options],
            capture_output=True, text=True)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return json.loads(result.stdout.splitlines()[-1])

    def test_scoped_timeout_never_credits_partial_results(self):
        body = ("import time\nclass Test(unittest.TestCase):\n"
                "    def test_first(self): pass\n"
                "    def test_second(self): time.sleep(5)\n")
        head = self.commit(body)
        receipt = self.audit(head, head, 2, "--test-timeout", "1", code=2)
        self.assertEqual((receipt["status"], receipt["reason"], receipt["timeout_seconds"]),
                         ("UNVERIFIED", "timeout", 1))
        self.assertEqual(receipt["completion"], "NOT_RUN")
        self.assertEqual(receipt["commit"], head)
        self.assertNotIn("outcomes", receipt)

    def test_timeout_bounds_and_success(self):
        head = self.commit("class Test(unittest.TestCase):\n    def test_ok(self): pass\n")
        for seconds in (False, 0, 86401, 0.5, "10"):
            with self.subTest(seconds=seconds), self.assertRaises(SourceError):
                verify_project_unittest(self.root, head, ["fixture_test.Test"], 1, timeout=seconds)
        receipt = self.audit(head, head, 1, "--test-timeout", "30")
        self.assertEqual(receipt["status"], "PASS")

    def test_project_verify_reuses_selection_but_runs_every_test_again(self):
        body = 'class Test(unittest.TestCase):\n    def test_ok(self): self.assertTrue(True)\n'
        base = self.commit(body)
        prior = self.audit(base, base, 1)
        with TemporaryDirectory() as directory:
            file = Path(directory) / "receipt.json"
            file.write_text(json.dumps(prior))
            for replacement, code in [(body + "# edit\n", 0), (body.replace("True)", "False)"), 1),
                                      (body.replace("test_ok", "test_other"), 1)]:
                head = self.commit(replacement)
                cli = Path(__file__).resolve().parents[1] / "core.py"
                child = subprocess.run([sys.executable, "-B", str(cli), "verify", "--repo", self.root,
                                        "--baseline-receipt", file, "--ref", head,
                                        "--allow-path", "fixture_test.py"], capture_output=True, text=True)
                self.assertEqual(child.returncode, code, child.stdout + child.stderr)
                receipt = json.loads(child.stdout.splitlines()[-1])
                self.assertEqual(receipt["required_tests"], prior["test_ids"])
                self.assertEqual(receipt["base"], base)
                self.assertEqual(receipt["completion"], "NOT_RUN")

    def test_same_count_substitution_blocked_before_test_body(self):
        base = self.commit("class Test(unittest.TestCase):\n    def test_version(self): pass\n")
        head = self.commit("from pathlib import Path\nclass Test(unittest.TestCase):\n"
                           "    def test_other(self): Path('executed').touch()\n")
        name = "fixture_test.Test.test_version"
        result = self.audit(base, head, 1, "--require-test", name, code=1)
        self.assertEqual((result["reason"], result["tests"], result["missing"]),
                         ("missing_required", 0, [name]))
        self.assertFalse((self.root / "executed").exists())

    def test_invalid_required_ids_do_not_run(self):
        head = self.commit("class Test(unittest.TestCase):\n    def test_ok(self): pass\n")
        for names in [["-h"], [None], ["id", "id"], "test"]:
            with self.subTest(names=names), self.assertRaises(SourceError):
                verify_project_unittest(self.root, head, ["fixture_test.Test"], 1, required_tests=names)

    def test_no_success_or_invalid_event_sequence_never_passes(self):
        for events in ("startTest stopTest", "startTest addSuccess", "addSuccess startTest stopTest",
                       "startTest addSuccess addSuccess stopTest"):
            with self.subTest(events=events):
                head = self.commit("class Test(unittest.TestCase):\n    def test_ok(self): self.fail()\n"
                                   "    def run(self, result):\n" +
                                   "".join(f"        result.{e}(self)\n" for e in events.split()))
                result, code = self.verify(head)
                self.assertEqual((result["status"], code), ("UNVERIFIED", 2))

    def test_ignored_module_not_credited_to_git(self):
        head = self.commit("class Test(unittest.TestCase):\n    def test_ok(self): pass\n")
        (self.root / ".git/info/exclude").write_text("extra.py\n")
        (self.root / "extra.py").write_text(
            "import unittest\nfrom pathlib import Path\nclass Extra(unittest.TestCase):\n"
            "    def test_ok(self): Path('executed').touch()\n")
        result, code = verify_project_unittest(self.root, head, ["extra.Extra"], 1)
        self.assertEqual((result["reason"], code), ("untracked_test", 2))
        self.assertFalse((self.root / "executed").exists())

    def test_ignored_bytecode_does_not_replace_committed_source(self):
        import py_compile
        head = self.commit("class Test(unittest.TestCase):\n    def test_bad(self): self.fail()\n")
        source = self.root / "fixture_test.py"
        (self.root / ".git/info/exclude").write_text("__pycache__/\n")
        original = source.read_bytes()
        source.write_bytes(original.replace(b"self.fail()", b"pass"))
        py_compile.compile(str(source), doraise=True,
                           invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH)
        source.write_bytes(original)
        result, code = self.verify(head)
        self.assertEqual((result["status"], code), ("FAIL", 1))

    def test_fixture_failure_retains_stage_and_unrun_case(self):
        head = self.commit("class Test(unittest.TestCase):\n    @classmethod\n"
                           "    def setUpClass(cls): raise RuntimeError('private value')\n"
                           "    def test_ok(self): pass\n")
        result, code = self.verify(head)
        self.assertEqual((code, result["tests"], result["stage"], result["errors"]), (1, 0, "fixture", 1))
        self.assertEqual(result["outcomes"], {"fixture_test.Test.test_ok": "NOT_RUN"})
        self.assertNotIn("private value", json.dumps(result))

    def test_subtest_failure_retains_parent_id_only(self):
        head = self.commit("class Test(unittest.TestCase):\n    def test_bad(self):\n"
                           "        for i in range(2):\n"
                           "            with self.subTest(key='private value'): self.fail()\n")
        result, code = self.verify(head)
        self.assertEqual((code, result["failures"]), (1, 2))
        self.assertEqual(result["outcomes"], {"fixture_test.Test.test_bad": "FAIL"})
        self.assertNotIn("private value", json.dumps(result))

    def test_reuse_only_baseline_obligations_and_compare_new_results(self):
        prefix = "fixture_test.Test.test_"
        base = self.commit("class Test(unittest.TestCase):\n    def test_a(self): pass\n"
                           "    def test_b(self): self.fail()\n    def test_c(self): self.fail()\n")
        prior = self.audit(base, base, 3, "--require-test", prefix + "a", code=1)
        head = self.commit("class Test(unittest.TestCase):\n    def test_a(self): self.fail()\n"
                           "    def test_b(self): pass\n    def test_c(self): self.fail()\n"
                           "    def test_new(self): pass\n")
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "receipt.json"
            path.write_text(json.dumps(prior), encoding="utf-8")
            result = self.audit(base, head, 4, "--baseline-receipt", str(path),
                                "--require-test", prefix + "new", code=1)
        self.assertEqual(result["comparison"], {
            "regressed": [prefix + "a"], "recovered": [prefix + "b"],
            "still_failing": [prefix + "c"], "added": [prefix + "new"], "unconfirmed": []})
        self.assertEqual(result["tests"], 4)
        self.assertEqual(result["completion"], "NOT_RUN")

    def test_baseline_omission_blocks_equal_size_replacement(self):
        base = self.commit("class Test(unittest.TestCase):\n    def test_ok(self): pass\n")
        prior = self.audit(base, base, 1)
        head = self.commit("class Test(unittest.TestCase):\n    def test_b(self): pass\n")
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "receipt.json"
            path.write_text(json.dumps(prior), encoding="utf-8")
            result = self.audit(base, head, 1, "--baseline-receipt", str(path), code=1)
        self.assertEqual(result["comparison"], {"missing": ["fixture_test.Test.test_ok"]})
        self.assertEqual(result["tests"], 0)

    def test_wrong_source_and_incomplete_or_ambiguous_history_rejected(self):
        from Agent_Harness.verification import baseline_outcomes
        base = self.commit("class Test(unittest.TestCase):\n    def test_ok(self): pass\n")
        prior = self.audit(base, base, 1)
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "receipt.json"
            for change in (dict(commit="0" * 40), dict(status="FAIL"), dict(exit=False), dict(skips=1),
                           dict(tests=True), dict(test_ids=[]), dict(required_tests=[[]]),
                           dict(outcomes={}), dict(stage="fixture"), dict(completion="PASS")):
                path.write_text(json.dumps(dict(prior, **change)), encoding="utf-8")
                with self.subTest(change=change), self.assertRaises(SourceError):
                    baseline_outcomes(path, base)
            path.write_text('{"exit": 0, ' + json.dumps(prior)[1:], encoding="utf-8")
            with self.assertRaises(SourceError):
                baseline_outcomes(path, base)

    def role_plan(self, base, head):
        roles = ("function", "future", "performance", "design")
        rows = [dict(id=role, role=role, reviewed_by=roles[i - 1], mandatory=i == 0,
                     conflict_open=False, decision="accepted" if i == 0 else "deferred",
                     rationale="Reviewed scope", proof=["fixture_test.Test.test_ok"] if i == 0 else [])
                for i, role in enumerate(roles)]
        return dict(base=base, commit=head, changed_paths=["fixture_test.py"], goal="Check output", findings=rows)

    def review_args(self, plan):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / "review.json"
        data = json.dumps(plan).encode()
        path.write_bytes(data)
        return ["--role-review", str(path), "--role-review-sha256", hashlib.sha256(data).hexdigest()]

    def test_role_review_uses_fresh_scoped_outcomes(self):
        base = self.commit("class Test(unittest.TestCase):\n    def test_ok(self): pass\n")
        prior = self.audit(base, base, 1)
        head = self.commit("class Test(unittest.TestCase):\n    def test_ok(self): self.assertTrue(True)\n")
        args = self.review_args(self.role_plan(base, head))
        test = "fixture_test.Test.test_ok"
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "baseline.json"
            path.write_text(json.dumps(prior), encoding="utf-8")
            result = self.audit(base, head, 1, "--baseline-receipt", str(path), "--require-test", test, *args)
        review = result["role_review"]
        self.assertEqual((result["completion"], result["status"]), ("NOT_RUN", "PASS"))
        self.assertEqual(result["comparison"]["regressed"], [])
        self.assertEqual((review["status"], review["sha256"], review["provenance"]),
                         ("CONSISTENT", args[-1], "UNVERIFIED"))
        self.assertEqual(review["findings"][0]["id"], "function")
        self.assertEqual(review["findings"][0]["proof"], {test: "PASS"})
        self.assertEqual([r["decision"] for r in review["findings"]], ["accepted"] + ["deferred"] * 3)
        self.assertNotIn("Reviewed scope", json.dumps(result))

    def test_role_review_rejects_invalid_decisions_and_reused_proof(self):
        base, head = "a" * 40, "b" * 40
        test = "fixture_test.Test.test_ok"
        changes = [dict(id="design"), dict(id=" "), dict(reviewed_by="function"), dict(role="other"),
                   dict(conflict_open=True), dict(conflict_open=0), dict(rationale=" "), dict(mandatory=1),
                   dict(decision="deferred", proof=[]), dict(decision="approved"), dict(proof=[]),
                   dict(proof=[test, test]), dict(proof=["fixture_test.Test.test_other"]),
                   dict(proof=[[test]]), dict(kind="native-windows"), dict(approval=True)]
        for change in changes:
            plan = self.role_plan(base, head)
            plan["findings"][0].update(change)
            with self.subTest(change=change), self.assertRaises(SourceError):
                self.validate_review(plan)
        for change in [dict(decision="accepted", proof=[test]), dict(proof=[test])]:
            plan = self.role_plan(base, head)
            plan["findings"][1].update(change)
            with self.subTest(change=change), self.assertRaises(SourceError):
                self.validate_review(plan)

    def validate_review(self, plan):
        _, path, _, digest = self.review_args(plan)
        return read_role_review(Path(path), digest, "a" * 40, "b" * 40,
                                ("fixture_test.py",), ["fixture_test.Test.test_ok"])

    def test_role_review_requires_complete_pinned_scope(self):
        plan = self.role_plan("a" * 40, "b" * 40)
        self.validate_review(plan)
        for change in [dict(base="c" * 40), dict(commit="c" * 40), dict(changed_paths=["other.py"]),
                       dict(goal=""), dict(findings=plan["findings"][:3]), dict(findings=[None]),
                       dict(findings=plan["findings"][1:] + [dict(plan["findings"][0],
                            mandatory=False, decision="rejected", proof=[])]), dict(completion="PASS")]:
            with self.subTest(change=change), self.assertRaises(SourceError):
                self.validate_review(dict(plan, **change))
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "review.json"
            for data in [b'{"goal":"other",' + json.dumps(plan).encode()[1:], b' ' * 1_048_577, b'\xff']:
                path.write_bytes(data)
                with self.subTest(size=len(data)), self.assertRaises(SourceError):
                    read_role_review(path, hashlib.sha256(data).hexdigest(), plan["base"], plan["commit"],
                                     plan["changed_paths"], ["fixture_test.Test.test_ok"])

    def test_role_review_pin_and_obligations_checked_before_import(self):
        base = self.commit("class Test(unittest.TestCase): pass\n")
        head = self.commit("from pathlib import Path\nPath('imported').touch()\n")
        plan = self.role_plan(base, head)
        args = self.review_args(plan)
        cli = Path(__file__).resolve().parents[1] / "core.py"
        command = [sys.executable, "-B", str(cli), "audit", "--repo", str(self.root),
                   "--base-ref", base, "--ref", head, "--allow-path", "fixture_test.py",
                   "--unit-test", "fixture_test.Test", "--expected-tests", "1"]
        required = ["--require-test", "fixture_test.Test.test_ok"]
        substituted = self.review_args(dict(plan, goal="changed"))
        for extra in (args, required + args[:2], required + args[2:], required + args + args,
                      required + args[:-1] + ["0" * 64], required + substituted[:-1] + [args[-1]]):
            result = subprocess.run(command + extra, capture_output=True, text=True)
            self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
            self.assertFalse((self.root / "imported").exists())

    def test_role_review_cannot_promote_incomplete_or_failing_runs(self):
        base = self.commit("class Test(unittest.TestCase): pass\n")
        test = "fixture_test.Test.test_ok"
        for body, expected, code in [("    def test_other(self): pass", "NOT_RUN", 1),
                                     ("    def test_ok(self): self.fail()", "FAIL", 1),
                                     ("    def test_ok(self): self.skipTest('skip')", "SKIP", 1),
                                     ("    def test_ok(self): import os; os._exit(0)", "UNVERIFIED", 2)]:
            head = self.commit("class Test(unittest.TestCase):\n" + body + "\n")
            with self.subTest(body=body):
                result = self.audit(base, head, 1, "--require-test", test,
                                    *self.review_args(self.role_plan(base, head)), code=code)
                review = result["role_review"]
                self.assertEqual((review["status"], result["completion"]), ("BLOCKED", "NOT_RUN"))
                self.assertEqual(review["findings"][0]["proof"], {test: expected})

    def test_goal_loop_requires_its_own_current_role_receipt(self):
        from Agent_Harness.orchestration import orchestrate
        from Tools.Tests.test_orchestration import goal, prepare, change, answer

        name = "fixture_test.Test.test_no_bar"
        base = self.commit("class Test(unittest.TestCase): pass\n")
        head = self.commit("class Test(unittest.TestCase):\n"
                           "    def test_no_bar(self): self.assertNotIn('bar', ('title', 'rows'))\n")
        request = goal()
        request["brief"].update(base=base, scope=["fixture_test.py"], metrics={},
                                no_metrics="Check layout inventory only",
                                checks={name: dict(kind="unit", role="design",
                                                   expect="No bar in layout", preserve=True)})
        prepare(request)
        task = change(request, head)
        plan = task["context"]["unit_plan"]
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "plan.json"
            path.write_bytes(plan["json"].encode("ascii"))
            receipt = self.audit(base, head, 1, "--require-test", name, "--role-review", str(path),
                                 "--role-review-sha256", plan["sha256"])
        answer(request, task, candidate=head, checks={}, metrics={}, audit=receipt)
        self.assertEqual(orchestrate(request)["status"], "REVIEWED")
        receipt["role_review"]["sha256"] = "0" * 64
        with self.assertRaises(ValueError):
            orchestrate(request)
        receipt["role_review"]["sha256"] = plan["sha256"]
        receipt["role_review"]["findings"][-1]["proof"][name] = "FAIL"
        with self.assertRaises(ValueError):
            orchestrate(request)
