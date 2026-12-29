"""Exercise public app checks using only isolated local files."""

from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

from Agent_Harness.public_release import check_release
from Tools import core


class PublicReleaseTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.readme = self.root / "README.md"
        self.notes = self.root / "Release notes.md"
        self.name = "Example_Editor-v1.2.3-windows-x64.zip"
        self.zip = self.root / self.name
        self.checksum = self.root / (self.name + ".sha256")
        self.url = "https://github.com/example/Example_Editor/releases/download/v1.2.3/" + self.name
        self.links = f"**[Download ZIP]({self.url})** · [SHA-256]({self.url}.sha256)"
        self.intro = "An offline image editor for photographers."
        self.guide = "Extract the ZIP and run `Example_Setup.exe`."
        self.write(self.readme, "# Example Editor", self.intro, self.links, self.guide)
        self.write(self.notes, self.links, self.guide)
        self.inputs = dict(repo=self.root, notes=self.notes, repository="example/Example_Editor",
                           version="v1.2.3", asset=self.name, description=self.intro, purpose=["editor"])
        self.argv = ["public-release", "--repo", str(self.root), "--notes", str(self.notes),
                     "--repository", self.inputs["repository"], "--version", "v1.2.3",
                     "--asset", self.name, "--description", self.intro, "--purpose", "editor"]

    def write(self, path, *lines):
        path.write_text("\n\n".join(lines), encoding="utf-8-sig")

    def check(self, **kwargs):
        return check_release(**{**self.inputs, **kwargs})

    def fails(self, reason, **kwargs):
        report = self.check(**kwargs)
        self.assertEqual(report["status"], "FAIL")
        self.assertIn(reason, "\n".join(report["issues"]))

    def test_cli_is_opt_in_and_reports_the_artifact_scope(self):
        with redirect_stdout(io.StringIO()) as result:
            self.assertEqual(core.main(self.argv), 0)
        report = json.loads(result.getvalue())
        self.assertEqual((report["status"], report["sha256"]), ("PASS", None))
        with redirect_stdout(io.StringIO()) as result:
            self.assertEqual(core.main(self.argv + ["--artifacts", str(self.root)]), 1)
        self.assertEqual(json.loads(result.getvalue())["status"], "FAIL")
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            core.main(["verify", "--reviewed-title", "Example"])

    def test_prose_excludes_title_and_link_labels(self):
        self.write(self.readme, "# Example Editor", self.links, self.guide)
        self.fails("introduction")
        self.write(self.readme, "# Example Editor", self.intro, self.links)
        self.fails("extract and run")
        self.fails("purpose word", purpose=["the"])
        self.fails("purpose word", purpose=["editor", "app"])
        self.fails("description", description="An offline video player")

    def test_exact_brand_review_does_not_waive_purpose(self):
        self.write(self.readme, "# Orchid", self.intro, self.links, self.guide)
        self.fails("brand title")
        self.fails("differs", reviewed_title="Orchid 2")
        self.assertEqual(self.check(reviewed_title="Orchid")["status"], "PASS")
        self.fails("description", reviewed_title="Orchid", description="Orchid")
        self.write(self.readme, self.intro, self.links, self.guide)
        self.fails("# title", reviewed_title="Orchid")

    def test_localized_content_has_a_narrow_exception(self):
        local = "사진 편집기는 이미지를 편집합니다."
        guide = "압축을 풀고 설치 파일을 실행하세요."
        self.write(self.notes, self.intro, self.links, guide)
        self.fails("notes: explain how")
        self.write(self.notes, "# Example Editor", self.links, local, guide)
        self.fails("notes: lead with English", locale_exception=["readme"])
        self.assertEqual(self.check(locale_exception=["notes"])["status"], "PASS")
        self.write(self.readme, "# Example Editor", local, self.intro, self.links, guide)
        self.fails("readme: lead with English", locale_exception=["notes"])
        self.assertEqual(self.check(locale_exception=["readme", "notes"])["status"], "PASS")
        self.write(self.notes, local, guide)
        self.fails("direct Markdown link", locale_exception=["readme", "notes"])

    def test_every_purpose_word_is_checked_even_for_branded_apps(self):
        terms = ["image", "editor"]
        self.fails("brand title", purpose=terms)
        self.assertEqual(self.check(purpose=terms, reviewed_title="Example Editor")["status"], "PASS")
        self.write(self.readme, "# Example Image Editor", self.intro, self.links, self.guide)
        self.fails("description", purpose=terms, description="Example Image Editor",
                   locale_exception=["description"])
        local = "사진을 편집합니다. Example Image Editor for Windows"
        self.fails("description", description=local, locale_exception=["notes", "readme"])
        self.assertEqual(self.check(description=local, locale_exception=["description"])["status"], "PASS")
        with redirect_stdout(io.StringIO()):
            self.assertEqual(core.main(self.argv + ["--locale-exception", "description"]), 0)

    def test_unambiguous_link_labels_must_match_the_target(self):
        self.write(self.notes, self.guide, f"[File]({self.url}) [Check]({self.url}.sha256)")
        self.assertEqual(self.check()["status"], "PASS")
        swapped = f"[Download ZIP]({self.url}.sha256) [SHA-256]({self.url})"
        self.write(self.notes, self.guide, swapped)
        self.fails("notes: misleading")
        self.write(self.readme, "# Example Editor", self.intro, swapped, self.guide)
        self.fails("readme: misleading")

    def test_generic_launch_is_insufficient_and_html_examples_are_ignored(self):
        self.write(self.notes, self.intro, self.links, "Open the app.")
        self.fails("notes: explain how")
        for block in ("<pre>" + self.links + "</pre>", "<CODE class='link'>" + self.links + "</CODE>"):
            self.write(self.notes, self.intro, block, self.guide)
            self.fails("direct Markdown link")

    def test_directory_only_empty_and_broken_zip_files_are_rejected(self):
        with zipfile.ZipFile(self.zip, "w") as archive:
            archive.writestr("dir/", "")
            archive.writestr("empty", "")
            member = zipfile.ZipInfo("link")
            member.create_system = 3
            member.external_attr = 0o120777 << 16
            archive.writestr(member, "target")
        self.checksum.write_text(hashlib.sha256(self.zip.read_bytes()).hexdigest() + "  " + self.name)
        self.fails("nonempty", artifacts=self.root)
        broken = self.zip.read_bytes().replace(b"PK\x01\x02", b"FAIL", 1)
        self.zip.write_bytes(broken)
        self.assertTrue(zipfile.is_zipfile(self.zip))
        self.fails("not a ZIP", artifacts=self.root)

    def test_inline_installer_name_is_valid_guidance(self):
        self.write(self.notes, self.links, self.intro, "Run `Example_Setup.exe` after downloading the ZIP.")
        self.assertEqual(self.check()["status"], "PASS")

    def test_early_install_and_release_links_are_required_in_both_documents(self):
        for path in (self.readme, self.notes):
            for links in (self.links.split(" · ")[0], self.links.split(" · ")[1],
                          "body\n" * 20 + self.links, "a" * 2001 + self.links,
                          f"<!--{self.links}-->", f"~~~\n{self.links}\n~~~",
                          "    " + self.links, f"`{self.links}`"):
                with self.subTest(document=path.name, links=links[:20]):
                    self.write(path, "# Example Editor", self.intro, self.guide, links)
                    self.fails("direct Markdown link")
            self.write(path, "# Example Editor", self.intro, self.links, self.guide)
        self.write(self.notes, self.intro, self.links)
        self.fails("notes: explain how")

    def test_wrong_release_targets_are_rejected(self):
        for value in ("example", "Example_Editor", "v1.2.3", "windows-x64", "github.com"):
            with self.subTest(wrong=value):
                self.write(self.notes, self.guide, self.links.replace(value, value + "x"))
                self.fails("direct Markdown link")
        self.fails("owner/repository", repository="../example")
        self.fails("release tag", version="latest")
        for name in ("../" + self.name, "X-v1.2.30.zip", "X-v1.2.3.zip.exe", "C:\\X-v1.2.3.zip"):
            with self.subTest(asset=name):
                self.fails("ZIP basename", asset=name, artifacts=self.root)

    def test_prerelease_matches_both_version_and_asset(self):
        tag = "v1.2.3-rc.1"
        links = self.links.replace("v1.2.3", tag)
        self.write(self.readme, "# Example Image Editor", self.intro, links, self.guide)
        self.write(self.notes, links, self.guide)
        self.assertEqual(self.check(version=tag, asset=self.name.replace("v1.2.3", tag),
                                    purpose=["image", "editor"])["status"], "PASS")

    def test_local_zip_identity_and_checksum(self):
        with zipfile.ZipFile(self.zip, "w") as archive:
            archive.writestr("readme.txt", "example")
        digest = hashlib.sha256(self.zip.read_bytes()).hexdigest()
        self.fails("regular file", artifacts=self.root)
        for content, cause in ((digest + "  other.zip", "exact ZIP filename"),
                               (digest + "  " + self.name + "\nextra", "exact ZIP filename"),
                               ("a" * 64 + "  " + self.name, "bytes differ")):
            self.checksum.write_text(content, encoding="ascii")
            self.fails(cause, artifacts=self.root)
        self.checksum.write_bytes(b"\xff")
        self.fails("ASCII checksum", artifacts=self.root)
        self.checksum.write_text(digest + "  " + self.name + "\n", encoding="ascii")
        report = self.check(artifacts=self.root)
        self.assertEqual((report["status"], report["sha256"]), ("PASS", digest))
        self.zip.write_bytes(b"plain text")
        self.fails("not a ZIP", artifacts=self.root)

    def test_missing_or_invalid_text_is_reported(self):
        self.notes.write_bytes(b"\xff")
        self.fails("notes: supply a readable UTF-8")
        self.fails("readme: supply a readable UTF-8", repo=self.root / "missing")
