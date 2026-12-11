"""Exercise shared run transitions through independent Workbench CLI processes."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / 'skills/workbench/cli.py'


class Orchestration(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='workbench-orchestration-')
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name).resolve()
        self.checkout = self.base / 'checkout'
        self.checkout.mkdir()
        (self.checkout / 'source.py').write_text('answer = 42\n')
        self.env = dict(os.environ, TMPDIR=str(self.base))

    def invoke(self, *flags, expected=0):
        command = [sys.executable, '-B', str(CLI), '--root', str(self.checkout),
                   '--intent', 'investigate', '--request', 'Find the answer.',
                   '--effect', 'read', *flags]
        result = subprocess.run(command, capture_output=True, text=True, env=self.env)
        self.assertEqual(result.returncode, expected, result.stderr)
        return json.loads(result.stdout) if expected == 0 else result.stderr

    def open_run(self):
        result = self.invoke('--query', 'answer', '--obligation', 'Explain answer',
                             '--evidence-ref', 'source.py:1')
        self.assertIn('run', result, 'The normal entry must open shared run memory')
        return result

    def action(self, run, action, payload, sequence=None, expected=0):
        flags = ['--run-id', run, '--run-action', action,
                 '--run-payload-json', json.dumps(payload)]
        if sequence is not None:
            flags.extend(['--expect-sequence', str(sequence)])
        return self.invoke(*flags, expected=expected)

    def test_normal_read_opens_a_shared_run_and_rejects_expanded_effects(self):
        original = self.open_run()
        run = original['run']
        self.assertEqual(original['findings'][0]['path'], 'source.py')
        self.assertEqual(run['status'], 'active')
        self.assertGreaterEqual(run['sequence'], 1)
        current = self.action(run['run_id'], 'view', {})
        self.assertEqual(current['run']['run_id'], run['run_id'])
        self.assertEqual(current['run']['request_excerpt'], 'Find the answer.')
        self.assertEqual(current['run']['authorized_effects'], ['read'])
        denied = self.invoke('--run-id', run['run_id'], '--run-action', 'view',
                             '--run-payload-json', '{}', '--effect', 'write', expected=2)
        self.assertIn('effect', denied.lower())

    def test_dispatch_result_idempotence_and_stale_concurrent_write(self):
        run = self.open_run()['run']
        decision = {'id': 'action-1', 'action': 'inspect-source', 'cause': 'Explain answer',
                    'producer': 'coordinator', 'effects': ['read']}
        first = self.action(run['run_id'], 'dispatch', decision, run['sequence'])['run']
        retry = self.action(run['run_id'], 'dispatch', decision, run['sequence'])['run']
        self.assertEqual(first['sequence'], retry['sequence'])
        result = {'id': 'result-1', 'action_id': 'action-1', 'producer': 'reader',
                  'outcome': 'observed', 'summary': 'The answer is 42.',
                  'evidence_refs': ['source.py:1'], 'resolves': ['Explain answer']}
        competing = dict(result, id='result-2', summary='Different observation.')
        def contender(item):
            command = [sys.executable, '-B', str(CLI), '--root', str(self.checkout),
                       '--intent', 'investigate', '--request', 'Find the answer.', '--effect', 'read',
                       '--run-id', run['run_id'], '--run-action', 'record',
                       '--run-payload-json', json.dumps(item), '--expect-sequence', str(first['sequence'])]
            return subprocess.run(command, capture_output=True, text=True, env=self.env)
        with ThreadPoolExecutor(max_workers=2) as pool:
            attempts = list(pool.map(contender, (result, competing)))
        self.assertEqual(sorted(item.returncode for item in attempts), [0, 2])
        # Either contender may win; the journal must contain only one result.
        current = self.action(run['run_id'], 'view', {})['run']
        self.assertEqual(current['sequence'], first['sequence'] + 1)
        self.assertEqual(len([e for e in current['events']
                              if e['kind'] == 'result' and e.get('action_id') == 'action-1']), 1)

    def test_projection_makes_omissions_visible_and_keeps_blocking_obligations(self):
        run = self.open_run()['run']
        projection = self.action(run['run_id'], 'project', {'limit': 1})['run']
        self.assertEqual(projection['request_excerpt'], 'Find the answer.')
        self.assertIn('Explain answer', projection['pending_obligations'])
        self.assertIn('omitted_event_count', projection)

    def test_checkpoint_restores_the_same_identity_across_processes(self):
        run = self.open_run()['run']
        checkpoint = self.base / 'checkpoint.json'
        saved = self.action(run['run_id'], 'checkpoint', {'path': str(checkpoint)}, run['sequence'])
        self.assertTrue(checkpoint.is_file())
        closed = self.action(run['run_id'], 'close', {'mode': 'abandon'}, saved['run']['sequence'])
        self.assertEqual(closed['run']['status'], 'closed')
        restored = self.action(run['run_id'], 'restore', {'path': str(checkpoint)})['run']
        self.assertEqual(restored['run_id'], run['run_id'])
        self.assertEqual(restored['authorized_effects'], ['read'])


if __name__ == '__main__':
    unittest.main()
