"""Exercise desktop control coverage and plain project verification without a display."""

from copy import deepcopy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from Agent_Harness.desktop import desktop_source, validate_windows
from Tools.core_desk import run_action


WINDOWS = {"main": {"kind": "main", "metrics": {"height": 40, "size": 32, "gap": 4, "right": 12}}}


def observations():
    def state(toggle):
        controls = {name: dict(rect=[x, 4, 32, 32], hit=True)
                    for name, x in (("minimize", 316), (toggle, 352), ("close", 388))}
        return dict(width=432, height=40, controls=controls)

    return {"main": dict(effects=dict(minimize=True, maximize=True, restore=True, close=True),
                         states=dict(normal=state("maximize"), maximized=state("restore")))}


class DesktopControls(unittest.TestCase):
    def test_each_region_and_effect_is_required(self):
        validate_windows(WINDOWS, observations())
        for state, sample in observations()["main"]["states"].items():
            for action in sample["controls"]:
                with self.subTest(state=state, missing=action), self.assertRaises(ValueError):
                    actual = observations()
                    del actual["main"]["states"][state]["controls"][action]
                    validate_windows(WINDOWS, actual)
        for action in observations()["main"]["effects"]:
            with self.subTest(inert=action), self.assertRaises(ValueError):
                actual = observations()
                actual["main"]["effects"][action] = False
                validate_windows(WINDOWS, actual)

    def test_reject_bad_hits_clipping_overlap_misalignment_and_malformed_geometry(self):
        for field, value in (("hit", False), ("hit", 1), ("rect", [410, 4, 28, 28]),
                             ("rect", [375, 4, 32, 32]), ("rect", [391, 9, 28, 28]),
                             ("rect", [391, 4, 28]), ("rect", [391, 4, True, 28])):
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                actual = observations()
                actual["main"]["states"]["normal"]["controls"]["close"][field] = value
                validate_windows(WINDOWS, actual)

    def test_documented_close_only_dialog_does_not_waive_main_window(self):
        plan = dict(WINDOWS, about=dict(kind="dialog", reason="Fixed dialog"))
        actual = observations()
        with self.assertRaises(ValueError):
            validate_windows(plan, actual)
        normal = dict(width=432, height=36, controls={"close": dict(rect=[391, 4, 28, 28], hit=True)})
        actual["about"] = dict(effects={"close": True}, states={"normal": normal})
        validate_windows(plan, actual)
        with self.assertRaises(ValueError):
            validate_windows(dict(WINDOWS, about=dict(kind="dialog")), actual)
        del actual["main"]
        with self.assertRaises(ValueError):
            validate_windows(plan, actual)


