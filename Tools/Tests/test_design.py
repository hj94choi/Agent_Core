"""Exercise the public evidence gate without browser or UI dependencies."""

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from Agent_Harness.design import PLAN, TOKENS, REPORT, compare_metrics
from Agent_Harness.design_tokens import tokens, css_variables
from Agent_Harness.design_web import check_browser
from Agent_Harness.workspace import audit_workspace


def target():
    return dict(name="Save", focus_visible=True, tab_reached=True, activated=True, hit_center=True,
                unclipped=True, foreground="#222222", background="#ffffff", width=64, height=28)


class DesignChecks(unittest.TestCase):
    def test_tokens_are_shared_and_invalid_css_cannot_be_injected(self):
        override = dict(version=1, values={"font.body": 14, "light.surface": "#cccccc"})
        self.assertEqual(tokens(override)["font.body"], 14)
        self.assertIn("--font-body: 14px", css_variables(override))
        self.assertIn("--light-surface: #cccccc", css_variables(override))
        self.assertIn("--weight-body: 400;", css_variables())
        for key, wrong in (("light.surface", "red;}"), ("font.body", True),
                           ("font.new", 1), ("space.default", -4), ("weight.body", float("nan"))):
            with self.assertRaises(ValueError):
                tokens(dict(version=1, values={key: wrong}))

    def test_expected_values_are_not_read_from_current_widgets(self):
        expected = {"button.radius": "$control.radius", "button.font_size": "$font.body",
                    "button.weight": "$weight.body", "button.foreground": "$light.text"}
        observed = {"button.radius": 9 / 1.5, "button.font_size": 12,
                    "button.weight": 400, "button.foreground": "#242428"}
        compare_metrics(expected, observed, tokens())
        for key, wrong in (("radius", 0), ("font_size", 10 * 96 / 72), ("weight", 700),
                           ("foreground", "#123456"), ("radius", float("nan")), ("weight", True)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                compare_metrics(expected, {**observed, "button." + key: wrong}, tokens())
        with self.assertRaises(ValueError):
            compare_metrics(expected, {}, tokens())

    def test_accessibility_cannot_be_inferred_from_a_screenshot(self):
        spec = dict(page="Editor", width=375, targets={"save": "control"})
        actual = dict(width=375, document_width=375, unclipped=True, targets={"save": target()})
        self.assertEqual(check_browser(spec, actual), ("Editor", 375))
        for key, value in (("focus_visible", False), ("tab_reached", False), ("name", ""),
                           ("activated", False), ("hit_center", False), ("unclipped", False),
                           ("width", 23), ("width", 640), ("height", True), ("foreground", "#eeeeee")):
            bad = deepcopy(actual)
            bad["targets"]["save"][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                check_browser(spec, bad)
        for update in (dict(document_width=376), dict(document_width=1), dict(width=1280),
                       dict(unclipped=False), dict(targets={})):
            with self.assertRaises(ValueError):
                check_browser(spec, {**actual, **update})
        actual["targets"]["save"]["height"] = 19
        check_browser({**spec, "targets": {"save": "inline"}}, actual)


class DesignProject(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name).resolve()
        self.git("init", "-qb", "main")
        self.git("config", "core.autocrlf", "false")
        (self.root / "source.txt").write_bytes(b"original")
        self.commit()

    def git(self, *args):
        subprocess.check_call(["git", "-C", self.root, "-c", "user.name=Fixture",
                               "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false", *args])

    def commit(self):
        self.git("add", ".")
        self.git("commit", "-qm", "fixture")

    def write(self, path, value):
        (self.root / path).write_text(json.dumps(value), encoding="utf-8")

    def prepare(self, widths=()):
        views, actual = {}, {}
        for width in widths or [0]:
            name = f"screen{width}"
            pixels = bytes([0, 1, 2, 3, 4, 5])
            views[name] = dict(platform="web" if width else "desktop", size=[2, 1],
                               rgb_sha256=sha256(pixels).hexdigest(), metrics={"body.font_size": "$font.body"})
            actual[name] = dict(size=[2, 1], metrics={"body.font_size": 15})
            if width:
                views[name]["web"] = dict(page="Editor", width=width, targets={"save": "control"})
                actual[name]["web"] = dict(width=width, document_width=width, unclipped=True, targets={"save": target()})
        self.write(PLAN, dict(version=1, sources=["source.txt"], views=views))
        self.write(TOKENS, dict(version=1, values={"font.body": 15}))
        self.commit()
        frames = self.root / "_build" / "Design"
        frames.mkdir(parents=True)
        for name in views:
            (frames / (name + ".rgb")).write_bytes(pixels)
        inputs = {f: sha256((self.root / f).read_bytes()).hexdigest() for f in (PLAN, TOKENS, "source.txt")}
        self.report = dict(version=1, inputs=inputs, views=actual)
        self.write(REPORT, self.report)

    def check(self, status, **kw):
        result = audit_workspace(self.root, **kw)
        self.assertEqual(result["design"]["status"], status, result)
        self.assertEqual(result["status"], "PASS" if status == "PASS" else "REVIEW")
        return result["design"]

    def test_plain_work_skips_design_and_explicit_missing_plan_blocks(self):
        with patch("Agent_Harness.design.inspect_design", side_effect=AssertionError):
            self.assertNotIn("design", audit_workspace(self.root))
        self.check("UNVERIFIED", design=True)
        (self.root / "index.html").write_bytes(b"<html>")
        self.git("add", "index.html")
        self.check("UNVERIFIED")

    def test_render_change_invisible_to_metrics_and_stale_sources_block(self):
        self.prepare()
        self.check("PASS")
        frame = self.root / "_build/Design/screen0.rgb"
        frame.write_bytes(bytes(6))
        self.assertIn("pixels", self.check("FAIL")["reason"])
        frame.write_bytes(b"")
        self.check("UNVERIFIED")
        (self.root / "source.txt").write_bytes(b"modified")
        self.assertIn("source.txt", self.check("UNVERIFIED")["reason"])

    def test_observation_cannot_redefine_expected_style(self):
        self.prepare()
        self.report["views"]["screen0"]["metrics"]["body.font_size"] = 18
        self.write(REPORT, self.report)
        self.assertIn("body.font_size", self.check("FAIL")["reason"])
        self.write(TOKENS, dict(version=1, values={"font.body": 18}))
        self.git("add", TOKENS)
        self.check("UNVERIFIED")

    def test_web_coverage_and_missing_targets(self):
        self.prepare([375, 1280])
        self.check("PASS")
        self.report["views"]["screen375"]["web"]["targets"]["save"]["tab_reached"] = False
        self.write(REPORT, self.report)
        self.assertIn("tab_reached", self.check("FAIL")["reason"])
        del self.report["views"]["screen375"]
        self.write(REPORT, self.report)
        self.check("FAIL")

    def test_web_one_width_is_not_coverage(self):
        self.prepare([1024])
        self.assertIn("phone", self.check("UNVERIFIED")["reason"])

    def test_staged_source_hidden_by_restored_working_copy(self):
        self.prepare()
        source = self.root / "source.txt"
        source.write_bytes(b"modified")
        self.git("add", "source.txt")
        source.write_bytes(b"original")
        self.assertIn("Staged", self.check("UNVERIFIED")["reason"])
        source.write_bytes(b"modified")
        self.report["inputs"]["source.txt"] = sha256(b"modified").hexdigest()
        self.write(REPORT, self.report)
        self.check("PASS")

    def test_tracked_web_entry_cannot_be_omitted_from_a_reference(self):
        (self.root / "index.html").write_bytes(b"<html>")
        self.prepare([375, 1280])
        self.assertIn("index.html", self.check("UNVERIFIED")["reason"])

    def test_cli_exit_and_plan_pin(self):
        self.prepare()
        cli = Path(__file__).resolve().parents[1] / "core.py"
        original = (self.root / PLAN).read_text(encoding="utf-8")
        for content, expected, status in ((original, 0, "PASS"), (original + " ", 1, "UNVERIFIED"),
                                          ("{}", 1, "FAIL")):
            (self.root / PLAN).write_text(content, encoding="utf-8")
            proc = subprocess.run([sys.executable, "-IB", cli, "verify", "--repo", self.root, "--design"],
                                  text=True, capture_output=True, timeout=30)
            self.assertEqual(proc.returncode, expected, proc.stdout + proc.stderr)
            self.assertEqual(json.loads(proc.stdout)["design"]["status"], status)
