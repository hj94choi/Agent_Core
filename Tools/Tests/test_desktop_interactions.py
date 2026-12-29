"""Automatic interaction discovery, measured behavior and legacy captions."""

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from Agent_Harness.desktop import INTERACTIONS, PLAN, REPORT
from Agent_Harness.desktop_discovery import detect_sections
from Agent_Harness.desktop_interactions import OBSERVATIONS, validate_interactions
from Agent_Harness.task_scope import route
from Agent_Harness.workspace import audit_workspace
from Tools.core_desk import run_action


def reference():
    return dict(version=1, pulldowns={"theme": ["system", "light", "dark"]},
                appearance={"main": {"light": "#FFFFFF", "dark": "#18191B"},
                            "settings": {"light": "#F5F5F6", "dark": "#292B2F"}})


def observations():
    def event(trigger, selected, system, effective, main, settings):
        return dict(event=trigger, selected=selected, system=system, effective=effective,
                    instance="run-A", surfaces=dict(main=main, settings=settings))

    light = ("light", "#ffffff", "#F5F5F6")
    dark = ("dark", "#18191B", "#292B2F")
    trace = [
        event("select", "light", "light", *light),
        event("system_change", "light", "dark", *light),
        event("select", "dark", "dark", *dark),
        event("system_change", "dark", "light", *dark),
        event("select", "system", "light", *light),
        event("system_change", "system", "dark", *dark),
        event("system_change", "system", "light", *light),
    ]
    combo = dict(arrow_visible=True, arrow_open=True, field_open=True, keyboard_open=True,
                 popup_unclipped=True, items=["system", "light", "dark"], before="system",
                 chosen="dark", selected="dark", displayed="dark", closed=True,
                 reopened="dark", after_escape="dark", escape_closed=True)
    return dict(sha256="a" * 64, pulldowns={"theme": combo}, appearance=trace)


