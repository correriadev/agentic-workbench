"""Verify the Workbench's integration guides and pinned runtime references."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / 'scripts' / 'check_upstreams.py'
URL = 'https://github.com/example/phone-demo.git'
FORK = 'https://github.com/correriadev/phone-demo.git'
PREFIX = 'runtimes/phone-demo'
GUIDE = 'components/phone-demo/README.md'
PIN = 'a' * 40


@unittest.skipUnless(shutil.which('git'), 'Git is required')
class ComponentPins(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.git(self.root, 'init', '-q')
        self.modules = self.root / '.gitmodules'
        self.modules.write_text(
            f'[submodule "{PREFIX}"]\n'
            f'    path = {PREFIX}\n    url = {FORK}\n'
            '    shallow = true\n    fetchRecurseSubmodules = false\n',
            encoding='utf-8',
        )
        registry = self.root / 'upstreams/sources.json'
        registry.parent.mkdir()
        registry.write_text(json.dumps({'version': 2, 'components': [
            {'id': 'phone-demo', 'prefix': PREFIX, 'url': URL, 'fork': FORK, 'ref': 'refs/heads/main'}
        ]}), encoding='utf-8')
        guide = self.root / GUIDE
        guide.parent.mkdir(parents=True)
        guide.write_text('# Phone demo\n', encoding='utf-8')
        self.git(self.root, 'add', '--', GUIDE)
        self.stage_pin(PIN)

    def git(self, cwd, *args):
        return subprocess.check_output(['git', '-C', str(cwd), *args], text=True).strip()

    def stage_pin(self, commit):
        self.git(self.root, 'update-index', '--add', '--cacheinfo', f'160000,{commit},{PREFIX}')

    def run_check(self, ok=True):
        result = subprocess.run([sys.executable, str(SCRIPT), '--root', str(self.root)],
                                capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode == 0, ok, result.stdout + result.stderr)
        return result

    def test_pin_is_verified_without_fetching_or_initializing_source(self):
        result = json.loads(self.run_check().stdout)[0]
        self.assertEqual(result['pin'], PIN)
        self.assertEqual(result['fork'], FORK)
        self.assertFalse(result['initialized'])
        self.assertFalse((self.root / PREFIX).exists())

    def test_copied_runtime_file_is_rejected(self):
        copied = self.root / 'runtimes/copied/runtime.py'
        copied.parent.mkdir(parents=True)
        copied.write_text('pass\n', encoding='utf-8')
        self.git(self.root, 'add', '--', str(copied))
        self.assertIn('expected one resolved Git entry with mode 160000', self.run_check(ok=False).stderr)

    def test_component_directory_only_accepts_its_readme(self):
        extra = (self.root / GUIDE).with_name('extra.md')
        extra.write_text('# Extra\n', encoding='utf-8')
        self.git(self.root, 'add', '--', str(extra))
        self.assertIn('exactly one README.md per registered fork', self.run_check(ok=False).stderr)

    def test_submodule_url_must_match_the_registered_fork(self):
        self.modules.write_text(self.modules.read_text().replace(FORK, URL), encoding='utf-8')
        self.assertIn('must agree', self.run_check(ok=False).stderr)

    def test_initialized_checkout_must_match_pin_and_tracked_source(self):
        checkout = self.root / PREFIX
        checkout.mkdir(parents=True)
        self.git(checkout, 'init', '-q')
        item = checkout / 'file.txt'
        item.write_text('approved\n', encoding='utf-8')
        self.git(checkout, 'add', 'file.txt')
        self.git(checkout, '-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.com',
                 'commit', '-qm', 'fixture')
        self.assertIn('differs from the pinned commit', self.run_check(ok=False).stderr)
        self.stage_pin(self.git(checkout, 'rev-parse', 'HEAD'))
        self.assertTrue(json.loads(self.run_check().stdout)[0]['initialized'])
        item.write_text('local change\n', encoding='utf-8')
        self.assertIn('has local changes', self.run_check(ok=False).stderr)


if __name__ == '__main__':
    unittest.main()
