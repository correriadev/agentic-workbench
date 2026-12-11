"""Exercise guidance reconciliation in disposable, filesystem-only project fixtures."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest


MODULE = Path(__file__).resolve().parents[1] / 'skills/workbench/documentation.py'
spec = importlib.util.spec_from_file_location('documentation_journey', MODULE)
documentation = importlib.util.module_from_spec(spec)
spec.loader.exec_module(documentation)


class DocumentationJourney(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='documentation-fixture-')
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.originals = {
            'README.md': 'Maintainer-owned introduction.\n',
            'docs/adr/guides/nested.md': 'Use tool --old-flag.\nKeep the troubleshooting note.\n',
            'docs/adr/guides/other.md': 'Unrelated guide.\n',
            'feature/AGENTS.md': 'Shared convention for --old-flag.\nKeep the team instruction.\n',
            'feature/CLAUDE.md': 'Keep this provider-specific instruction.\n',
            'src/tool.py': 'PUBLIC_FLAG = "--new-flag"\n',
        }
        for path, content in self.originals.items():
            file = self.root / path
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(content, encoding='utf-8')
        self.tracked = list(self.originals)

    def test_public_rename_and_preservation(self):
        initial = documentation.inventory(self.root, self.tracked,
                                          old_names=['--old-flag'], new_names=['--new-flag'])
        affected = {item['path']: item['owner'] for item in initial['surfaces'] if item['old_names']}
        self.assertEqual(affected, {'docs/adr/guides/nested.md': 'project-mapper',
                                    'feature/AGENTS.md': 'orchestrator'})
        for path in affected:
            file = self.root / path
            file.write_text(file.read_text(encoding='utf-8').replace('--old-flag', '--new-flag'),
                            encoding='utf-8')
        final = documentation.inventory(self.root, self.tracked,
                                        old_names=['--old-flag'], new_names=['--new-flag'])
        for item in final['surfaces']:
            self.assertEqual(item['old_names'], [])
            documentation.set_disposition(final, item['path'],
                status='updated' if item['path'] in affected else 'already_accurate',
                reason='Reviewed against the public flag and retained local guidance.',
                evidence=['src/tool.py:1'])
        self.assertIn('Keep the troubleshooting note.', (self.root / 'docs/adr/guides/nested.md').read_text())
        self.assertIn('Keep the team instruction.', (self.root / 'feature/AGENTS.md').read_text())
        untouched = ['README.md', 'docs/adr/guides/other.md', 'feature/CLAUDE.md']
        for path in untouched:
            self.assertEqual((self.root / path).read_text(encoding='utf-8'), self.originals[path])
        print(json.dumps({'case': 'public-rename', 'affected_paths': affected,
                          'dispositions': {item['path']: item['status'] for item in final['surfaces']},
                          'untouched_files': untouched}, sort_keys=True))

    def test_private_refactor_needs_no_guidance_edit(self):
        before = {path: (self.root / path).read_bytes() for path in self.tracked if path != 'src/tool.py'}
        report = documentation.inventory(self.root, self.tracked, old_names=[], new_names=[])
        for item in report['surfaces']:
            documentation.set_disposition(report, item['path'], status='already_accurate',
                reason='The private refactor leaves the public option unchanged.', evidence=['src/tool.py:1'])
        changed = [path for path, content in before.items() if (self.root / path).read_bytes() != content]
        self.assertEqual(changed, [])
        self.assertTrue(all(item['evidence'] for item in report['surfaces']))
        print(json.dumps({'case': 'private-refactor', 'documentation_edits': changed,
                          'dispositions': {item['path']: item['status'] for item in report['surfaces']},
                          'evidence': 'src/tool.py:1'}, sort_keys=True))


if __name__ == '__main__':
    unittest.main()
