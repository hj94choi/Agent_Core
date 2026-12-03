import io
import json
import unittest
from dataclasses import replace
from datetime import datetime
from uuid import uuid4

from harness.policy import (Approval, AuthorityIdentity, Decision, GrantObservation,
                            Request, Scope, StandingGrant, evaluate, safe_path)
from harness.trace import record


class PolicyTests(unittest.TestCase):
    def setUp(self):
        self.scope = Scope(uuid4().hex, "Example", "a" * 40, ("README.md", "src/main.py"))
        self.req = Request(self.scope.task_id, self.scope.target, self.scope.source_sha, "inspect_metadata", ("README.md",))

    def test_metadata_only(self):
        self.assertEqual(evaluate(self.scope, self.req), Decision(True, "METADATA_ONLY", self.req))

    def test_unknown_action(self):
        for action in ("shell", "read_file", "codex", None, []):
            self.assertEqual(evaluate(self.scope, replace(self.req, action=action)).reason, "UNKNOWN_ACTION")

    def test_excluded_targets(self):
        for target in ("RESTRICTED_PROJECT", "RestrictedProject", "Private_Context", "RESTRICTED"):
            self.assertEqual(evaluate(replace(self.scope, target=target), replace(self.req, target=target)).reason, "EXCLUDED_TARGET")

    def test_versioned_excluded_targets(self):
        for target in ("RestrictedProject_v1_2_3_Archive", "RESTRICTED-PROJECT-backup", "Private_Context_Copy"):
            with self.subTest(target=target):
                scope = replace(self.scope, target=target)
                req = replace(self.req, target=target)
                self.assertEqual(evaluate(scope, req).reason, "EXCLUDED_TARGET")

    def test_nested_excluded_paths(self):
        for path in ("archive/RestrictedProject_v1.2.3_Archive/app.py", "src/RESTRICTED_PROJECT/data.py", "archive/Private_Context_Copy/PROFILE.md", "RESTRICTED/data.txt"):
            with self.subTest(path=path):
                self.assertFalse(safe_path(path))
                scope = replace(self.scope, paths=(path,))
                self.assertEqual(evaluate(scope, replace(self.req, paths=(path,))).reason, "UNSAFE_PATH")
        self.assertTrue(safe_path("src/Example_App_v1.2.3/app.py"))

    def test_scope_and_baseline(self):
        for req, reason in ((replace(self.req, target="Other"), "OUT_OF_SCOPE"), (replace(self.req, task_id="other"), "OUT_OF_SCOPE"), (replace(self.req, source_sha="b" * 40), "STALE_SOURCE"), (replace(self.req, source_sha=""), "MISSING_EVIDENCE"), (replace(self.req, paths=("other.py",)), "OUT_OF_SCOPE")):
            self.assertEqual(evaluate(self.scope, req).reason, reason)

    def test_unsafe_paths(self):
        for path in ("../x", "a/../x", "/x", "C:/x", "a\\x", "a//x", ".git/config", ".env", "config.json", "logs/a.txt", "src/api_key.py", "NUL.txt", "src/a.", "x:stream", "a.pem", "a/", "a/ file"):
            with self.subTest(path=path):
                self.assertFalse(safe_path(path))
                self.assertEqual(evaluate(self.scope, replace(self.req, paths=(path,))).reason, "UNSAFE_PATH")

    def test_empty_scope_or_request(self):
        self.assertFalse(evaluate(replace(self.scope, paths=()), self.req).allowed)
        self.assertFalse(evaluate(self.scope, replace(self.req, paths=())).allowed)

    def test_compound_exclusion_names(self):
        for path in ("node_modules/example/index.js", "src/Node_Modules/example.py", "id_rsa", "id_ed25519.pub"):
            with self.subTest(path=path):
                self.assertFalse(safe_path(path))
        self.assertTrue(safe_path("src/node_helpers.py"))

    def test_mutations_never_enabled(self):
        for action in ("edit", "merge", "delete"):
            req = replace(self.req, action=action, change_sha="b" * 40)
            self.assertEqual(evaluate(self.scope, req).reason, "APPROVAL_REQUIRED")
            self.assertEqual(evaluate(self.scope, req, Approval(req)).reason, "MUTATION_DISABLED")
            self.assertEqual(evaluate(self.scope, req, Approval(replace(req, change_sha="c" * 40))).reason, "STALE_APPROVAL")
            self.assertEqual(evaluate(self.scope, replace(req, change_sha=None)).reason, "MISSING_EVIDENCE")
            self.assertEqual(evaluate(self.scope, req, Approval(replace(req, paths=("src/main.py",)))).reason, "STALE_APPROVAL")


