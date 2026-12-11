"""Check bounded projections, candidate invalidation, and safe restoration."""
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest

import test_workbench_orchestration as base


class Boundaries(base.Orchestration):
    def test_dispatch_and_result_return_bounded_projection_with_omissions(self):
        run = self.open_run()['run']
        for index in range(12):
            action = {'id': f'action-{index}', 'action': 'inspect', 'cause': 'Explain answer',
                      'producer': 'coordinator', 'effects': ['read']}
            run = self.action(run['run_id'], 'dispatch', action, run['sequence'])['run']
            result = {'id': f'result-{index}', 'action_id': action['id'], 'producer': 'reader',
                      'outcome': 'observed', 'summary': 'Observed source.', 'evidence_refs': ['source.py:1']}
            run = self.action(run['run_id'], 'record', result, run['sequence'])['run']
        self.assertGreater(run['omitted_event_count'], 0)
        self.assertLessEqual(len(json.dumps(run).encode()), 16384)
        self.assertIn('Explain answer', run['pending_obligations'])

    def test_candidate_change_invalidates_result_and_failed_result_cannot_resolve(self):
        run = self.open_run()['run']
        action = {'id': 'first', 'action': 'check', 'cause': 'Explain answer', 'producer': 'coordinator',
                  'effects': ['read'], 'candidate': 'v1'}
        run = self.action(run['run_id'], 'dispatch', action, run['sequence'])['run']
        result = {'id': 'first-result', 'action_id': 'first', 'producer': 'reader', 'outcome': 'observed',
                  'summary': 'Observed first candidate.', 'evidence_refs': ['proof-v1'], 'resolves': ['Explain answer']}
        run = self.action(run['run_id'], 'record', result, run['sequence'])['run']
        self.assertEqual(run['pending_obligations'], [])
        pending = {key: value for key, value in action.items() if key != 'candidate'}
        pending['id'] = 'delayed-first-candidate'
        run = self.action(run['run_id'], 'dispatch', pending, run['sequence'])['run']
        action.update(id='second', candidate='v2')
        run = self.action(run['run_id'], 'dispatch', action, run['sequence'])['run']
        self.assertIn('Explain answer', run['pending_obligations'])
        self.assertNotIn('proof-v1', run['decisive_evidence_refs'])
        late_result = dict(result, id='stale-result', action_id=pending['id'])
        self.action(run['run_id'], 'record', late_result, run['sequence'], expected=2)
        self.assertNotIn(pending['id'], run['pending_actions'])
        result.update(id='second-result', action_id='second', outcome='failed', evidence_refs=['proof-v2'])
        denied = self.action(run['run_id'], 'record', result, run['sequence'], expected=2)
        self.assertIn('outcome', denied.lower())
        self.assertIn('Explain answer', self.action(run['run_id'], 'view', {})['run']['pending_obligations'])

    def test_event_metadata_cannot_be_supplied_by_caller(self):
        run = self.open_run()['run']
        decision = {'id': 'forged', 'action': 'inspect', 'cause': 'Explain answer',
                    'producer': 'reader', 'effects': ['read'], 'sequence': 999, 'kind': 'result'}
        denied = self.action(run['run_id'], 'dispatch', decision, run['sequence'], expected=2)
        self.assertIn('field', denied.lower())

    def test_denied_restore_does_not_consume_checkpoint(self):
        run = self.open_run()['run']
        checkpoint = self.base / 'checkpoint.json'
        self.action(run['run_id'], 'checkpoint', {'path': str(checkpoint)}, run['sequence'])
        self.action(run['run_id'], 'close', {'mode': 'abandon'}, run['sequence'])
        denied = self.invoke('--run-id', run['run_id'], '--run-action', 'restore', '--effect', 'write',
                             '--run-payload-json', json.dumps({'path': str(checkpoint)}), expected=2)
        self.assertIn('effect', denied.lower())
        restored = self.action(run['run_id'], 'restore', {'path': str(checkpoint)})
        self.assertEqual(restored['run']['run_id'], run['run_id'])

    def test_normal_entry_does_not_require_getuid(self):
        code = ('import os,runpy,sys; del os.getuid; '
                'sys.argv = ' + repr([str(base.CLI), '--root', str(self.checkout), '--intent', 'investigate',
                                       '--request', 'Find the answer.', '--effect', 'read', '--query', 'answer']) +
                '; runpy.run_path(sys.argv[0], run_name="__main__")')
        result = subprocess.run([sys.executable, '-B', '-c', code], capture_output=True, text=True, env=self.env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('run', json.loads(result.stdout))


if __name__ == '__main__':
    unittest.main()
