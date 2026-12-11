"""Drive the workbench CLI through four intents in disposable repositories."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


CLI = Path(__file__).resolve().parents[1] / 'skills/workbench/cli.py'


class RoutingJourney(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='routing-journey-')
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.root = self.base / 'ledger'
        self.sibling = self.base / 'ledger-archive'
        for root, marker in ((self.root, 'live'), (self.sibling, 'archive')):
            for path, content in {
                'README.md': f'Ledger {marker}.\n',
                'src/ledger.py': f"invoice_marker = '{marker}'\n",
                'tests/test_ledger.py': 'import unittest\nclass LedgerTest(unittest.TestCase):\n def test_ok(self): self.assertEqual(1, 1)\n',
            }.items():
                file = root / path
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_text(content, encoding='utf-8')

    def invoke(self, intent, *extra, expected=0):
        command = [sys.executable, '-B', str(CLI), '--root', str(self.root), '--intent', intent,
                   '--request', 'Inspect invoice handling.', *extra]
        run = subprocess.run(command, text=True, capture_output=True)
        self.assertEqual(run.returncode, expected, run.stderr)
        return json.loads(run.stdout) if run.stdout else run.stderr

    def test_four_intents_preserve_target_and_boundaries(self):
        before = {p.relative_to(self.root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                  for p in self.root.rglob('*') if p.is_file()}
        investigation = self.invoke('investigate', '--query', 'invoice_marker', '--effect', 'read')
        self.assertEqual(investigation['status'], 'findings')
        self.assertEqual(investigation['findings'][0]['excerpt'], "invoice_marker = 'live'")
        self.assertEqual(investigation['handoff']['target'], str(self.root))
        self.assertNotIn('execute-scope', investigation['steps'])
        self.assertIn('read-only', self.invoke('investigate', '--query', 'invoice_marker', '--effect', 'write', expected=2))
        prepared = self.invoke('prepare', '--effect', 'read')
        self.assertEqual(prepared['guidance']['code'], ['src/ledger.py'])
        command = prepared['guidance']['commands'][0]['command']
        self.assertEqual(command, 'python -m unittest discover -s tests')
        checked = subprocess.run([sys.executable, '-B', '-m', 'unittest', 'discover', '-s', 'tests'],
                                 cwd=self.root, text=True, capture_output=True)
        self.assertEqual(checked.returncode, 0, checked.stderr)
        after = {p.relative_to(self.root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                 for p in self.root.rglob('*') if p.is_file()}
        self.assertEqual(before, after)
        folder = self.root / 'docs/specs/alpha'
        folder.mkdir(parents=True)
        plan = {'tasks': [dict(id='blocked', status='pending', depends_on=[{'task': 'unknown'}]),
                          dict(id='ready', status='pending', depends_on=[])]}
        (folder / 'tasks.json').write_text(json.dumps(plan), encoding='utf-8')
        implementation = self.invoke('implement', '--effect', 'read', '--effect', 'write',
                                     '--obligation', 'QA-42', '--evidence-ref', 'result-1',
                                     '--tasks-file', 'docs/specs/alpha/tasks.json',
                                     '--priority', 'blocked', '--priority', 'ready')
        self.assertEqual(implementation['selected_task'], 'ready')
        self.assertEqual(implementation['handoff']['target'], str(self.root))
        self.assertEqual(implementation['handoff']['obligations'], ['QA-42'])
        self.assertEqual(implementation['handoff']['evidence_refs'], ['result-1'])
        self.assertIn('qa-scope:check', implementation['validation'])
        self.assertIn('review-scope', implementation['validation'])
        denied = self.invoke('implement', '--effect', 'deploy', '--tasks-file', 'docs/specs/alpha/tasks.json')
        self.assertEqual(denied['status'], 'authorization_required')
        self.assertNotIn('execute-scope', denied['steps'])
        other = self.root / 'docs/specs/alpine'
        other.mkdir()
        (other / 'tasks.json').write_text(json.dumps({'tasks': [{'id': 'T2', 'status': 'in_progress'}]}))
        resumed = self.invoke('resume', '--effect', 'read')
        self.assertEqual(resumed['change_id'], 'alpine')
        plan['tasks'][0]['status'] = 'in_progress'
        (folder / 'tasks.json').write_text(json.dumps(plan))
        ambiguous = self.invoke('resume', '--effect', 'read')
        self.assertEqual(set(ambiguous['changes']), {'alpha', 'alpine'})
        self.assertEqual(ambiguous['status'], 'ambiguous')
        print(json.dumps({'case': 'four-intents', 'dispatches': investigation['steps'],
                          'target_id': investigation['handoff']['target'],
                          'allowed_effects': implementation['handoff']['authorized_effects'],
                          'produced_paths': prepared['guidance'], 'selected_task': implementation['selected_task'],
                          'example_exit': checked.returncode, 'resume_ambiguity': ambiguous['changes']}))


if __name__ == '__main__':
    unittest.main()