class StandingGrantTests(unittest.TestCase):
    def setUp(self):
        self.scope = Scope(uuid4().hex, "Example", "a" * 40, ("README.md", "src/main.py"))
        self.req = Request(self.scope.task_id, self.scope.target, self.scope.source_sha,
                           "edit", ("README.md",), "b" * 40)
        self.identity = AuthorityIdentity("c" * 40, "d" * 40, "e" * 40, "fixture-host")
        self.grant = StandingGrant(self.identity, self.scope.target, ("edit", "merge"),
                                   ("README.md",), True)
        self.current = GrantObservation(self.identity, self.req, True)

    def decision(self, grant=None, observed=None, request=None):
        return evaluate(self.scope, self.req if request is None else request,
                        standing=self.grant if grant is None else grant,
                        observed=self.current if observed is None else observed)

    def test_matching_grant_cannot_dispatch(self):
        for action in ("edit", "merge"):
            req = replace(self.req, action=action)
            result = self.decision(request=req, observed=replace(self.current, request=req))
            self.assertEqual(result, Decision(False, "MUTATION_DISABLED"))

    def test_missing_current_observation_and_conflicting_approval(self):
        self.assertEqual(evaluate(self.scope, self.req, standing=self.grant).reason, "MISSING_EVIDENCE")
        self.assertEqual(evaluate(self.scope, self.req, observed=self.current).reason, "INVALID_INPUT")
        self.assertEqual(evaluate(self.scope, self.req, Approval(self.req), standing=self.grant,
                                  observed=self.current).reason, "INVALID_INPUT")
        read = replace(self.req, action="inspect_metadata", change_sha=None)
        self.assertEqual(evaluate(self.scope, read, standing=self.grant, observed=self.current).reason,
                         "INVALID_INPUT")

    def test_current_authority_revision_or_host_changed(self):
        for field, value in (("grant_sha", "f" * 40), ("policy_sha", "f" * 40),
                             ("standards_sha", "f" * 40), ("host_id", "other-host")):
            with self.subTest(field=field):
                current = replace(self.current, identity=replace(self.identity, **{field: value}))
                self.assertEqual(self.decision(observed=current).reason, "STALE_GRANT")

    def test_revoked_or_reserved_operation_blocks(self):
        self.assertEqual(self.decision(grant=replace(self.grant, active=False)).reason, "APPROVAL_REQUIRED")
        self.assertEqual(self.decision(observed=replace(self.current, routine=False)).reason, "APPROVAL_REQUIRED")
        req = replace(self.req, action="delete")
        self.assertEqual(self.decision(request=req, observed=replace(self.current, request=req)).reason,
                         "APPROVAL_REQUIRED")

    def test_observation_bound_to_exact_request(self):
        for patch in (dict(task_id="other"), dict(target="Other"), dict(source_sha="f" * 40),
                      dict(change_sha="f" * 40), dict(action="merge"), dict(paths=("src/main.py",))):
            with self.subTest(patch=patch):
                current = replace(self.current, request=replace(self.req, **patch))
                self.assertEqual(self.decision(observed=current).reason, "STALE_APPROVAL")

    def test_grant_cannot_expand_task_or_grant_scope(self):
        for grant in (replace(self.grant, target="Other"), replace(self.grant, actions=("merge",)),
                      replace(self.grant, paths=("src/main.py",))):
            self.assertEqual(self.decision(grant=grant).reason, "OUT_OF_SCOPE")
        req = replace(self.req, paths=("other.py",))
        grant = replace(self.grant, paths=("other.py",))
        self.assertEqual(self.decision(grant=grant, request=req, observed=replace(self.current, request=req)).reason,
                         "OUT_OF_SCOPE")

    def test_malformed_grants_and_observations_fail_closed(self):
        for grant in (replace(self.grant, active=1), replace(self.grant, actions=([],)),
                      replace(self.grant, actions=("edit", "edit")), replace(self.grant, actions=("delete",)),
                      replace(self.grant, paths=("README.md", "README.md")), replace(self.grant, paths=("../x",)),
                      replace(self.grant, target="RestrictedProject_v1_2_3_Archive"),
                      replace(self.grant, identity=replace(self.identity, grant_sha=""))):
            with self.subTest(grant=grant):
                self.assertEqual(self.decision(grant=grant).reason, "INVALID_GRANT")
        for current in (replace(self.current, routine=1), replace(self.current, identity=replace(self.identity, policy_sha="")),
                        replace(self.current, request=None)):
            self.assertEqual(self.decision(observed=current).reason, "INVALID_GRANT")

    def test_grant_denials_are_traceable_without_raw_authority(self):
        for decision in (self.decision(observed=replace(self.current, identity=replace(self.identity, grant_sha="f" * 40))),
                         self.decision(grant=replace(self.grant, active=1)), self.decision()):
            stream = io.StringIO()
            event = record(stream, task_id=self.req.task_id, trigger="regression_test", action=self.req.action,
                           decision=decision)
            self.assertEqual(event["outcome"], "DENY")
            self.assertEqual(event["reason_code"], decision.reason)
            self.assertNotIn(self.identity.grant_sha, stream.getvalue())
            self.assertNotIn("README.md", stream.getvalue())


