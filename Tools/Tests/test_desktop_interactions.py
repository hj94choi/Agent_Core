"""Automatic interaction discovery, measured behavior and legacy captions."""

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import shutil
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from Agent_Harness.desktop import INTERACTIONS, PLAN, REPORT, _clone_aliases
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


def body():
    def pair(row):
        return {"light": row.copy(), "dark": row.copy()}

    plan = dict(version=1, spinners={"gain": dict(minimum=-1, maximum=1, step=.05)},
                transports=["play", "next"])
    step = dict(up_visible=True, down_visible=True, separate_targets=True,
                before=.15, up=.20, down=.15, key_up=.20, key_down=.15, at_minimum=-1, at_maximum=1)
    button = dict(normal=6, hover=6, pressed=6, focus=6)
    return plan, dict(sha256="a" * 64, spinners={"gain": pair(step)},
                      transports={"play": pair(button), "next": pair(dict(button, normal=None))})


class InteractionChecks(unittest.TestCase):
    def test_partial_layouts_are_not_assumed_to_be_aliases(self):
        full = {"DemoPlayer.py", "Build_DemoPlayer.cmd", "_project/src/demoplayer/__init__.py",
                "_project/assets/icons/DemoPlayer.ico"}
        for missing in full:
            self.assertFalse(_clone_aliases("Demo_Player", full - {missing}))
        self.assertFalse(_clone_aliases("Unrelated", full))
        self.assertFalse(_clone_aliases("DemoPlayer", full))
        self.assertEqual(_clone_aliases("Demo_Player", full), {"DemoPlayer"})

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
            (".py", "x = Qt.QDoubleSpinBox()", {"spinners"}),
            (".py", "from PyQt6.QtWidgets import QSpinBox as Step\nx = Step()", {"spinners"}),
            (".py", "class Speed(W.QDoubleSpinBox): pass", {"spinners"}),
            (".py", "s = ttk.Spinbox(parent)", {"spinners"}),
            (".py", "class Transport(W.QPushButton): pass", {"transports"}),
            (".py", "client = Transport()\n# QSpinBox()\nprint('TransportButton()')", set()),
            (".py", "from PySide6.QtWidgets import QSpinBox", set()),
            (".xaml", '<StackPanel><ui:IntegerUpDown/><MediaTransportControls/></StackPanel>',
             {"spinners", "transports"}),
            (".ui", '<widget class="QSpinBox" name="gain"/>', {"spinners"}),
            (".cs", "new System.Windows.Forms.NumericUpDown();", {"spinners"}),
            (".cpp", "speed = new QDoubleSpinBox;", {"spinners"}),
            (".qml", "SpinBox { value: 2 }", {"spinners"}),
            (".tsx", '<input type="number" /><PlaybackButton />', {"spinners", "transports"}),
            (".html", '<!-- <input type="number"> --><input type="text">', set()),
        ):
            with self.subTest(suffix=suffix, code=code):
                self.assertEqual(detect_sections(suffix, code.encode()), sections)

    def test_spinner_visibility_step_keys_and_bounds_are_independent(self):
        plan, valid = body()
        validate_interactions(plan, valid)
        for key, wrong in (("up_visible", False), ("down_visible", 1), ("separate_targets", False),
                           ("before", True), ("up", .15), ("down", .2), ("key_up", float("nan")),
                           ("key_down", .20), ("at_minimum", -1.05), ("at_maximum", .95)):
            bad = deepcopy(valid)
            bad["spinners"]["gain"]["dark"][key] = wrong
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "gain/dark"):
                validate_interactions(plan, bad)
        for key, wrong in (("step", 0), ("step", True), ("step", float("inf")), ("minimum", 2)):
            bad = deepcopy(plan)
            bad["spinners"]["gain"][key] = wrong
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "gain"):
                validate_interactions(bad, valid)

    def test_all_transport_states_are_measured_in_logical_pixels(self):
        plan, valid = body()
        valid["transports"]["next"]["dark"]["hover"] = 9 / 1.5
        validate_interactions(plan, valid)
        for state, radius in (("normal", 20), ("hover", 21), ("focus", 0),
                              ("pressed", None), ("focus", True), ("hover", 9)):
            bad = deepcopy(valid)
            bad["transports"]["play"]["light"][state] = radius
            with self.subTest(state=state, value=radius), self.assertRaisesRegex(ValueError, "play/light"):
                validate_interactions(plan, bad)
        del valid["transports"]["play"]["dark"]
        with self.assertRaisesRegex(ValueError, "dark"):
            validate_interactions(plan, valid)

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
                     "Check the desktop app combo box", "Fix the desktop app dark theme",
                     "업다운 버튼 디자인이 불편해", "재생 버튼의 원형 하이라이트 수정",
                     "Fix the desktop spin box", "Check desktop app transport controls"):
            self.assertIn("--desktop-interactions", route(text)[1])
        for text in ("Check the website dropdown", "파일 이름 변경", "Fix the title bar",
                     'Translate "fix the desktop dropdown" into French.', "Check system uptime",
                     "Add a pull-down resistor", "풀다운 저항 추가", "Check the network transport",
                     "Update the website spin box", "Translate 'fix circular highlights'"):
            self.assertNotIn("--desktop-interactions", route(text)[1])


