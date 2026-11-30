"""Check the shipped 100x package outside the Workbench checkout."""
import json
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
COMPONENT = ROOT / 'components/100x'


@unittest.skipUnless((COMPONENT / 'package.json').is_file() and shutil.which('npm') and shutil.which('node'),
                     'Initialize 100x and install Node.js and npm')
class Packaged100x(unittest.TestCase):
    def test_packed_cli_uses_its_bundled_qa_and_tracks_source_identity(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            packed = subprocess.run(['npm', 'pack', '--json', '--ignore-scripts', '--pack-destination', str(root)],
                                    cwd=COMPONENT, capture_output=True, text=True, timeout=60)
            self.assertEqual(packed.returncode, 0, packed.stderr)
            archive = root / json.loads(packed.stdout)[0]['filename']
            with tarfile.open(archive, 'r:gz') as package:
                package.extractall(root / 'installed', filter='data')
            cli = root / 'installed/package/bin/100x.mjs'
            source = root / 'source'
            change = source / 'docs/specs/example'
            change.mkdir(parents=True)
            (source / 'app.py').write_text('value = 1\n')
            def candidate(project):
                folder = project / 'docs/specs/example'
                result = subprocess.run(['node', str(cli), 'workbench', 'qa', str(folder), 'candidate',
                                         '--project-root', str(project)], capture_output=True, text=True, timeout=30)
                self.assertEqual(result.returncode, 0, result.stderr)
                return json.loads(result.stdout)['candidate']
            first = candidate(source)
            moved = root / 'moved'
            shutil.copytree(source, moved)
            self.assertEqual(candidate(moved), first)
            (moved / 'app.py').write_text('value = 2\n')
            self.assertNotEqual(candidate(moved), first)


if __name__ == '__main__':
    unittest.main()