class TraceTests(unittest.TestCase):
    def setUp(self):
        self.stream = io.StringIO()
        req = Request(uuid4().hex, "Example", "a" * 40, "inspect_metadata", ("README.md",))
        self.args = dict(task_id=req.task_id, trigger="regression_test", action=req.action, decision=Decision(True, "METADATA_ONLY", req), request=req)

    def test_jsonl_and_missing_identity(self):
        a = record(self.stream, **self.args)
        b = record(self.stream, **self.args)
        self.assertEqual([json.loads(line) for line in self.stream.getvalue().splitlines()], [a, b])
        self.assertNotEqual(a["event_id"], b["event_id"])
        self.assertIsNotNone(datetime.fromisoformat(a["timestamp"]).tzinfo)
        self.assertIsNone(a["policy_sha"])
        self.assertEqual(a["outcome"], "ALLOW_METADATA")

    def test_unknown_action_not_logged_verbatim(self):
        event = record(self.stream, **dict(self.args, action="private payload", decision=Decision(False, "UNKNOWN_ACTION")))
        self.assertEqual(event["action"], "unknown")
        self.assertNotIn("private payload", self.stream.getvalue())
        self.assertEqual(event["outcome"], "DENY")

    def test_reject_inconsistent_or_unstructured(self):
        for kwargs in (dict(trigger="secret"), dict(task_id="private"), dict(decision=Decision(True, "UNSAFE_PATH")), dict(decision=Decision(False, "secret")), dict(policy_version="0.5.1"), dict(policy_version="secret", policy_sha="a" * 40)):
            with self.assertRaises(ValueError):
                record(self.stream, **dict(self.args, **kwargs))
        self.assertEqual(self.stream.getvalue(), "")

    def test_verified_identity_is_caller_supplied(self):
        event = record(self.stream, **self.args, policy_version="0.5.1", policy_sha="a" * 40)
        self.assertEqual(event["policy_sha"], "a" * 40)

    def test_allowed_event_requires_metadata_action(self):
        for action in ("edit", "merge", "delete", "unknown"):
            with self.subTest(action=action), self.assertRaises(ValueError):
                record(self.stream, **dict(self.args, action=action))
        self.assertEqual(self.stream.getvalue(), "")

    def test_allow_event_must_match_request(self):
        req = self.args['request']
        for patch in (dict(task_id=uuid4().hex), dict(request=replace(req, paths=("other.py",))),
                      dict(request=replace(req, target="Other")), dict(request=replace(req, source_sha="b" * 40)),
                      dict(decision=Decision(True, "METADATA_ONLY")), dict(request=None)):
            with self.assertRaises(ValueError):
                record(self.stream, **dict(self.args, **patch))
        self.assertEqual(self.stream.getvalue(), "")

    def test_trace_failure_propagates(self):
        self.stream.close()
        with self.assertRaises(ValueError):
            record(self.stream, **self.args)


