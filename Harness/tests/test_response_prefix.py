import hashlib
import unittest
from harness.response_prefix import render_prefix, check_response_identity


class ResponsePrefixTests(unittest.TestCase):
    def setUp(self):
        source = "# Specification\n**Version:** 1.2.3\n"
        raw = source.encode("utf-8")
        blob = hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()
        self.data = dict(template='[ Agent_v{version} | AI: {model} | {memory} | Git: {git} | Lookup: {lookup} ] :',
                         specification_version='1.2.3', specification_commit='a'*40,
                         expected_specification_commit='a'*40, specification_blob=blob, specification_text=source,
                         model='Example-6.2', model_ref='fixture:runtime', memory='ON', git='unchanged', lookup='fresh')
        self.correct = '[ Agent_v1.2.3 | AI: Example-6.2 | ON | Git: unchanged | Lookup: fresh ] :'

    def test_render(self):
        self.assertEqual(render_prefix(self.data), self.correct)
        self.assertEqual(check_response_identity(dict(self.data, actual_prefix=self.correct))[0], 'PASS')

    def test_repeated_wrong_expected_cannot_pass(self):
        for actual in (self.correct.replace('Agent_v1.2.3', 'Agent: Example-6.2'),
                       self.correct.replace('Agent_v1.2.3', 'Agent_v1.2.2'),
                       self.correct.replace(' | AI: Example-6.2', ''),
                       self.correct.replace('Agent_v1.2.3 | AI: Example-6.2', 'Agent_vExample-6.2 | AI: 1.2.3'),
                       self.correct.replace('Example-6.2', 'Other-1.0'), ''):
            with self.subTest(actual=actual):
                self.assertEqual(check_response_identity(dict(self.data, actual_prefix=actual, expected_prefix=actual))[0], 'FAIL')

    def test_missing_or_stale_canonical_evidence(self):
        for patch in (dict(specification_commit='c'*40), dict(specification_blob=None),
                      dict(specification_version='Example-6.2'), dict(specification_version=None),
                      dict(expected_specification_commit=None)):
            self.assertEqual(check_response_identity(dict(self.data, actual_prefix=self.correct, **patch))[0], 'UNVERIFIED')

    def test_version_must_match_pinned_specification_bytes(self):
        for lookup in ('Live', 'Cached', 'Stale'):
            data = self.compact(lookup=lookup, specification_version='9.9.9')
            actual = '[ Agent_v9.9.9 | AI: Example-6.2 | ' + lookup + ' ]'
            with self.subTest(lookup=lookup):
                self.assertEqual(check_response_identity(dict(data, actual_prefix=actual))[0], 'UNVERIFIED')
        for source in (None, '', self.data['specification_text'] + 'changed', '**Version:** 1.2.3\n'*2):
            self.assertEqual(check_response_identity(dict(self.data, specification_text=source,
                                                          actual_prefix=self.correct))[0], 'UNVERIFIED')

    def test_unknown_model_is_not_guessed(self):
        unknown = dict(self.data, model=None, model_ref=None)
        self.assertEqual(render_prefix(unknown), self.correct.replace('Example-6.2', 'UNKNOWN'))
        self.assertEqual(check_response_identity(dict(unknown, actual_prefix=self.correct))[0], 'FAIL')
        self.assertEqual(check_response_identity(dict(self.data, model_ref=None, actual_prefix=self.correct))[0], 'UNVERIFIED')

    def test_invalid_templates_or_fields(self):
        for patch in (dict(template='{model} {version} {memory} {git} {lookup}'),
                      dict(template='{version} {model.__class__} {memory} {git} {lookup}'),
                      dict(template='{version} {model:10000} {memory} {git} {lookup}'),
                      dict(template='{version} {model} {memory} {git} {lookup} {model}'),
                      dict(template='{'), dict(model='a | injected'), dict(git='a\nnew line')):
            with self.subTest(patch=patch):
                self.assertEqual(check_response_identity(dict(self.data, actual_prefix=self.correct, **patch))[0], 'UNVERIFIED')


    def compact(self, **patch):
        data = dict(self.data, compact=True, template='[ Agent_v{version} | AI: {model} | {lookup} ]',
                    lookup='Cached', git='Unchanged', memory='MEMORY_ON')
        return dict(data, **patch)

    def test_compact_omits_normal_fields(self):
        data = self.compact()
        prefix = '[ Agent_v1.2.3 | AI: Example-6.2 | Cached ]'
        self.assertEqual(render_prefix(data), prefix)
        self.assertEqual(check_response_identity(dict(data, actual_prefix=prefix))[0], 'PASS')
        self.assertEqual(check_response_identity(dict(data, actual_prefix=self.correct))[0], 'FAIL')

    def test_compact_requires_exception_fields(self):
        template = '[ Agent_v{version} | AI: {model} | {lookup} | Git: {git} | {memory} ]'
        data = self.compact(git='Updated', memory='MEMORY_OFF', template=template)
        self.assertEqual(render_prefix(data), '[ Agent_v1.2.3 | AI: Example-6.2 | Cached | Git: Updated | MEMORY_OFF ]')
        for patch in (dict(git='Blocked'), dict(memory='MEMORY_UNKNOWN'), dict(git='Unknown')):
            self.assertEqual(check_response_identity(dict(self.compact(**patch), actual_prefix=''))[0], 'UNVERIFIED')
        self.assertEqual(check_response_identity(dict(self.compact(template=template), actual_prefix=''))[0], 'UNVERIFIED')

    def test_compact_freshness_and_unknown(self):
        data = self.compact(lookup='Stale', expected_specification_commit='c'*40)
        self.assertIn('Stale', render_prefix(data))
        for lookup in ('Live', 'Cached'):
            self.assertEqual(check_response_identity(dict(data, lookup=lookup, actual_prefix=''))[0], 'UNVERIFIED')
        unknown = self.compact(lookup='Unknown', specification_version=None, specification_commit=None,
                               specification_blob=None, specification_text=None, expected_specification_commit=None, model=None)
        self.assertEqual(render_prefix(unknown), '[ Agent_vUNKNOWN | AI: UNKNOWN | Unknown ]')
        self.assertEqual(check_response_identity(dict(unknown, specification_version='1.2.3', actual_prefix=''))[0], 'UNVERIFIED')
        self.assertEqual(check_response_identity(dict(self.compact(lookup='Live', expected_specification_commit=None), actual_prefix=''))[0], 'UNVERIFIED')

    def test_compact_rejects_invalid_status_and_template(self):
        for patch in (dict(compact='yes'), dict(memory='ON'), dict(git='changed'), dict(lookup='fresh'),
                      dict(template='{version} {lookup} {model}')):
            self.assertEqual(check_response_identity(dict(self.compact(**patch), actual_prefix=''))[0], 'UNVERIFIED')


if __name__ == '__main__':
    unittest.main()