class InteractionChecks(unittest.TestCase):
    def test_source_hints_distinguish_controls_themes_and_examples(self):
        for suffix, code, sections in (
            (".py", "from PySide6.QtWidgets import QComboBox as Choice\nbox = Choice()", {"pulldowns"}),
            (".py", "mode = ttk.Combobox(parent)", {"pulldowns"}),
            (".py", "choice = StyledComboBox()", {"pulldowns"}),
            (".py", "theme_modes = ('light', 'dark', 'system')", {"appearance"}),
            (".py", "theme_modes = ('시스템', '라이트', '다크')", {"appearance"}),
            (".py", "box = Qt.QComboBox()\nbox.addItems(['Light','Dark','System'])",
             {"pulldowns", "appearance"}),
            (".py", '# combo = QComboBox()\nprint("QComboBox() light dark system")', set()),
            (".py", "from PySide6.QtWidgets import QComboBox\nprint('ready')", set()),
            (".ui", '<widget class="QComboBox" name="export"/>', {"pulldowns"}),
            (".axaml", '<ui:ComboBox Name="language"/>', {"pulldowns"}),
            (".xaml", '<!-- <ComboBox/> --><TextBlock/>', set()),
            (".xaml", '<ComboBox xmlns:sys="clr-namespace:System;assembly=mscorlib">'
             '<ComboBoxItem>Dark</ComboBoxItem><ComboBoxItem>Light</ComboBoxItem></ComboBox>',
             {"pulldowns"}),
            (".xaml", '<local:StyledComboBox><ComboBoxItem>Dark</ComboBoxItem>'
             '<ComboBoxItem>Light</ComboBoxItem><ComboBoxItem>System</ComboBoxItem></local:StyledComboBox>',
             {"pulldowns", "appearance"}),
            (".cs", "this.box = new System.Windows.Forms.ComboBox();", {"pulldowns"}),
            (".cs", "using System; enum Theme { Light, Dark }", set()),
            (".cs", '/* new ComboBox() */ var s = "new ComboBox()";', set()),
            (".ts", "nativeTheme.themeSource = next; const modes = ['system','light','dark']",
             {"appearance"}),
            (".tsx", "<select name='export' />", {"pulldowns"}),
            (".qml", "ComboBox { model: ['Light', 'Dark', 'System'] }", {"pulldowns", "appearance"}),
        ):
            with self.subTest(suffix=suffix, code=code):
                self.assertEqual(detect_sections(suffix, code.encode()), sections)

    def test_sections_can_be_adopted_separately(self):
        for omit in (None, "pulldowns", "appearance"):
            plan, data = reference(), observations()
            if omit:
                del plan[omit], data[omit]
            validate_interactions(plan, data)
        for plan in (dict(version=1), dict(version=1, pulldowns={}), dict(version=1, appearance={})):
            with self.assertRaises(ValueError):
                validate_interactions(plan, dict(sha256="a" * 64))

    def test_label_or_state_alone_cannot_pass(self):
        for key in ("arrow_visible", "arrow_open", "field_open", "keyboard_open",
                    "popup_unclipped", "closed", "escape_closed"):
            for bad in (False, 1, "yes", None):
                data = observations()
                data["pulldowns"]["theme"][key] = bad
                with self.subTest(key=key, bad=bad), self.assertRaisesRegex(ValueError, key):
                    validate_interactions(reference(), data)
        for key in ("chosen", "selected", "displayed", "reopened", "after_escape"):
            data = observations()
            data["pulldowns"]["theme"][key] = "system"
            with self.subTest(key=key), self.assertRaises(ValueError):
                validate_interactions(reference(), data)

    def test_popup_omission_option_change_and_duplicate_ids(self):
        data = observations()
        data["pulldowns"]["theme"]["items"].reverse()
        with self.assertRaisesRegex(ValueError, "popup"):
            validate_interactions(reference(), data)
        plan = reference()
        plan["pulldowns"]["theme"] = ["dark", "dark"]
        with self.assertRaisesRegex(ValueError, "distinct"):
            validate_interactions(plan, observations())
        del data["pulldowns"]["theme"]
        with self.assertRaisesRegex(ValueError, "theme"):
            validate_interactions(reference(), data)

    def test_independent_palettes_in_every_state(self):
        for i in range(7):
            for name in ("main", "settings"):
                data = observations()
                row = data["appearance"][i]
                row["surfaces"][name] = "#000000"
                with self.subTest(i=i, surface=name), self.assertRaisesRegex(ValueError, f"{i+1}/{name}"):
                    validate_interactions(reference(), data)
        plan = reference()
        plan["appearance"]["main"]["dark"] = "#ffffff"
        with self.assertRaisesRegex(ValueError, "distinguishes"):
            validate_interactions(plan, observations())

    def test_manual_lock_and_system_follow_require_the_same_running_instance(self):
        for i, key, wrong in ((1, "effective", "dark"), (3, "effective", "light"),
                              (5, "selected", "dark"), (5, "system", "light"),
                              (5, "event", "select"), (6, "instance", "restarted"),
                              (6, "effective", "dark"), (6, "surfaces", {"main": "#ffffff"})):
            data = observations()
            data["appearance"][i][key] = wrong
            with self.subTest(step=i+1, key=key), self.assertRaisesRegex(ValueError, f"appearance/{i+1}"):
                validate_interactions(reference(), data)
        data["appearance"].pop()
        with self.assertRaisesRegex(ValueError, "seven"):
            validate_interactions(reference(), data)

    def test_scoped_reminder_does_not_change_ordinary_work(self):
        for text in ("프로그램의 풀다운 버튼이 안 보여", "설정 창의 시스템 모드가 적용되지 않아",
                     "풀다운 버튼이 안 보여", "앱의 시스템 모드가 반영되지 않아",
                     "Check the desktop app combo box", "Fix the desktop app dark theme"):
            self.assertIn("--desktop-interactions", route(text)[1])
        for text in ("Check the website dropdown", "파일 이름 변경", "Fix the title bar",
                     'Translate "fix the desktop dropdown" into French.', "Check system uptime",
                     "Add a pull-down resistor", "풀다운 저항 추가"):
            self.assertNotIn("--desktop-interactions", route(text)[1])