class MergePreflightTests(unittest.TestCase):
    def setUp(self):
        from harness.validation import merge_requirements
        self.scope = Scope(uuid4().hex, 'Example', 'a' * 40, ('README.md', 'src/main.py'))
        self.req = Request(self.scope.task_id, self.scope.target, self.scope.source_sha,
                           'merge', ('README.md',), 'b' * 40)
        self.authority = AuthorityIdentity('c' * 40, 'd' * 40, 'e' * 40, 'fixture-host')
        self.grant = StandingGrant(self.authority, self.scope.target, ('merge',), self.scope.paths, True)
        self.observed = GrantObservation(self.authority, self.req, True)
        self.refs = {stage: 'observed:' + stage for stage in
                     ('authority', 'remote-refs', 'scope', 'repository-controls', 'recovery',
                      'mandatory-regression', 'mandatory-review')}
        standards, required = merge_requirements(self.req, self.authority, 'attempt-1', self.refs)
        self.report = dict(schema_version=1, repository=self.req.target,
                           snapshot={'id': self.req.change_sha, 'dirty': False}, standards=standards,
                           results=[dict(check_id=key[0], subject=key[1], evidence=list(refs),
                                         status='PASS', applicability='APPLICABLE', requirement='REQUIRED',
                                         reason_code='OBSERVED', message='fixture', exception_ref=None)
                                    for key, refs in required.items()])

    def assess(self, **changes):
        from harness.validation import assess_merge_preflight
        args = dict(scope=self.scope, request=self.req, standing=self.grant, observed=self.observed,
                    attempt_id='attempt-1', planned_refs=self.refs, report=self.report)
        args.update(changes)
        return assess_merge_preflight(**args)

    def test_matching_evidence_cannot_dispatch(self):
        gate = self.assess()
        self.assertEqual((gate.status, gate.reason), ('BLOCKED', 'MERGE_EVIDENCE_MATCHES_MUTATION_DISABLED'))
        self.assertEqual(len(gate.evidence), len(self.refs))
        self.assertIsNone(gate.request)

    def test_each_required_check_is_mandatory(self):
        import copy
        for index in range(len(self.report['results'])):
            for status in ('FAIL', 'NOT_RUN', 'UNVERIFIED', 'INFRA_ERROR', 'CONFIG_ERROR'):
                with self.subTest(index=index, status=status):
                    report = copy.deepcopy(self.report)
                    report['results'][index]['status'] = status
                    self.assertEqual(self.assess(report=report).reason, 'REQUIRED_CHECK_NOT_PASS')
            report = copy.deepcopy(self.report)
            report['results'].pop(index)
            self.assertEqual(self.assess(report=report).reason, 'REQUIRED_CHECK_NOT_PASS')

    def test_missing_or_revoked_authority_blocks_before_evidence(self):
        for changes, reason in ((dict(observed=None), 'MISSING_EVIDENCE'),
                                (dict(standing=None, observed=None), 'APPROVAL_REQUIRED'),
                                (dict(standing=replace(self.grant, active=False)), 'APPROVAL_REQUIRED'),
                                (dict(observed=replace(self.observed, routine=False)), 'APPROVAL_REQUIRED'),
                                (dict(observed=replace(self.observed, identity=replace(self.authority, grant_sha='f'*40))), 'STALE_GRANT')):
            self.assertEqual(self.assess(**changes).reason, reason)

    def test_exact_task_candidate_base_host_paths_attempt_and_standards(self):
        for field, value in (('task_id', 'other'), ('source_sha', 'f'*40), ('change_sha', 'f'*40),
                             ('paths', ('src/main.py',))):
            req = replace(self.req, **{field: value})
            scope = replace(self.scope, task_id=req.task_id, source_sha=req.source_sha)
            self.assertNotEqual(self.assess(request=req, scope=scope, observed=replace(self.observed, request=req)).reason,
                                'MERGE_EVIDENCE_MATCHES_MUTATION_DISABLED')
        for field, value in (('host_id', 'other-host'), ('policy_sha', 'f'*40),
                             ('standards_sha', 'f'*40), ('grant_sha', 'f'*40)):
            identity = replace(self.authority, **{field: value})
            self.assertNotEqual(self.assess(standing=replace(self.grant, identity=identity),
                                            observed=replace(self.observed, identity=identity)).reason,
                                'MERGE_EVIDENCE_MATCHES_MUTATION_DISABLED')
        self.assertNotEqual(self.assess(attempt_id='attempt-2').reason, 'MERGE_EVIDENCE_MATCHES_MUTATION_DISABLED')
        self.assertEqual(self.assess(report=dict(self.report, snapshot={'id': self.req.change_sha, 'dirty': True})).reason,
                         'IDENTITY_MISMATCH')

    def test_invalid_plan_rejects_missing_fixed_or_all_mandatory_checks(self):
        for refs in ({k: v for k, v in self.refs.items() if k != 'recovery'},
                     {k: v for k, v in self.refs.items() if not k.startswith('mandatory-')},
                     dict(self.refs, unknown='observed:unknown'),
                     dict(self.refs, **{'mandatory-regression': self.refs['authority']}),
                     dict(self.refs, **{'mandatory-regression': ' '})):
            self.assertEqual(self.assess(planned_refs=refs).reason, 'INVALID_MERGE_PLAN')
        req = replace(self.req, change_sha=self.req.source_sha)
        self.assertEqual(self.assess(request=req, observed=replace(self.observed, request=req)).reason, 'INVALID_MERGE_PLAN')

    def test_extra_duplicate_or_substituted_evidence_blocks(self):
        import copy
        report = copy.deepcopy(self.report)
        report['results'][0]['evidence'].append('unplanned')
        self.assertEqual(self.assess(report=report).reason, 'MERGE_EVIDENCE_MISMATCH')
        report = copy.deepcopy(self.report)
        row = dict(report['results'][0], subject='extra', requirement='ADVISORY')
        report['results'].append(row)
        self.assertEqual(self.assess(report=report).reason, 'MERGE_EVIDENCE_MISMATCH')
        report = copy.deepcopy(self.report)
        report['results'][0]['evidence'] = report['results'][1]['evidence'][:]
        self.assertEqual(self.assess(report=report).reason, 'EVIDENCE_MISMATCH')
        report = copy.deepcopy(self.report)
        report['results'].append(report['results'][0])
        self.assertEqual(self.assess(report=report).reason, 'DUPLICATE_RESULT')

if __name__ == "__main__":
    unittest.main()
