import unittest
from dataclasses import replace
from context_plan import Profile, discover


class PortableContextTests(unittest.TestCase):
    def setUp(self):
        self.profile = Profile(('Core', 'Specification/SPECIFICATION.md'), 'Core', 'Standards',
                               (('Demo', ('AGENTS.md', 'docs/README.md')),),
                               ('PersonalProfile', 'PROFILE.md'))
        self.scope = (self.profile.canonical, ('Core', 'Standards/README.md'),
                      ('Core', 'Standards/DEVELOPMENT.md'), ('Core', 'Standards/UI_STANDARD.md'),
                      ('Demo', 'AGENTS.md'), ('Demo', 'docs/README.md'), self.profile.private_context)

    def test_combined_repository_and_custom_project_paths(self):
        rows = discover(self.profile, 'ui', target='Demo', allowed_sources=self.scope)
        self.assertEqual(tuple((x.repository, x.path) for x in rows), self.scope[:-1])

    def test_separate_repositories(self):
        profile = replace(self.profile, canonical=('Rules', 'SPECIFICATION.md'),
                          standards_repo='Standards', standards_prefix='')
        scope = (profile.canonical, ('Standards', 'README.md'), ('Standards', 'DEVELOPMENT.md'),
                 ('Demo', 'AGENTS.md'), ('Demo', 'docs/README.md'))
        self.assertEqual(tuple((x.repository, x.path) for x in discover(profile, 'code', target='Demo', allowed_sources=scope)), scope)

    def test_explain_minimal(self):
        self.assertEqual(len(discover(self.profile, 'explain', allowed_sources=self.scope)), 1)

    def test_audit_without_project_uses_only_allowed_canonical_source(self):
        rows = discover(self.profile, 'audit', allowed_sources=self.scope)
        self.assertEqual(tuple((x.repository, x.path) for x in rows), (self.profile.canonical,))
        with self.assertRaisesRegex(ValueError, 'required source outside file scope'):
            discover(self.profile, 'audit', allowed_sources=self.scope[1:])
        with self.assertRaisesRegex(ValueError, 'required source outside file scope'):
            discover(self.profile, 'audit', allowed_sources=(self.profile.canonical,), user_context=True)

    def test_project_audit_still_requires_exact_project_documents(self):
        scope = (self.profile.canonical, ('Core', 'Standards/README.md'),
                 ('Core', 'Standards/REPOSITORY_GOVERNANCE.md'), ('Core', 'Standards/INSPECTION_CONTRACT.md'),
                 ('Demo', 'AGENTS.md'), ('Demo', 'docs/README.md'))
        rows = discover(self.profile, 'audit', target='Demo', allowed_sources=scope)
        self.assertEqual(tuple((x.repository, x.path) for x in rows), scope)
        with self.assertRaisesRegex(ValueError, 'required source outside file scope'):
            discover(self.profile, 'audit', target='Demo', allowed_sources=scope[:3]+scope[4:])
        with self.assertRaisesRegex(ValueError, 'unapproved project'):
            discover(self.profile, 'audit', target='Unknown', allowed_sources=scope)

    def test_private_context_opt_in_and_scope(self):
        rows = discover(self.profile, 'explain', allowed_sources=self.scope, user_context=True)
        self.assertEqual(rows[-1].reason, 'relevant_approved_context')
        with self.assertRaises(ValueError):
            discover(self.profile, 'explain', allowed_sources=self.scope[:-1], user_context=True)
        with self.assertRaises(ValueError):
            discover(replace(self.profile, private_context=None), 'explain', allowed_sources=self.scope, user_context=True)

    def test_missing_required_source_blocks(self):
        for pair in self.scope[:-1]:
            with self.subTest(pair=pair), self.assertRaises(ValueError):
                discover(self.profile, 'ui', target='Demo', allowed_sources=tuple(x for x in self.scope if x != pair))

    def test_unapproved_targets_block(self):
        for target in ('Unknown', 'PersonalProfile', '../Demo', None):
            with self.subTest(target=target), self.assertRaises(ValueError):
                discover(self.profile, 'code', target=target, allowed_sources=self.scope)

    def test_unsafe_bindings_block(self):
        for path in ('../README.md', 'C:/README.md', 'secrets.txt', 'a/.git/config'):
            with self.subTest(path=path), self.assertRaises(ValueError):
                discover(replace(self.profile, canonical=('Core', path)), 'explain', allowed_sources=self.scope)

    def test_private_alias_conflict_blocks(self):
        for alias in ('Demo', 'demo', 'Core', 'core'):
            with self.subTest(alias=alias), self.assertRaises(ValueError):
                discover(replace(self.profile, private_context=(alias, 'PROFILE.md')), 'explain', allowed_sources=self.scope)

    def test_case_ambiguous_aliases_and_scope_block(self):
        with self.assertRaises(ValueError):
            discover(replace(self.profile, standards_repo='core'), 'explain', allowed_sources=self.scope)
        with self.assertRaises(ValueError):
            discover(self.profile, 'explain', allowed_sources=self.scope + (('core', 'Specification/SPECIFICATION.md'),))

    def test_invalid_request_blocks(self):
        for kind in ('unknown', None, []):
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                discover(self.profile, kind, allowed_sources=self.scope)
        with self.assertRaises(ValueError):
            discover(self.profile, 'explain', allowed_sources=self.scope, user_context='yes')
        with self.assertRaises(ValueError):
            discover(self.profile, 'explain', allowed_sources=None)

    def test_duplicate_source_is_selected_once(self):
        profile = replace(self.profile, projects=(('Core', ('Standards/README.md',)),))
        scope = self.scope[:3]
        rows = discover(profile, 'code', target='Core', allowed_sources=scope)
        self.assertEqual(tuple((x.repository, x.path) for x in rows), scope)

    def test_lexical_policy_remains_effective(self):
        profile = replace(self.profile, projects=(('RestrictedProject', ('README.md',)),))
        scope = self.scope + (('RestrictedProject', 'README.md'),)
        # The projected policy uses synthetic exclusions; operational policy is unchanged.
        from harness.policy import safe_target
        if safe_target('RestrictedProject'):
            self.assertTrue(discover(profile, 'code', target='RestrictedProject', allowed_sources=scope))
        else:
            with self.assertRaises(ValueError):
                discover(profile, 'code', target='RestrictedProject', allowed_sources=scope)
        with self.assertRaises(ValueError):
            discover(replace(self.profile, projects=(('-Demo', ('README.md',)),)), 'explain', allowed_sources=self.scope)

    def test_explicit_context_hooks_reuse_exact_scope(self):
        from context_plan import dispatch
        expected = discover(self.profile, 'ui', target='Demo', allowed_sources=self.scope)
        for event in ('PreTask', 'OnContextGap'):
            result = dispatch(event, self.profile, 'ui', target='Demo', allowed_sources=self.scope)
            self.assertEqual((result.event, result.sources), (event, expected))
            with self.assertRaisesRegex(ValueError, 'required source outside file scope'):
                dispatch(event, self.profile, 'ui', target='Demo', allowed_sources=self.scope[1:])
        with self.assertRaisesRegex(ValueError, 'unsupported hook'):
            dispatch('PreExecute', self.profile, 'ui', target='Demo', allowed_sources=self.scope)
