"""Behavior checks for documentation impact and explicit dispositions."""
import importlib.util
from pathlib import Path
import tempfile
import unittest


MODULE = Path(__file__).resolve().parents[1] / 'skills/workbench/documentation.py'


def load_documentation(test):
    test.assertTrue(MODULE.is_file(), 'The documentation inventory entry point is missing')
    spec = importlib.util.spec_from_file_location('workbench_documentation', MODULE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class DocumentationImpact(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.contents = {
            'README.md': 'Human-maintained introduction.\n',
            'docs/adr/guides/nested.md': 'Run tool --old-value.\n',
            'docs/adr/guides/current.md': 'The option is --new-value.\n',
            'docs/adr/guides/prefix.md': 'The option is --old-value-next.\n',
            'docs/adr/guides/unrelated.md': 'Keep this local guidance.\n',
            'feature/AGENTS.md': 'Use --old-value; retain shared conventions.\n',
            'feature/CLAUDE.md': 'Keep Claude-specific guidance.\n',
            'docs/adr/guides/untracked.md': 'An ignored note says --old-value.\n',
        }
        for path, value in self.contents.items():
            target = self.root / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(value, encoding='utf-8')
        self.tracked = list(self.contents)[:-1]

    def test_rename_finds_old_and_new_names_in_tracked_guidance(self):
        documentation = load_documentation(self)
        report = documentation.inventory(self.root, self.tracked,
                                         old_names=['--old-value'], new_names=['--new-value', '--old-value-next'])
        surfaces = {entry['path']: entry for entry in report['surfaces']}
        self.assertEqual(set(surfaces), set(self.tracked))
        self.assertEqual(surfaces['docs/adr/guides/nested.md']['old_names'], ['--old-value'])
        self.assertEqual(surfaces['docs/adr/guides/current.md']['new_names'], ['--new-value'])
        self.assertEqual(surfaces['docs/adr/guides/prefix.md']['old_names'], [])
        self.assertEqual(surfaces['docs/adr/guides/prefix.md']['new_names'], ['--old-value-next'])
        self.assertEqual(surfaces['docs/adr/guides/nested.md']['owner'], 'project-mapper')
        self.assertEqual(surfaces['feature/AGENTS.md']['owner'], 'orchestrator')
        self.assertEqual(surfaces['feature/CLAUDE.md']['owner'], 'orchestrator')
        self.assertEqual(surfaces['docs/adr/guides/nested.md']['status'], 'unresolved')
        self.assertNotIn('docs/adr/guides/untracked.md', surfaces)
        for path, before in self.contents.items():
            self.assertEqual((self.root / path).read_text(encoding='utf-8'), before)

    def test_private_refactor_records_evidence_without_editing_guide(self):
        documentation = load_documentation(self)
        report = documentation.inventory(self.root, self.tracked, old_names=[], new_names=[])
        path = 'docs/adr/guides/unrelated.md'
        before = (self.root / path).read_bytes()
        documentation.set_disposition(report, path, status='already_accurate',
                                      reason='The helper refactor preserves public behavior.',
                                      evidence=['src/example.py:20'])
        surfaces = {item['path']: item for item in report['surfaces']}
        self.assertIn(path, surfaces, 'The unchanged guide still needs a disposition')
        surface = surfaces[path]
        self.assertEqual(surface['status'], 'already_accurate')
        self.assertEqual(surface['evidence'], ['src/example.py:20'])
        self.assertEqual((self.root / path).read_bytes(), before)
        with self.assertRaises(ValueError):
            documentation.set_disposition(report, path, status='updated', reason='updated', evidence=[])

    def test_inventory_rejects_paths_outside_checkout_and_symlinks(self):
        documentation = load_documentation(self)
        with self.assertRaises(ValueError):
            documentation.inventory(self.root, ['../README.md'], old_names=[], new_names=[])
        link = self.root / 'docs/linked.md'
        link.symlink_to(self.root / 'README.md')
        with self.assertRaises(ValueError):
            documentation.inventory(self.root, ['docs/linked.md'], old_names=[], new_names=[])


if __name__ == '__main__':
    unittest.main()