class InteractionProject(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.git("init", "-qb", "main")
        self.git("config", "core.autocrlf", "false")
        self.builds = {"development": "_build/dev.exe", "packaged": "_build/pkg.exe"}
        (self.root / "fixture.txt").write_bytes(b"original")
        self.write(PLAN, dict(version=1, builds=self.builds, sources=["fixture.txt"],
                             windows={"dialog": {"kind": "dialog", "reason": "Fixed prompt"}}))
        self.git("add", PLAN, "fixture.txt")
        self.git("commit", "-qm", "Original window contract")
        (self.root / "_build").mkdir()
        for name in self.builds.values():
            (self.root / name).write_bytes(name.encode())
        state = dict(width=80, height=30, controls=dict(close=dict(rect=[50, 0, 30, 30], hit=True)))
        window = dict(effects=dict(close=True), states=dict(normal=state))
        self.caption = dict(version=1, inputs=self.hashes(PLAN, "fixture.txt"),
                            builds={k: dict(sha256=self.digest(f), windows=dict(dialog=window))
                                    for k, f in self.builds.items()})
        self.write(REPORT, self.caption)

    def git(self, *args):
        subprocess.check_call(["git", "-C", self.root, "-c", "user.name=Fixture",
                               "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false", *args])

    def write(self, name, value):
        (self.root / name).write_text(json.dumps(value), encoding="utf-8")

    def digest(self, name):
        return sha256((self.root / name).read_bytes()).hexdigest()

    def hashes(self, *names):
        return {name: self.digest(name) for name in names}

    def register(self):
        self.write(INTERACTIONS, reference())
        self.git("add", INTERACTIONS)
        self.git("commit", "-qm", "Add interaction checks")
        self.report = dict(version=1, inputs=self.hashes(INTERACTIONS, REPORT),
                           builds={k: dict(observations(), sha256=self.digest(f)) for k, f in self.builds.items()})
        self.write(OBSERVATIONS, self.report)

    def source(self, code, name="settings.py", *, include=True):
        (self.root / name).write_text(code, encoding="utf-8")
        if include:
            plan = json.loads((self.root / PLAN).read_bytes())
            plan["sources"].append(name)
            self.write(PLAN, plan)
            self.caption["inputs"] = self.hashes(PLAN, *plan["sources"])
            self.write(REPORT, self.caption)
        self.git("add", name, PLAN)
        self.git("commit", "-qm", "Add a view")

    def test_automatic_checks_without_instructions_or_flags(self):
        self.source("combo = QComboBox()\ncombo.addItems(['Light','System','Dark'])")
        reason = self.verify("UNVERIFIED")["reason"]
        for key in (INTERACTIONS, "pulldowns", "appearance"):
            self.assertIn(key, reason)
        self.assertEqual(run_action("diagnose", self.root)[0], "REVIEW")
        self.register()
        self.assertEqual(self.verify("PASS")["interactions"], "PASS")
        self.assertEqual(run_action("diagnose", self.root)[0], "PASS")
        for section in ("appearance", "pulldowns"):
            partial = reference()
            del partial[section]
            self.write(INTERACTIONS, partial)
            self.git("add", INTERACTIONS)
            self.git("commit", "-qm", "Omit one kind of evidence")
            self.assertIn(section, self.verify("UNVERIFIED", "--desktop")["reason"])

    def test_detect_views_outside_window_inventory_and_ignore_non_app_code(self):
        self.source("box = QComboBox()", "test_view.py", include=False)
        self.source("<select />", "site.html", include=False)
        self.assertEqual(self.verify("PASS"), {"status": "PASS"})
        self.source("<ComboBox/>", "Settings.xaml", include=False)
        self.assertIn("Settings.xaml", self.verify("UNVERIFIED")["reason"])

    def test_worktree_cannot_hide_staged_or_committed_controls(self):
        name = "settings.py"
        self.source("box = QComboBox()", name, include=False)
        (self.root / name).write_bytes(b"# Plain settings panel\n")
        self.assertIn(name, self.verify("UNVERIFIED")["reason"])
        self.git("add", name)
        self.assertIn(name, self.verify("UNVERIFIED")["reason"])
        self.git("commit", "-qm", "Remove the control")
        self.verify("PASS")
        (self.root / name).write_bytes(b"box = QComboBox()")
        self.git("add", name)
        (self.root / name).write_bytes(b"# Plain settings panel\n")
        self.assertIn(name, self.verify("UNVERIFIED")["reason"])

    def test_ordinary_workspace_does_not_scan_for_interactions(self):
        self.git("rm", "-q", PLAN)
        self.git("commit", "-qm", "Ordinary project")
        (self.root / "widget.py").write_bytes(b"box = QComboBox()")
        self.git("add", "widget.py")
        self.git("commit", "-qm", "Library code")
        self.assertNotIn("desktop", audit_workspace(self.root))

    def verify(self, expected, *args):
        cli = Path(__file__).resolve().parents[1] / "core.py"
        run = subprocess.run([sys.executable, "-IB", cli, "verify", "--repo", self.root, *args],
                             capture_output=True, text=True, timeout=30)
        self.assertEqual(run.returncode, 0 if expected == "PASS" else 1, run.stderr + run.stdout)
        result = json.loads(run.stdout)
        self.assertEqual(result["desktop"]["status"], expected, result)
        self.assertEqual(result["status"], "PASS" if expected == "PASS" else "REVIEW")
        return result["desktop"]

    def test_legacy_status_explicit_registration_and_automatic_checks(self):
        self.assertEqual(self.verify("PASS", "--desktop"), {"status": "PASS"})
        self.verify("UNVERIFIED", "--desktop-interactions")
        self.register()
        self.assertEqual(self.verify("PASS", "--desktop-interactions")["interactions"], "PASS")
        self.assertEqual(self.verify("PASS")["interactions"], "PASS")
        (self.root / OBSERVATIONS).unlink()
        self.verify("UNVERIFIED", "--desktop")

    def test_packaged_control_failure_not_hidden_by_development(self):
        self.register()
        self.report["builds"]["packaged"]["pulldowns"]["theme"]["arrow_open"] = False
        self.write(OBSERVATIONS, self.report)
        self.assertIn("packaged/theme/arrow_open", self.verify("FAIL")["reason"])
        del self.report["builds"]["packaged"]
        self.write(OBSERVATIONS, self.report)
        self.assertIn("packaged", self.verify("FAIL")["reason"])

    def test_reports_and_builds_cannot_be_swapped(self):
        self.register()
        for section, field in (("inputs", INTERACTIONS), ("inputs", REPORT), ("builds", "packaged")):
            bad = deepcopy(self.report)
            if section == "inputs":
                bad[section][field] = "0" * 64
            else:
                bad[section][field] = bad[section]["development"]
            self.write(OBSERVATIONS, bad)
            self.assertEqual(audit_workspace(self.root)["desktop"]["status"], "UNVERIFIED")
        self.write(OBSERVATIONS, self.report)
        plan = self.root / INTERACTIONS
        plan.write_bytes(plan.read_bytes() + b" ")
        self.verify("UNVERIFIED")
        plan.write_bytes(b"{}")
        self.verify("FAIL")

    def test_staged_source_and_caption_failures_still_block(self):
        self.register()
        source = self.root / "fixture.txt"
        source.write_bytes(b"modified")
        self.git("add", "fixture.txt")
        source.write_bytes(b"original")
        self.assertIn("Staged", self.verify("UNVERIFIED")["reason"])
        self.caption["builds"]["development"]["windows"]["dialog"]["effects"]["close"] = False
        self.write(REPORT, self.caption)
        self.assertIn("close", self.verify("FAIL")["reason"])
