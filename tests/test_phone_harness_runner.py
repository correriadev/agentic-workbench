"""Verify the upstream suite runs from the committed subtree in a disposable checkout."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


RUNNER = Path(__file__).resolve().parents[1] / "scripts" / "test_phone_harness.py"
PROBE = '''import json, os, pathlib, sys, unittest
import phone_harness

class Probe(unittest.TestCase):
    def test_checkout(self):
        root = pathlib.Path.cwd()
        pathlib.Path(os.environ["WORKBENCH_TEST_PROBE"]).write_text(json.dumps({
            "root": str(root), "git": (root / ".git").is_dir(),
            "source": str(pathlib.Path(phone_harness.__file__).resolve()),
            "python": sys.executable,
            "telemetry": os.environ.get("PHONE_HARNESS_TELEMETRY"),
            "updates": os.environ.get("PHONE_HARNESS_NO_UPDATE_CHECK"),
        }))
        self.assertNotIn("WORKBENCH_TEST_FAIL", os.environ)

    @unittest.skip("fixture backend unavailable")
    def test_optional_backend(self):
        pass
'''


class PhoneHarnessRunner(unittest.TestCase):
    def setUp(self):
        self.assertTrue(RUNNER.is_file(), "Committed-component test runner is not implemented")
        temporary = tempfile.TemporaryDirectory(prefix="workbench-phone-suite-test-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.repo = self.root / "workbench with spaces"
        self.component = self.repo / "components" / "phone-harness"
        (self.component / "tests").mkdir(parents=True)
        (self.component / "src" / "phone_harness").mkdir(parents=True)
        (self.component / "src" / "phone_harness" / "__init__.py").write_text("")
        (self.component / "tests" / "test_probe.py").write_text(PROBE)
        script = self.repo / "scripts" / RUNNER.name
        script.parent.mkdir()
        shutil.copyfile(RUNNER, script)
        self.script = script
        self.probe = self.root / "probe.json"
        self.env = {**os.environ, "WORKBENCH_TEST_PROBE": str(self.probe),
                    "PHONE_HARNESS_TELEMETRY": "1", "PHONE_HARNESS_NO_UPDATE_CHECK": "0"}
        self.env.pop("WORKBENCH_TEST_FAIL", None)
        self.git("init", "-q")
        self.git("add", ".")
        self.git("-c", "user.name=Workbench Test", "-c", "user.email=test@example.invalid",
                 "-c", "commit.gpgsign=false", "commit", "-qm", "fixture")

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.repo, check=True, capture_output=True)

    def invoke(self):
        return subprocess.run([sys.executable, str(self.script)], cwd=self.root,
                              env=self.env, text=True, capture_output=True, timeout=20)

    def test_committed_source_runs_in_temporary_git_checkout_and_is_cleaned_up(self):
        # Neither unrelated Workbench changes nor untracked component files belong to HEAD.
        self.script.write_text(self.script.read_text() + "\n# unrelated worktree edit\n")
        (self.component / "tests" / "test_untracked.py").write_text("raise RuntimeError('uncommitted')")
        shadow = self.root / "phone_harness"
        shadow.mkdir()
        (shadow / "__init__.py").write_text("raise RuntimeError('wrong source')")
        self.env["PYTHONPATH"] = str(self.root)
        result = self.invoke()
        self.assertEqual(result.returncode, 0, result.stderr)
        probe = json.loads(self.probe.read_text())
        exported = Path(probe["root"])
        self.assertNotEqual(exported, self.component)
        self.assertTrue(probe["git"])
        self.assertEqual(Path(probe["source"]), exported / "src" / "phone_harness" / "__init__.py")
        self.assertEqual(probe["python"], sys.executable)
        self.assertEqual((probe["telemetry"], probe["updates"]), ("0", "1"))
        self.assertFalse(exported.exists())
        self.assertFalse((self.component / ".git").exists())
        self.assertIn("fixture backend unavailable", result.stderr)

    def test_refuses_tracked_uncommitted_component_changes(self):
        tracked = self.component / "tests" / "test_probe.py"
        tracked.write_text(PROBE + "\n# uncommitted candidate\n")
        for staged in (False, True):
            with self.subTest(staged=staged):
                if staged:
                    self.git("add", str(tracked))
                result = self.invoke()
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn("Commit the component candidate first", result.stderr)
                self.assertFalse(self.probe.exists())

    def test_forwards_suite_failure_and_still_removes_temporary_checkout(self):
        self.env["WORKBENCH_TEST_FAIL"] = "1"
        result = self.invoke()
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("FAILED", result.stderr)
        self.assertFalse(Path(json.loads(self.probe.read_text())["root"]).exists())


if __name__ == "__main__":
    unittest.main()
