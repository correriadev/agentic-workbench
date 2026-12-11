"""Check checkout-local state against disposable Git worktrees and real mapper/QA code."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
MAPPER = ROOT / 'skills/project-mapper/scripts/project_mapper.py'


def load(file, name):
    spec = importlib.util.spec_from_file_location(name, file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


STATE = load(ROOT / 'skills/workbench/state.py', 'journey_state')
QA = load(ROOT / 'skills/qa-scope/contract.py', 'journey_qa')


class StateJourney(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='state-journey-')
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.root = self.base / 'checkout'
        self.root.mkdir()
        self.env = dict(os.environ, GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull,
                        GIT_OPTIONAL_LOCKS='0', PYTHONDONTWRITEBYTECODE='1')
        self.git(self.root, 'init', '-q')
        for path, content in {'.gitignore': '*.pyc\n', 'README.md': 'Stable guidance.\n',
                              'src/app.py': 'def entry():\n    return 1\n'}.items():
            file = self.root / path
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(content, encoding='utf-8')
        self.git(self.root, 'add', '--', '.gitignore', 'README.md', 'src/app.py')
        self.git(self.root, '-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.test',
                 '-c', 'commit.gpgsign=false', 'commit', '-qm', 'fixture')

    def git(self, root, *args, expected=0):
        result = subprocess.run(['git', '-C', str(root), *args], env=self.env, capture_output=True, text=True)
        self.assertEqual(result.returncode, expected, result.stderr)
        return result

    def candidate(self, root):
        folder = root / 'docs/specs/paths'
        folder.mkdir(parents=True, exist_ok=True)
        return QA.candidate_id(root, folder, {'tasks': []})

    def test_worktrees_map_rebuild_and_candidate_boundary(self):
        other = self.base / 'checkout-other'
        self.git(self.root, 'worktree', 'add', '--detach', str(other))
        first = STATE.prepare(self.root, authorized=True)
        second = STATE.prepare(other, authorized=True)
        identities = [json.loads((root / '.project-agent/identity.json').read_text()) for root in (self.root, other)]
        self.assertNotEqual(identities[0]['git_dir'], identities[1]['git_dir'])
        self.assertNotEqual(first['root'], second['root'])
        history = first['work'].parent / 'events.json'
        history.write_text('{"event":1}', encoding='utf-8')
        self.git(self.root, 'check-ignore', '-q', '.project-agent/work/events.json')
        before = self.candidate(self.root)
        history.write_text('{"event":2}', encoding='utf-8')
        self.assertEqual(self.candidate(self.root), before)
        command = [sys.executable, '-B', str(MAPPER), str(self.root), '--state-root', 'local', 'map', '--worktree']
        built = subprocess.run(command, env=self.env, capture_output=True, text=True)
        self.assertEqual(built.returncode, 0, built.stderr)
        self.assertTrue(first['map'].is_file())
        rebuilt = subprocess.run(command, env=self.env, capture_output=True, text=True)
        self.assertEqual(rebuilt.returncode, 0, rebuilt.stderr)
        self.assertEqual(history.read_text(encoding='utf-8'), '{"event":2}')
        self.assertEqual(self.candidate(self.root), before)
        (self.root / 'README.md').write_text('Changed distributed guidance.\n', encoding='utf-8')
        after_guide = self.candidate(self.root)
        self.assertNotEqual(after_guide, before)
        copied = self.base / 'copied-checkout'
        copied.mkdir()
        shutil.copytree(first['root'], copied / '.project-agent')
        with self.assertRaises(ValueError):
            STATE.paths(copied, mode='local')
        print(json.dumps({'case': 'worktree-isolation', 'ignore_result': True,
                          'checkout_identity': identities, 'candidate_digest': before,
                          'candidate_after_guide': after_guide, 'preserved_history': history.read_text(),
                          'map_path': str(first['map']), 'map_rebuild_exit': rebuilt.returncode}))

    def test_tracked_state_conflict_is_reported_without_deletion(self):
        conflict = self.root / '.project-agent/work/existing.txt'
        conflict.parent.mkdir(parents=True)
        conflict.write_text('preserve me', encoding='utf-8')
        self.git(self.root, 'add', '-f', '--', '.project-agent/work/existing.txt')
        before_ignore = (self.root / '.gitignore').read_text(encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'Tracked state paths'):
            STATE.prepare(self.root, authorized=True)
        self.assertEqual(conflict.read_text(encoding='utf-8'), 'preserve me')
        self.assertEqual((self.root / '.gitignore').read_text(encoding='utf-8'), before_ignore)
        marker = self.root / '.project-agent/identity.json'
        marker.write_text(json.dumps({'version': 1, 'project_root': str(self.root),
                                      'git_dir': str((self.root / '.git').resolve())}))
        with self.assertRaisesRegex(ValueError, 'Tracked local state'):
            self.candidate(self.root)
        sys.path.insert(0, str(ROOT / 'skills/project-mapper/scripts'))
        try:
            from scan_files import inventory
            entries = inventory(self.root)['entries']
        finally:
            sys.path.pop(0)
        row = next(item for item in entries if item['path'] == '.project-agent/work/existing.txt')
        self.assertEqual(row['status'], 'blocked')
        print(json.dumps({'case': 'tracked-conflict', 'tracked_path': row['path'],
                          'mapper_status': row['status'], 'preserved': conflict.read_text()}))


if __name__ == '__main__':
    unittest.main()
