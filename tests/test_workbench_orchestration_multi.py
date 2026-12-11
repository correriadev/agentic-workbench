"""A run remains recoverable when candidate-bound claims differ over time."""
import copy
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import unittest

import test_workbench_recovery as base
from test_workbench_orchestration_recovery import TARGET, publish_target_contract


CLI = Path(__file__).resolve().parents[1] / 'skills/workbench/cli.py'


class MultiAttempt(unittest.TestCase):
    def test_recovery_preserves_attempts_and_requires_rebinding_after_candidate_change(self):
        f = base.Recovery('runTest')
        f.setUp()
        self.addCleanup(f.doCleanups)
        publish_target_contract(f)
        second = copy.deepcopy(f.plan['tasks'][0])
        second['id'] = 'T2'
        f.plan['tasks'].append(second)
        (f.folder / 'tasks.json').write_text(json.dumps(f.plan))
        revisions = base.api.import_legacy(f.root, 'recovery', expected=f.revisions)['revisions']
        env = dict(os.environ, TMPDIR=str(f.base))
        def call(*args):
            command = [sys.executable, '-B', str(CLI), '--root', str(f.root), '--intent', 'implement',
                       '--request', 'Configure A only.', '--effect', 'write', *args]
            result = subprocess.run(command, capture_output=True, text=True, env=env)
            self.assertEqual(result.returncode, 0, result.stderr)
            return json.loads(result.stdout)
        def transition(run, action, payload):
            return call('--run-id', run['run_id'], '--run-action', action,
                        '--expect-sequence', str(run['sequence']), '--run-payload-json', json.dumps(payload))['run']
        def claim(run, task, candidate):
            payload = {'change_id': 'recovery', 'task_id': task, 'attempt_key': 'attempt-' + task,
                       'request_id': 'request-1', 'request_excerpt': 'Configure A only.',
                       'target_identity': {'resource': 'A'}, 'effects': ['write'], 'expected_revisions': revisions,
                       'candidate': candidate, 'qa_cli': str(base.QA), 'check_id': 'write',
                       'correlation': 'operation-' + task, 'expected_values': {'writes': 1}}
            return call('--run-id', run['run_id'], '--state-action', 'claim', '--payload-json', json.dumps(payload))['run']
        run = call('--obligation', 'QA-1', '--obligation-targets-json', json.dumps({'QA-1': TARGET}))['run']
        candidate1 = f.current_candidate()
        binding = {'change_id': 'recovery', 'candidate': candidate1, 'qa_cli': str(base.QA)}
        run = transition(run, 'bind-contract', binding)
        run = claim(run, 'T1', candidate1)
        (f.root / 'README.md').write_text('New candidate.\n')
        candidate2 = f.current_candidate()
        run = transition(run, 'dispatch', {'id': 'advance', 'action': 'inspect', 'cause': 'QA-1',
                                          'producer': 'coordinator', 'effects': [], 'candidate': candidate2})
        binding['candidate'] = candidate2
        run = transition(run, 'bind-contract', binding)
        run = claim(run, 'T2', candidate2)
        shutil.rmtree(f.base / f'workbench-runs-{os.getuid()}' / run['run_id'])
        restored = call('--run-id', run['run_id'], '--run-action', 'recover')['run']
        self.assertEqual({item['attempt_key'] for item in restored['recovered_attempts']}, {'attempt-T1', 'attempt-T2'})
        self.assertIsNone(restored['contract_binding'], 'Differing candidate bindings require a fresh bind')
        self.assertEqual(restored['obligation_targets'], {'QA-1': TARGET})
        self.assertEqual(restored['authorized_effects'], ['write'])


if __name__ == '__main__':
    unittest.main()