class InteractionProject(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve() / "Demo_Player"
        self.root.mkdir()
        self.git("init", "-qb", "main")
        self.git("config", "core.autocrlf", "false")
        self.builds = {"development": "_build/dev.exe", "packaged": "_build/DemoPlayer.exe"}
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

    def register(self, plan=None, data=None):
        self.write(INTERACTIONS, plan or reference())
        self.git("add", INTERACTIONS)
        self.git("commit", "-qm", "Add interaction checks")
        self.report = dict(version=1, inputs=self.hashes(INTERACTIONS, REPORT),
                           builds={k: dict(deepcopy(data) if data else observations(), sha256=self.digest(f))
                                   for k, f in self.builds.items()})
        self.write(OBSERVATIONS, self.report)

    def source(self, code, name="settings.py", *, include=True):
        (self.root / name).write_bytes(code if isinstance(code, bytes) else code.encode())
        if include:
            plan = json.loads((self.root / PLAN).read_bytes())
            plan["sources"].append(name)
            self.write(PLAN, plan)
            self.caption["inputs"] = self.hashes(PLAN, *plan["sources"])
            self.write(REPORT, self.caption)
        self.git("add", name, PLAN)
        self.git("commit", "-qm", "Add a view")

    def test_menu_change_preserves_neighbor_across_both_builds(self):
        idle = dict(enter="hover", leave="idle", click_close="idle", keyboard="outline",
                    escape="outline", reactivate="idle")
        plan = dict(baseline="reviewed-build", controls=dict(menu=idle, search=idle),
                    changes=dict(menu=dict(request="Change menu hover", states=dict(enter="inset"))))
        data = dict(menu=dict(idle, enter="inset", focus_visible=True),
                    search=dict(idle, focus_visible=True))
        self.register(dict(version=1, control_states=plan), dict(control_states=data))
        self.assertEqual(self.verify("PASS")["interactions"], "PASS")
        # The menu still passes. Only the adjacent toolbar button regressed.
        search = self.report["builds"]["packaged"]["control_states"]["search"]
        search["click_close"] = "filled"
        self.write(OBSERVATIONS, self.report)
        self.assertIn("packaged/control_states/search/click_close", self.verify("FAIL")["reason"])
        self.assertEqual(plan["controls"]["search"]["click_close"], "idle")

    def test_only_explicit_shared_changes_can_replace_neighbor_expectations(self):
        old = dict(enter="hover", leave="idle", click_close="idle", keyboard="outline",
                   escape="idle", reactivate="idle")
        changed = dict(request="Use inset hover on both buttons", states=dict(enter="inset"))
        scope = dict(baseline="accepted", controls=dict(menu=old, search=old), changes=dict(menu=changed))
        plan = dict(version=1, control_states=scope)
        row = dict(old, enter="inset", focus_visible=True)
        build = dict(sha256="a" * 64, control_states=dict(menu=row.copy(), search=row.copy()))
        with self.assertRaisesRegex(ValueError, "search/enter"):
            validate_interactions(plan, build)
        scope["changes"]["search"] = deepcopy(changed)
        validate_interactions(plan, build)
        for key in ("leave", "keyboard", "escape", "reactivate", "focus_visible"):
            bad = deepcopy(build)
            bad["control_states"]["search"][key] = False if key == "focus_visible" else "filled"
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "search"):
                validate_interactions(plan, bad)
        incomplete = deepcopy(build)
        del incomplete["control_states"]["search"]
        with self.assertRaisesRegex(ValueError, "missing search"):
            validate_interactions(plan, incomplete)
        scope["changes"]["search"]["request"] = " "
        with self.assertRaisesRegex(ValueError, "request"):
            validate_interactions(plan, build)

    def test_locale_picker_requires_its_own_interactions(self):
        self.source("self.ui_language_box = W.ModernComboBox()")
        self.register()
        self.assertIn("language", self.verify("UNVERIFIED")["reason"])
        plan, data = reference(), observations()
        selector = data["pulldowns"]["ui_language.light"] = deepcopy(data["pulldowns"]["theme"])
        for key in ("selected", "chosen", "displayed", "reopened", "after_escape"):
            selector[key] = "ko"
        selector["before"] = "en"
        for codes in (["en", "ko"], ["en", "en", "ko", "ja"]):
            plan["pulldowns"]["ui_language.light"] = selector["items"] = codes
            with self.assertRaises(ValueError):
                validate_interactions(plan, data)
        plan["pulldowns"]["ui_language.light"] = selector["items"] = ["en", "ko", "ja"]
        self.register(plan, data)
        self.assertEqual(self.verify("PASS")["interactions"], "PASS")
        for key in ("language", "Language.light", "ui_language.custom"):
            custom = deepcopy(selector)
            custom["items"] = ["en", "ko"]
            validate_interactions(dict(version=1, pulldowns={key: custom["items"]}),
                                  dict(sha256="a" * 64, pulldowns={key: custom}))
        selector["displayed"] = "en"
        with self.assertRaisesRegex(ValueError, "displayed"):
            validate_interactions(plan, data)

    def test_language_discovery_excludes_comments_and_unrelated_combos(self):
        self.assertEqual(detect_sections(".xaml", b'<ComboBox x:Name="UiLanguage" />'),
                         {"pulldowns", "language"})
        self.assertEqual(detect_sections(".py", b"language_box = QComboBox()"), {"pulldowns"})
        self.assertEqual(detect_sections(".py", b"# ui_language_box = QComboBox()\nfont = QComboBox()"),
                         {"pulldowns"})
        self.assertEqual(detect_sections(".py", b"hint = 'language_box = QComboBox()'"), set())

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

    def test_new_controls_require_both_builds_and_do_not_replace_dropdowns(self):
        self.source("spin = QSpinBox()\nplay = TransportButton()\nmode = QComboBox()")
        self.register()
        reason = self.verify("UNVERIFIED", "--desktop")["reason"]
        self.assertIn("spinners", reason)
        self.assertIn("transports", reason)
        plan, data = body()
        self.register(plan, data)
        self.assertIn("pulldowns", self.verify("UNVERIFIED")["reason"])
        self.register({**plan, **reference()}, {**data, **observations()})
        self.verify("PASS", "--desktop")
        self.report["builds"]["packaged"]["spinners"]["gain"]["dark"]["up_visible"] = False
        self.write(OBSERVATIONS, self.report)
        self.assertIn("packaged/gain/dark/up_visible", self.verify("FAIL")["reason"])
        self.report["builds"]["packaged"]["spinners"]["gain"]["dark"]["up_visible"] = True
        self.report["builds"]["development"]["transports"]["play"]["light"]["hover"] = 20
        self.write(OBSERVATIONS, self.report)
        self.assertIn("development/play/light/hover", self.verify("FAIL")["reason"])

    def test_alias_requires_a_desktop_marker_outside_reviewed_desktop_projects(self):
        self.git("rm", "-q", PLAN)
        (self.root / "_project/src/demoplayer").mkdir(parents=True)
        (self.root / "_project/src/demoplayer/__init__.py").write_bytes(b'VERSION = "1.2.3"')
        (self.root / "_project/assets/icons").mkdir(parents=True)
        (self.root / "_project/assets/icons/DemoPlayer.ico").write_bytes(b"icon")
        (self.root / "Build_DemoPlayer.cmd").write_bytes(b"rem Agent-Studio-Source: DemoPlayer.py")
        launcher = self.root / "DemoPlayer.py"
        launcher.write_bytes(b'print("QApplication()")')
        self.git("add", "Build_DemoPlayer.cmd", "DemoPlayer.py", "_project")
        self.git("commit", "-qm", "Add a command-line application")
        self.assertNotIn("desktop", audit_workspace(self.root))
        launcher.write_bytes(b"from window import W\napp = W.QApplication([])")
        self.assertIn(PLAN, self.verify("UNVERIFIED")["reason"])

    def register_player(self):
        product = "DemoPlayer"
        module = "_project/src/demoplayer/__init__.py"
        icon = "_project/assets/icons/DemoPlayer.ico"
        (self.root / module).parent.mkdir(parents=True)
        (self.root / icon).parent.mkdir(parents=True)
        self.source('VERSION = "1.2.3"\nraise Exception("never import")', module)
        self.source("rem Agent-Studio-Source: DemoPlayer.py", "Build_DemoPlayer.cmd")
        self.source("print('hello')", "DemoPlayer.py")
        # Structural ICO fixture. Rendering remains the responsibility of the native tests.
        image = struct.pack("<HHHBBBBHHII", 0, 1, 1, 16, 16, 0, 0, 1, 32, 3, 22) + b"abc"
        self.source(image, icon)
        self.register()
        self.assertIn("identity", audit_workspace(self.root)["desktop"]["reason"])
        spec = dict(folder=self.root.name, product=product, version_file=module, icon=icon)
        row = dict(folder=self.root.name, product=product, version="1.2.3", icon_sha256=self.digest(icon),
                   icon_visible=True)
        self.register(dict(version=1, identity=spec), dict(identity=row))
        return row, icon, image

    def test_identity_allows_product_folder_and_linked_worktree_only_with_actual_evidence(self):
        self.register_player()
        primary = self.root
        for name, status in (("DemoPlayer", "PASS"), ("Unrelated", "FAIL")):
            self.root = self.root.rename(primary.parent / name)
            for data in self.report["builds"].values():
                data["identity"]["folder"] = name
            self.write(OBSERVATIONS, self.report)
            self.verify(status)
        self.root = self.root.rename(primary)
        linked = primary.parent / "feature-review"
        self.git("worktree", "add", "-q", "--detach", str(linked), "HEAD")
        shutil.copytree(primary / "_build", linked / "_build")
        self.root = linked
        self.assertIn("identity", self.verify("FAIL")["reason"])
        for data in self.report["builds"].values():
            data["identity"]["folder"] = linked.name
        self.write(OBSERVATIONS, self.report)
        self.verify("PASS")

    def test_conflicting_alias_sources_manifest_and_wrapper(self):
        self.register_player()
        for name in ("_project/src/demo_player/__init__.py", "demo_player/__init__.py",
                     "src/demoplayer/__init__.py", "SourceCode/demo_player/__init__.py",
                     "_project/src/DemoPlayer.py", "Demo_Player.py", "pyproject.toml", "Build_Other.cmd"):
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b'[project]\nversion = "2.0.0"' if name.endswith(".toml") else b'VERSION = "2.0.0"')
            result = audit_workspace(self.root)["desktop"]
            with self.subTest(name=name):
                if name.endswith(".toml") and sys.version_info < (3, 11):
                    self.assertEqual(result["status"], "UNVERIFIED")
                else:
                    self.assertEqual(result["status"], "FAIL")
                    self.assertIn("conflicting", result["reason"])
            path.unlink()

    def test_checkout_alias_checks_real_version_declaration_and_visible_icon(self):
        row, icon, image = self.register_player()
        self.verify("PASS", "--desktop")
        for key, wrong in (("version", ""), ("version", "1.2.2"), ("product", "Demo_Player"),
                           ("folder", "DemoPlayer"), ("icon_sha256", "0" * 64), ("icon_visible", False)):
            self.report["builds"]["packaged"]["identity"] = dict(row, **{key: wrong})
            self.write(OBSERVATIONS, self.report)
            self.assertIn("packaged/identity", self.verify("FAIL")["reason"])
        self.report["builds"]["packaged"]["identity"] = row
        for name, bad, reason in (("DemoPlayer.py", b'VERSION = "2.0.0"', "conflicting"),
                                  ("Build_DemoPlayer.cmd", b"rem Agent-Studio-Source: Other.py", "source"),
                                  (icon, image[:-1], "ICO frame")):
            path = self.root / name
            original = path.read_bytes()
            path.write_bytes(bad)
            self.caption["inputs"][name] = self.digest(name)
            self.write(REPORT, self.caption)
            self.report["inputs"][REPORT] = self.digest(REPORT)
            self.write(OBSERVATIONS, self.report)
            self.assertIn(reason, self.verify("FAIL")["reason"])
            path.write_bytes(original)
            self.caption["inputs"][name] = self.digest(name)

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