class DesktopProject(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name).resolve()
        self.git("init", "-qb", "main")
        self.git("config", "core.autocrlf", "false")

    def git(self, *args):
        subprocess.check_call(["git", "-C", self.root, "-c", "user.name=Fixture",
                               "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false", *args])

    def commit(self):
        self.git("add", "-f", ".")
        self.git("commit", "-qm", "fixture")

    def verify(self, code, *options):
        cli = Path(__file__).resolve().parents[1] / "core.py"
        run = subprocess.run([sys.executable, "-B", cli, "verify", "--repo", self.root, *options],
                             capture_output=True, text=True, timeout=30)
        self.assertEqual(run.returncode, code, run.stderr + run.stdout)
        result = json.loads(run.stdout)
        self.assertEqual(result["tests"], "NOT_RUN")
        self.assertEqual(result["completion"], "NOT_RUN")
        self.assertEqual(result["status"], "REVIEW" if code else "PASS")
        if code:
            self.assertTrue(result["findings"])
            self.assertIn(result["desktop"]["status"], ("FAIL", "UNVERIFIED"))
        return result

    def test_desktop_markers_do_not_flag_plain_packages_or_resources(self):
        for name, body, expected in (
                ("Main.axaml", b"<Window/>", True),
                ("Theme.xaml", b"<!-- <Window/> --><ResourceDictionary/>", False),
                ("app.csproj", b"<OutputType>WinExe</OutputType><UseWPF>true</UseWPF>", True),
                ("main.py", b"from PySide6.QtWidgets import QApplication\napp = QApplication([])", True),
                ("app.py", b"import tkinter as tk\nwindow = tk.Tk()", True),
                ("main.py", b"\xef\xbb\xbffrom PyQt6.QtWidgets import QApplication as App\napp = App([])", True),
                ("main.py", b'"""\nimport tkinter\nwindow = tkinter.Tk()\n"""', False),
                ("main.py", b"import tkinter\n# window = tkinter.Tk()", False),
                ("main.py", b"import tkinter\nprint('installed')", False),
                ("package.json", b'{"main":"main.js","devDependencies":{"electron":"1"}}', True),
                ("package.json", b'{"main":"main.js","scripts":{"test":"electron"}}', False)):
            with self.subTest(name=name, body=body):
                path = self.root / name
                path.write_bytes(body)
                self.assertEqual(desktop_source(path), expected)

    def test_unstaged_copy_cannot_hide_staged_desktop_entry(self):
        (self.root / "app.txt").write_bytes(b"ordinary project")
        self.commit()
        script = self.root / "main.py"
        marker = b"import tkinter as tk\nroot = tk.Tk()"
        script.write_bytes(marker)
        self.git("add", "main.py")
        script.write_bytes(b"print(123)".ljust(len(marker)))
        self.assertIn("Desktop_Windows.json", self.verify(1)["desktop"]["reason"])

    def test_unknown_stack_and_automatic_window_detection(self):
        (self.root / "app.txt").write_bytes(b"ordinary project")
        self.commit()
        self.verify(0)
        self.verify(1, "--desktop")
        (self.root / "Main.xaml").write_bytes(b"<Window></Window>")
        self.commit()
        self.verify(1)
        self.assertEqual(run_action("diagnose", self.root)[0], "REVIEW")

    def test_plan_requires_complete_evidence_for_current_sources_and_binaries(self):
        def digest(name):
            return hashlib.sha256((self.root / name).read_bytes()).hexdigest()

        builds = dict(development="_build/Dev.exe", packaged="_build/App.exe")
        plan = dict(version=1, sources=["app.txt"], builds=builds, windows=WINDOWS)
        source = self.root / "app.txt"
        source.write_bytes(b"first")
        (self.root / "Desktop_Windows.json").write_text(json.dumps(plan))
        self.commit()
        (self.root / "_build").mkdir()
        for name, path in builds.items():
            (self.root / path).write_bytes(name.encode())
        report = self.root / "_build/Desktop_Controls.json"
        self.verify(1)
        data = dict(version=1, inputs={name: digest(name) for name in ("Desktop_Windows.json", "app.txt")},
                    builds={key: dict(sha256=digest(path), windows=observations()) for key, path in builds.items()})
        valid = json.dumps(data)
        partial = deepcopy(data)
        del partial["builds"]["packaged"]["windows"]["main"]["states"]["maximized"]
        for bad in (json.dumps(partial), '{"version":1,' + valid[1:]):
            report.write_text(bad)
            self.verify(1)
        report.write_text(valid)
        self.assertEqual(self.verify(0)["desktop"]["status"], "PASS")
        incomplete = deepcopy(data)
        del incomplete["builds"]["development"]["windows"]["main"]["states"]["normal"]["controls"]["close"]
        report.write_text(json.dumps(incomplete))
        failure = self.verify(1)["desktop"]
        self.assertEqual(failure["status"], "FAIL")
        self.assertIn("normal: missing close", failure["reason"])
        report.write_text(valid)
        inventory = self.root / "Desktop_Windows.json"
        inventory.write_text(json.dumps(plan) + " ")
        self.verify(1)
        inventory.write_text(json.dumps(plan))
        source.write_bytes(b"other")
        self.verify(1)
        source.write_bytes(b"first")
        binary = self.root / builds["packaged"]
        binary.write_bytes(b"replaced")
        self.verify(1)
        if sys.platform != "win32":  # Windows link creation can require additional privileges.
            binary.write_bytes(b"packaged")
            target = binary.rename(binary.with_name("original.exe"))
            binary.symlink_to(target.name)
            self.verify(1)
