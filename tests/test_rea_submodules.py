"""Keep REA's nested gitlinks usable from the Workbench root."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'scripts/sync_rea_submodules.py'


class ReaSubmodules(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        subprocess.run(['git', 'init', '-q', str(self.root)], check=True)
        nested = self.root / 'components/rea'
        nested.mkdir(parents=True)
        (nested / '.gitmodules').write_text('[submodule "third_party/demo"]\n'
                                             '\tpath = third_party/demo\n'
                                             '\turl = https://github.com/example/demo.git\n')
        subprocess.run(['git', '-C', str(self.root), 'update-index', '--add', '--cacheinfo',
                        '160000,' + 'a' * 40 + ',components/rea/third_party/demo'], check=True)

    def sync(self, *args, ok=True):
        result = subprocess.run([sys.executable, '-B', str(SCRIPT), '--root', str(self.root), *args],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode == 0, ok, result.stdout + result.stderr)
        return result

    def test_projects_pins_and_preserves_unrelated_root_entries(self):
        registry = self.root / '.gitmodules'
        original = '[submodule "unrelated"]\n\tpath = unrelated\n\turl = https://github.com/example/other.git\n'
        registry.write_text(original)
        self.sync()
        self.sync('--check')
        text = registry.read_text()
        self.assertTrue(text.startswith(original))
        self.assertIn('path = components/rea/third_party/demo', text)
        status = subprocess.run(['git', '-C', str(self.root), 'submodule', 'status'],
                                capture_output=True, text=True, check=True)
        self.assertIn('-' + 'a' * 40 + ' components/rea/third_party/demo', status.stdout)
        registry.write_text(text.replace('components/rea/third_party/demo', 'components/rea/third_party/other'))
        self.assertIn('differs', self.sync('--check', ok=False).stdout)
        self.sync()
        self.assertTrue(registry.read_text().startswith(original))

    def test_rejects_a_path_that_escapes_the_component(self):
        nested = self.root / 'components/rea/.gitmodules'
        nested.write_text('[submodule "bad"]\npath = ../outside\nurl = https://github.com/example/demo.git\n')
        self.assertIn('Unsafe', self.sync(ok=False).stderr)
        self.assertFalse((self.root / '.gitmodules').exists())

    def test_registry_must_match_actual_gitlinks(self):
        subprocess.run(['git', '-C', str(self.root), 'update-index', '--force-remove',
                        'components/rea/third_party/demo'], check=True)
        self.assertIn('gitlinks', self.sync(ok=False).stderr)


if __name__ == '__main__':
    unittest.main()
