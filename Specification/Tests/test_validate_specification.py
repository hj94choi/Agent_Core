"""Regression tests for the Agent Operations Specification integrity validator."""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "Tools"))
from validate_specification import inspect, parse_retired_ids, retired_ids, validate  # noqa: E402

BASE = """# Agent Operations Specification
**Version:** 1.0.0

## Contents

1. [Canonical (CAN)](#1-canonical-can)
2. [Governance (GOV)](#2-governance-gov)

## 1. Canonical [CAN]

### CAN-010 — Canonical source

Canonical baseline.

### CAN-020 — References

References CAN-010.

## 2. Governance [GOV]

### GOV-010 — Scope

Confirm scope.
"""

LEGACY_BASE = """Agent Operations Specification
VERSION=1.0.0

## 1. Canonical [CAN]
CAN-010 Canonical baseline.
CAN-020 References CAN-010.

## 2. Governance [GOV]
GOV-010 Confirm scope.
"""


class ValidateSpecificationTests(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(validate(BASE, set()), [])

    def test_duplicate_id(self):
        data = BASE.replace("### CAN-020 — References", "### CAN-010 — References")
        self.assertTrue(any("duplicate ID" in error for error in validate(data, set())))

    def test_wrong_section(self):
        data = BASE.replace("### GOV-010 — Scope", "### COD-010 — Scope")
        self.assertTrue(any("wrong section" in error for error in validate(data, set())))

    def test_rule_and_retirement_ids_use_ascii_digits(self):
        lookalike = "GOV-01\uff10"
        self.assertTrue(any("invalid rule heading" in error
                            for error in validate(BASE.replace("GOV-010", lookalike), set())))
        with self.assertRaisesRegex(ValueError, "invalid retired ID"):
            parse_retired_ids("RETIRED_ID=" + lookalike)

    def test_unresolved_reference(self):
        data = BASE.replace("References CAN-010", "References COD-999")
        self.assertTrue(any("unresolved reference" in error for error in validate(data, set())))

    def test_no_version_bump(self):
        data = BASE.replace("Confirm scope.", "Verify scope.")
        self.assertTrue(any("changed specification requires a higher VERSION" in error for error in validate(data, set(), BASE)))

    def test_version_bump(self):
        data = BASE.replace("**Version:** 1.0.0", "**Version:** 1.0.1")
        self.assertEqual(validate(data, set(), BASE), [])

    def test_unrecorded_removal(self):
        data = BASE.replace("**Version:** 1.0.0", "**Version:** 1.0.1").replace(
            "### CAN-020 — References\n\nReferences CAN-010.\n\n", ""
        )
        self.assertTrue(any("unrecorded removed ID" in e for e in validate(data, set(), BASE)))
        self.assertEqual(validate(data, {"CAN-020"}, BASE), [])

    def test_no_retired_id_reuse(self):
        self.assertTrue(any("retired ID reused" in e for e in validate(BASE, {"CAN-020"})))

    def test_legacy_title_rejected_for_current_source(self):
        legacy = LEGACY_BASE.replace("Agent Operations Specification", "OE Protocol", 1)
        self.assertTrue(any("invalid title" in e for e in inspect(legacy)[2]))

    def test_legacy_title_rejected_as_baseline(self):
        legacy = LEGACY_BASE.replace("Agent Operations Specification", "OE Protocol", 1)
        self.assertTrue(any("baseline invalid" in e for e in validate(BASE, set(), legacy)))

    def test_legacy_flat_layout_is_valid_only_as_baseline(self):
        version, records, issues = inspect(LEGACY_BASE)
        self.assertTrue(any("legacy one-line" in e for e in issues))
        self.assertEqual(version, (1, 0, 0))
        self.assertEqual(len(records), 3)
        self.assertEqual(inspect(LEGACY_BASE, allow_legacy=True)[2], [])
        newer = BASE.replace("**Version:** 1.0.0", "**Version:** 1.0.1")
        self.assertEqual(validate(newer, set(), LEGACY_BASE), [])

    def test_markdown_rule_heading_required(self):
        malformed = BASE.replace("### CAN-020 — References", "#### CAN-020 — References")
        self.assertTrue(any("invalid rule heading" in e for e in validate(malformed, set())))

    def test_markdown_rule_requires_nonempty_body(self):
        empty = BASE.replace("References CAN-010.", "")
        self.assertTrue(any("empty CAN-020" in e for e in validate(empty, set())))

    def test_paragraphs_join_without_changing_wording(self):
        expanded = BASE.replace(
            "Canonical baseline.",
            "Canonical\n\nbaseline.",
        )
        self.assertEqual(inspect(expanded)[1]["CAN-010"], "Canonical baseline.")
        self.assertEqual(
            validate(expanded.replace("**Version:** 1.0.0", "**Version:** 1.0.1"), set(), BASE),
            [],
        )

    def test_titles_are_navigation_only(self):
        decorated = BASE.replace("### CAN-020 — References", "### CAN-020 — See COD-999")
        self.assertEqual(validate(decorated.replace("**Version:** 1.0.0", "**Version:** 1.0.1"), set(), BASE), [])

    def test_semver_header_strict(self):
        self.assertEqual(inspect(BASE)[0], (1, 0, 0))
        for invalid in ("00.1.0", "01.0.0", "0.01.0", "0.1.00", "0.1", "1.2.3-dev", "1.0.1\uff10"):
            bad = BASE.replace("**Version:** 1.0.0", f"**Version:** {invalid}")
            with self.subTest(invalid=invalid):
                self.assertTrue(any("invalid Version" in e for e in inspect(bad)[2]))
        unformatted = BASE.replace("**Version:** 1.0.0", "VERSION=1.0.0")
        self.assertTrue(any("invalid Version" in e for e in inspect(unformatted)[2]))
        self.assertEqual(inspect(unformatted, allow_legacy=True)[2], [])

    def test_only_one_version_declaration(self):
        for extra in ("**Version:** 1.1.0", "VERSION=1.1.0"):
            with self.subTest(extra=extra):
                data = BASE.replace("## Contents", extra + "\n\n## Contents")
                self.assertTrue(any("extra version declaration" in e for e in inspect(data)[2]))

    def test_legacy_markdown_baseline_comparison(self):
        old = BASE.replace("**Version:** 1.0.0", "VERSION=1.0.0")
        newer = BASE.replace("**Version:** 1.0.0", "**Version:** 1.1.0")
        self.assertEqual(validate(newer, set(), old), [])

    def test_contents_links_and_labels_must_match_sections(self):
        for bad in (
            BASE.replace("#1-canonical-can", "#1-canonical-gov"),
            BASE.replace("[Canonical (CAN)]", "[Wrong (CAN)]"),
            BASE.replace("1. [Canonical (CAN)]", "2. [Canonical (CAN)]"),
        ):
            self.assertTrue(any("Contents entry" in e for e in inspect(bad)[2]))

    def test_contents_missing_or_extra_entry_fails(self):
        missing = BASE.replace("1. [Canonical (CAN)](#1-canonical-can)\n", "")
        self.assertTrue(any("Contents entry count" in e for e in inspect(missing)[2]))
        extra = BASE.replace("2. [Governance (GOV)](#2-governance-gov)\n",
                             "2. [Governance (GOV)](#2-governance-gov)\n3. [Extra (EX)](#3-extra-ex)\n")
        self.assertTrue(any("unexpected Contents entry" in e for e in inspect(extra)[2]))

    def test_missing_or_duplicate_contents_heading_fails(self):
        missing = BASE.replace("## Contents", "## Navigation")
        self.assertTrue(any("missing Contents heading" in e for e in inspect(missing)[2]))
        duplicate = BASE.replace("## Contents", "## Contents\n## Contents")
        self.assertTrue(any("duplicate Contents heading" in e for e in inspect(duplicate)[2]))

    def test_section_numbering_and_codes_checked(self):
        skipped = BASE.replace("## 2. Governance [GOV]", "## 4. Governance [GOV]")
        self.assertTrue(any("section numbering" in e for e in inspect(skipped)[2]))
        repeated = BASE.replace("## 2. Governance [GOV]", "## 2. Governance [CAN]")
        self.assertTrue(any("duplicate section code" in e for e in inspect(repeated)[2]))
        zero = BASE.replace("## 1. Canonical [CAN]", "## 01. Canonical [CAN]")
        self.assertTrue(any("invalid section format" in e for e in inspect(zero)[2]))

    def test_version_regression_is_never_allowed(self):
        earlier = BASE.replace("**Version:** 1.0.0", "**Version:** 0.0.1")
        self.assertTrue(any("higher VERSION" in e for e in validate(earlier, set(), BASE)))

    def test_retired_id_removal_is_rejected(self):
        self.assertTrue(any(
            "removed retired ID: CAN-099" in e
            for e in validate(BASE, set(), BASE, previous_retired={"CAN-099"})
        ))

    def test_retired_id_addition_requires_version_bump(self):
        self.assertTrue(any(
            "higher VERSION" in e
            for e in validate(BASE, {"CAN-099"}, BASE, previous_retired=set())
        ))
        bumped = BASE.replace("**Version:** 1.0.0", "**Version:** 1.0.1")
        self.assertEqual(
            validate(bumped, {"CAN-099"}, BASE, previous_retired=set()), []
        )

    def test_retired_id_register_corruption_is_rejected(self):
        self.assertEqual(parse_retired_ids("# history\nRETIRED_ID=CAN-099\n"), {"CAN-099"})
        with self.assertRaisesRegex(ValueError, "invalid retired ID"):
            parse_retired_ids("RETIRED_ID=CAN-099\ninvalid\n")
        with self.assertRaisesRegex(ValueError, "duplicate retired ID"):
            parse_retired_ids("RETIRED_ID=CAN-099\nRETIRED_ID=CAN-099\n")

    def test_history_files_required(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(ValueError, "missing required ID history"):
                retired_ids(Path(directory))

    def test_crlf_rejected(self):
        self.assertTrue(any("non-LF" in e for e in validate(BASE.replace("\n", "\r\n"), set())))

    def test_no_final_newline(self):
        self.assertTrue(any("final LF" in e for e in validate(BASE.rstrip("\n"), set())))


if __name__ == "__main__":
    unittest.main()
