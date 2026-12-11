"""Check workbench state isolation and candidate identity."""
import importlib.util
import json
from pathlib import Path
import shutil
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / 'skills/workbench/state.py'
QA = ROOT / 'skills/qa-scope/contract.py'


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def state(test):
    test.assertTrue(STATE.is_file(), 'The checkout state resolver is missing')
    return load(STATE, 'workbench_state')


class WorkbenchPaths(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='workbench-paths-')
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.root = self.base / 'project'
        self.root.mkdir()
        (self.root / 'README.md').write_text('Distributed instructions.\n', encoding='utf-8')
        self.folder = self.root / 'docs/specs/change'
        self.folder.mkdir(parents=True)
        (self.folder / 'SCOPE.md').write_text('A1 Example.\n', encoding='utf-8')
        self.qa = load(QA, 'qa_paths')

    def candidate(self):
        return self.qa.candidate_id(self.root, self.folder, {'tasks': []})

    def test_prepared_state_growth_does_not_change_candidate(self):
        local = self.root / '.project-agent'
        (local / 'work').mkdir(parents=True)
        (local / 'identity.json').write_text(json.dumps({'version': 1, 'project_root': str(self.root), 'git_dir': None}))
        before = self.candidate()
        (local / 'work/events.json').write_text('{"event":1}', encoding='utf-8')
        self.assertEqual(self.candidate(), before)
        (self.root / 'README.md').write_text('Changed distributed instructions.\n', encoding='utf-8')
        self.assertNotEqual(self.candidate(), before)

    def test_prepare_keeps_map_and_work_separate_with_legacy_paths(self):
        api = state(self)
        with self.assertRaises(PermissionError):
            api.prepare(self.root, authorized=False)
        paths = api.prepare(self.root, authorized=True)
        self.assertEqual(paths['map'], self.root / '.project-agent/map/graph.sqlite')
        self.assertEqual(paths['work'], self.root / '.project-agent/work/workbench.sqlite')
        self.assertIn('/.project-agent/', (self.root / '.gitignore').read_text(encoding='utf-8'))
        legacy = api.paths(self.root, mode='legacy')
        self.assertEqual(legacy['map'], self.root / '.project-mapper/graph.sqlite')
        self.assertEqual(legacy['work'], self.root / 'docs/specs')

    def test_copied_state_cannot_be_reused_in_another_checkout(self):
        api = state(self)
        api.prepare(self.root, authorized=True)
        other = self.base / 'other'
        other.mkdir()
        shutil.copytree(self.root / '.project-agent', other / '.project-agent')
        with self.assertRaises(ValueError):
            api.paths(other, mode='local')

    def test_path_traversal_and_state_symlink_are_rejected(self):
        api = state(self)
        with self.assertRaises(ValueError):
            api.paths(self.root, mode='local', change_id='../other')
        target = self.base / 'outside'
        target.mkdir()
        (self.root / '.project-agent').symlink_to(target, target_is_directory=True)
        with self.assertRaises(ValueError):
            api.prepare(self.root, authorized=True)


if __name__ == '__main__':
    unittest.main()
