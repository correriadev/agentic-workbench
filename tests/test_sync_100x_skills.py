"""Verify the installed 100x copy is derived from Workbench skill sources."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'scripts/sync_100x_skills.py'
SKILLS = ('project-mapper', 'new-scope', 'execute-scope', 'qa-scope')


class GeneratedSkills(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for skill in SKILLS:
            shutil.copytree(ROOT / 'skills' / skill, self.root / 'skills' / skill,
                            ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
        self.checkout = self.root / '100x-fork'
        (self.checkout / 'skills').mkdir(parents=True)
        (self.checkout / 'package.json').write_text(json.dumps({
            'name': '100x-engineer-skill',
            'version': '0.1.1',
            'repository': {'url': 'git+https://github.com/correriadev/100x-engineer-skill.git'},
        }), encoding='utf-8')

    def sync(self, *args, ok=True, explicit=True):
        command = [sys.executable, '-B', str(SCRIPT), '--root', str(self.root)]
        if explicit:
            command += ['--checkout', str(self.checkout)]
        result = subprocess.run([*command, *args], capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode == 0, ok, result.stdout + result.stderr)
        return result

    def test_drift_is_detected_and_regenerated_from_the_canonical_skill(self):
        self.sync()
        self.sync('--check')
        source = self.root / 'skills/qa-scope/contract.py'
        output = self.checkout / 'skills/qa-scope/contract.py'
        original = source.read_bytes()
        output.write_text('unreviewed local edit')
        self.assertIn('qa-scope/contract.py', self.sync('--check', ok=False).stdout)
        self.assertEqual(source.read_bytes(), original)
        self.sync()
        self.assertEqual(output.read_bytes(), original)
        self.sync('--check')

    def test_default_command_only_checks_the_pinned_checkout(self):
        self.sync()
        pinned = self.root / 'components/100x'
        shutil.copytree(self.checkout, pinned)
        marker = pinned / 'skills/qa-scope/SKILL.md'
        self.assertIn('https://github.com/correriadev/100x-engineer-skill',
                      marker.read_text(encoding='utf-8'))
        marker.write_text('local edit', encoding='utf-8')
        result = self.sync(explicit=False, ok=False)
        self.assertIn('qa-scope/SKILL.md', result.stdout)
        self.assertEqual(marker.read_text(encoding='utf-8'), 'local edit')

    def test_unknown_generated_file_is_preserved_for_review(self):
        self.sync()
        extra = self.checkout / 'skills/qa-scope/custom.txt'
        extra.write_text('keep')
        result = self.sync(ok=False)
        self.assertIn('Unexpected files', result.stderr)
        self.assertEqual(extra.read_text(), 'keep')

    @unittest.skipUnless(hasattr(Path, 'symlink_to'), 'symlinks unavailable')
    def test_symlinked_generated_skill_directory_is_rejected(self):
        output = self.checkout / 'skills/qa-scope'
        try:
            output.symlink_to(self.root / 'skills/qa-scope', target_is_directory=True)
        except OSError as error:
            self.skipTest(f'symlink creation unavailable: {error}')
        self.assertIn('real skill directory', self.sync(ok=False).stderr)


if __name__ == '__main__':
    unittest.main()
