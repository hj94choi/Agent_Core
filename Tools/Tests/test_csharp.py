"""Check C# layout signals independently of builds and desktop evidence."""

import unittest

from Agent_Harness.csharp import inspect_layout


class CSharpLayoutTests(unittest.TestCase):
    def test_flat_root_and_flat_source_directory(self):
        for prefix in ("", "src/", "_project/src/", "apps/Desk/"):
            with self.subTest(prefix=prefix):
                names = [prefix + name for name in ("Desk.csproj", "Program.cs", "Audio.cs",
                                                    "View.cs", "ViewTests.cs")]
                report = inspect_layout(names)
                self.assertEqual(report["status"], "REVIEW")
                self.assertEqual(report["source_files"], 4)
                self.assertIn(prefix + "Audio.cs", str(report["reasons"]))
                self.assertIn(prefix + "ViewTests.cs", str(report["reasons"]))

    def test_native_solution_and_generated_exclusions(self):
        names = ["src/App/App.csproj", "src/App/Program.cs", "src/App/App.xaml.cs",
                 "src/App/UI/HitTest.cs", "src/App/Audio/Player.cs", "src/App/GlobalUsings.cs",
                 "src/App/Game/Contests.cs", "UnitTests/ViewTests.cs",
                 "src/Lib/Lib.csproj", "src/Lib/Library.cs", "App.Tests/App.Tests.csproj",
                 "App.Tests/ViewTests.cs", "App.Tests/PlayerTests.cs", "tests/LibTests.cs",
                 "obj/Cache.cs", "THIRD_PARTY/Example.cs", "vendor/Vendor.cs", "Data.g.i.cs"]
        self.assertEqual(inspect_layout(names), dict(status="PASS", source_files=11, reasons=[]))
        self.assertEqual(inspect_layout(names + ["src/App/Stray.cs"])["status"], "REVIEW")
        self.assertEqual(inspect_layout(names + ["Stray.cs"])["status"], "REVIEW")

    def test_placement_in_single_project(self):
        names = ["App.csproj", "Program.cs", "_project/src/UI/Badge.cs", "_project/tests/UI/BadgeTests.cs"]
        self.assertEqual(inspect_layout(names)["status"], "PASS")
        for addition in ("Stray.cs", "_project/src/Extra.cs", "_project/src/UI/OtherTests.cs"):
            self.assertEqual(inspect_layout(names + [addition])["status"], "REVIEW")
        self.assertEqual(inspect_layout(["App.csproj", "Program.cs", "App.cs"])["status"], "PASS")
        self.assertEqual(inspect_layout(["src/Program.cs", "Stray.cs"])["status"], "REVIEW")
        self.assertEqual(inspect_layout(["src/Program.cs", "src/App.cs"])["status"], "PASS")
        self.assertEqual(inspect_layout(["obj/App.cs", "App.designer.cs"])["status"], "REVIEW")
