"""Verify the workbench entry preserves intent, target, and authorized effects."""
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest


ENTRY = Path(__file__).resolve().parents[1] / 'skills/workbench/cli.py'


def workbench(test):
    test.assertTrue(ENTRY.is_file(), 'The workbench routing entry point is missing')
    spec = importlib.util.spec_from_file_location('workbench_cli', ENTRY)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Routing(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='routing-')
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve() / 'ledger'
        self.root.mkdir()
        for path, value in {'README.md': 'Ledger project.\n', 'src/ledger.py': 'def reconcile_invoice():\n    pass\n',
                            'tests/test_ledger.py': 'import unittest\n'}.items():
            file = self.root / path
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(value, encoding='utf-8')

    def route(self, intent, **kwargs):
        return workbench(self).route(intent=intent, root=self.root, request='Inspect invoice reconciliation.',
                                     effects=['read'], obligations=['QA-1'], evidence_refs=['evidence-1'], **kwargs)

    def test_read_only_investigation_finds_source_without_a_builder(self):
        result = self.route('investigate', query='reconcile_invoice')
        self.assertEqual(result['status'], 'findings')
        self.assertEqual(result['findings'][0]['path'], 'src/ledger.py')
        self.assertNotIn('execute-scope', result['steps'])
        self.assertEqual(result['handoff']['authorized_effects'], ['read'])
        with self.assertRaises(ValueError):
            workbench(self).route(intent='investigate', root=self.root, request='Read only',
                                  effects=['write'], obligations=[], evidence_refs=[], query='invoice')

    def test_prepare_discovers_representative_code_and_test_guidance(self):
        result = self.route('prepare')
        self.assertIn('README.md', result['guidance']['documents'])
        self.assertIn('src/ledger.py', result['guidance']['code'])
        self.assertIn('tests/test_ledger.py', result['guidance']['tests'])
        self.assertTrue(result['guidance']['commands'])
        self.assertEqual(result['handoff']['target'], str(self.root))

    def test_implementation_selects_ready_priority_and_keeps_independent_qa(self):
        tasks = [dict(id='blocked', status='pending', depends_on=[{'task': 'unfinished'}]),
                 dict(id='ready', status='pending', depends_on=[{'task': 'done'}]),
                 dict(id='unfinished', status='pending', depends_on=[]),
                 dict(id='done', status='completed', depends_on=[])]
        result = self.route('implement', tasks=tasks, priorities=['blocked', 'ready', 'unfinished'])
        self.assertEqual(result['selected_task'], 'ready')
        self.assertEqual(result['handoff']['target'], str(self.root))
        self.assertEqual(result['handoff']['request_excerpt'], 'Inspect invoice reconciliation.')
        self.assertEqual(result['handoff']['obligations'], ['QA-1'])
        self.assertEqual(result['handoff']['evidence_refs'], ['evidence-1'])
        self.assertIn('qa-scope:check', result['validation'])
        self.assertIn('review-scope', result['validation'])

    def test_resume_selects_one_active_change_or_reports_ambiguity(self):
        for name in ('alpha', 'alpine'):
            folder = self.root / 'docs/specs' / name
            folder.mkdir(parents=True)
            (folder / 'tasks.json').write_text(json.dumps({'tasks': [{'id': 'T1', 'status': 'in_progress'}]}))
        result = self.route('resume')
        self.assertEqual(result['status'], 'ambiguous')
        self.assertEqual(set(result['changes']), {'alpha', 'alpine'})
        other = self.root / 'docs/specs/alpine/tasks.json'
        other.write_text(json.dumps({'tasks': [{'id': 'T1', 'status': 'completed'}]}))
        result = self.route('resume')
        self.assertEqual(result['change_id'], 'alpha')

    def test_binary_investigation_records_identity_without_construction(self):
        artifact = self.root / 'device.bin'
        artifact.write_bytes(b'firmware')
        result = self.route('investigate', target_kind='artifact', target=str(artifact))
        self.assertEqual(result['steps'], ['inspect-artifact'])
        self.assertEqual(result['status'], 'needs_more_evidence')
        self.assertEqual(result['artifact_sha256'], hashlib.sha256(artifact.read_bytes()).hexdigest())
        self.assertEqual(result['handoff']['target'], str(artifact))
        self.assertNotIn('execute-scope', result['steps'])


if __name__ == '__main__':
    unittest.main()
