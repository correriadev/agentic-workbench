"""Exercise upstream updates against a local official-like repository."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('check_upstreams', ROOT / 'scripts/check_upstreams.py')
upstreams = importlib.util.module_from_spec(spec)
spec.loader.exec_module(upstreams)
SUBTREE = shutil.which('git-subtree') or (str(Path('/usr/lib/git-core/git-subtree'))
                                          if Path('/usr/lib/git-core/git-subtree').is_file() else None)


@unittest.skipUnless(SUBTREE and shutil.which('git'), 'git subtree is unavailable')
class UpstreamSubtree(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root / 'official'
        self.workbench = self.root / 'workbench'
        self.source.mkdir()
        self.workbench.mkdir()
        self.env = dict(os.environ, PATH=os.environ.get('PATH', '') + os.pathsep + str(Path(SUBTREE).parent))
        for repo in (self.source, self.workbench):
            self.git(repo, 'init', '-q', '-b', 'main')
            self.git(repo, 'config', 'user.name', 'Fixture')
            self.git(repo, 'config', 'user.email', 'fixture@example.invalid')
        (self.source / 'original.txt').write_text('upstream baseline\n')
        self.git(self.source, 'add', 'original.txt')
        self.git(self.source, 'commit', '-qm', 'Official baseline')
        self.git(self.workbench, 'commit', '-q', '--allow-empty', '-m', 'Workbench')
        self.git(self.workbench, 'subtree', 'add', '--prefix=components/example', '--squash',
                 str(self.source), 'main')

    def git(self, repo, *args, ok=True):
        result = subprocess.run(['git', '-C', str(repo), *args], env=self.env, capture_output=True, text=True)
        self.assertEqual(result.returncode == 0, ok, result.stdout + result.stderr)
        return result

    def test_update_preserves_local_changes_and_records_exact_official_revision(self):
        local = self.workbench / 'components/example/local.txt'
        local.write_text('workbench feature\n')
        self.git(self.workbench, 'add', 'components/example/local.txt')
        self.git(self.workbench, 'commit', '-qm', 'Local feature')
        (self.source / 'official.txt').write_text('official update\n')
        self.git(self.source, 'add', 'official.txt')
        self.git(self.source, 'commit', '-qm', 'Official update')
        revision = self.git(self.source, 'rev-parse', 'HEAD').stdout.strip()
        self.git(self.workbench, 'subtree', 'pull', '--prefix=components/example', '--squash',
                 str(self.source), 'main')
        self.assertEqual(local.read_text(), 'workbench feature\n')
        self.assertEqual((self.workbench / 'components/example/official.txt').read_text(), 'official update\n')
        self.assertEqual(upstreams.subtree_baseline(self.workbench, 'components/example'), revision)
        (self.workbench / 'upstreams').mkdir()
        registry = self.workbench / 'upstreams/sources.json'
        entry = dict(id='example', url='https://github.com/example/example.git', ref='refs/heads/main',
                     prefix='components/example', method='subtree-squash', integrated=revision, reviewed=revision)
        registry.write_text(json.dumps(dict(version=1, components=[entry])))
        self.assertEqual(upstreams.check(self.workbench)[0]['status'], 'verified')
        entry['integrated'] = '0' * 40
        registry.write_text(json.dumps(dict(version=1, components=[entry])))
        with self.assertRaisesRegex(ValueError, 'differs from subtree history'):
            upstreams.check(self.workbench)

    def test_conflicting_changes_are_not_silently_replaced(self):
        target = self.workbench / 'components/example/original.txt'
        target.write_text('local change\n')
        self.git(self.workbench, 'add', 'components/example/original.txt')
        self.git(self.workbench, 'commit', '-qm', 'Local change')
        (self.source / 'original.txt').write_text('official change\n')
        self.git(self.source, 'add', 'original.txt')
        self.git(self.source, 'commit', '-qm', 'Official change')
        self.git(self.workbench, 'subtree', 'pull', '--prefix=components/example', '--squash',
                 str(self.source), 'main', ok=False)
        self.assertIn('UU components/example/original.txt', self.git(self.workbench, 'status', '--short').stdout)

    def test_squash_parent_reconstructed_by_a_git_api_remains_updatable(self):
        # Git APIs may create the synthetic squash with the existing root as a
        # parent; its subtree metadata and tree still have to support updates.
        main = self.git(self.workbench, 'rev-parse', 'HEAD^1').stdout.strip()
        original = self.git(self.source, 'rev-parse', 'HEAD').stdout.strip()
        source_tree = self.git(self.source, 'rev-parse', 'HEAD^{tree}').stdout.strip()
        local = self.workbench / 'components/example/local.txt'
        local.write_text('local feature\n')
        self.git(self.workbench, 'add', 'components/example/local.txt')
        self.git(self.workbench, 'commit', '-qm', 'Local feature')
        final_tree = self.git(self.workbench, 'rev-parse', 'HEAD^{tree}').stdout.strip()
        message = f'Squashed source\n\ngit-subtree-dir: components/example\ngit-subtree-split: {original}'
        squash = self.git(self.workbench, 'commit-tree', source_tree, '-p', main, '-m', message).stdout.strip()
        reconstructed = self.git(self.workbench, 'commit-tree', final_tree, '-p', main, '-p', squash,
                                 '-m', 'Reconstructed subtree history').stdout.strip()
        self.git(self.workbench, 'switch', '-c', 'reconstructed', reconstructed)
        (self.source / 'new.txt').write_text('upstream\n')
        self.git(self.source, 'add', 'new.txt')
        self.git(self.source, 'commit', '-qm', 'Official update')
        self.git(self.workbench, 'subtree', 'pull', '--prefix=components/example', '--squash',
                 str(self.source), 'main')
        self.assertEqual(local.read_text(), 'local feature\n')
        self.assertEqual((self.workbench / 'components/example/new.txt').read_text(), 'upstream\n')


if __name__ == '__main__':
    unittest.main()
