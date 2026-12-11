"""External dispatch authority is durable, one-shot, and target-bound."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import unittest

import test_workbench_orchestration_recovery as recovery
import test_workbench_recovery as fixture_module


class OneShot(unittest.TestCase):
    def setUp(self):
        self.case = recovery.DurableRun('runTest')
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        self.fixture = self.case.fixture
        self.run = self.case.claim_operation()
        value = self.fixture
        self.action = {'id': 'write-action', 'action': 'guarded-write', 'cause': 'Observe A',
                       'producer': 'builder', 'effects': ['write'], 'candidate': value.candidate,
                       'target': {'resource': 'A'}, 'external': True,
                       'attempt_ref': {'change_id': 'recovery', 'attempt_key': 'attempt-1'}}

    def command(self, action, sequence, *, expected=0):
        return self.case.invoke('--run-id', self.run['run_id'], '--run-action', 'dispatch',
                                '--expect-sequence', str(sequence), '--run-payload-json', json.dumps(action),
                                ok=expected == 0)

    def attempt(self):
        return fixture_module.api.get_dispatch(self.fixture.root, 'recovery', 'attempt-1')

    def test_preconditions_do_not_consume_claim_and_authorization_is_one_shot(self):
        self.command(self.action, self.run['sequence'] + 1, expected=2)
        self.command(dict(self.action, target={'resource': 'B'}), self.run['sequence'], expected=2)
        self.command(dict(self.action, candidate='other-candidate'), self.run['sequence'], expected=2)
        self.command(dict(self.action, effects=[]), self.run['sequence'], expected=2)
        self.assertEqual(self.attempt()['phase'], 'claimed')
        self.assertNotIn('dispatch_authorized', [item['kind'] for item in self.attempt()['events']])
        result = self.command(self.action, self.run['sequence'])
        self.assertEqual(result['external_dispatch']['phase'], 'uncertain')
        self.assertTrue(result['external_dispatch']['authorized'])
        attempt = self.attempt()
        self.assertEqual(attempt['phase'], 'uncertain')
        self.assertEqual([item['kind'] for item in attempt['events']].count('dispatch_authorized'), 1)
        self.command(self.action, self.run['sequence'], expected=2)
        self.command(dict(self.action, id='second-write'), result['run']['sequence'], expected=2)
        self.assertEqual([item['kind'] for item in self.attempt()['events']].count('dispatch_authorized'), 1)

    def test_recovery_refuses_legacy_claim_without_a_dispatch_marker(self):
        journal = self.fixture.base / f'workbench-runs-{os.getuid()}' / self.run['run_id']
        shutil.rmtree(journal)
        recovered = self.case.invoke('--run-id', self.run['run_id'], '--run-action', 'recover')['run']
        self.assertEqual(self.attempt()['phase'], 'claimed')
        self.command(self.action, recovered['sequence'], expected=2)
        self.assertEqual(self.attempt()['phase'], 'claimed')

    def test_restored_checkpoint_refuses_legacy_claim_without_a_dispatch_marker(self):
        checkpoint = self.fixture.base / 'before-dispatch.json'
        self.case.invoke('--run-id', self.run['run_id'], '--run-action', 'checkpoint',
                         '--expect-sequence', str(self.run['sequence']),
                         '--run-payload-json', json.dumps({'path': str(checkpoint)}))
        journal = self.fixture.base / f'workbench-runs-{os.getuid()}' / self.run['run_id']
        shutil.rmtree(journal)
        restored = self.case.invoke('--run-id', self.run['run_id'], '--run-action', 'restore',
                                    '--run-payload-json', json.dumps({'path': str(checkpoint)}))['run']
        self.assertEqual(self.attempt()['phase'], 'claimed')
        self.command(self.action, restored['sequence'], expected=2)
        self.assertEqual(self.attempt()['phase'], 'claimed')

    def test_concurrent_dispatches_return_one_authorization(self):
        def contender(name):
            action = dict(self.action, id=name)
            command = [sys.executable, '-B', str(recovery.CLI), '--root', str(self.fixture.root),
                       '--intent', 'implement', '--request', 'Configure A only.', '--effect', 'write',
                       '--run-id', self.run['run_id'], '--run-action', 'dispatch',
                       '--expect-sequence', str(self.run['sequence']), '--run-payload-json', json.dumps(action)]
            return subprocess.run(command, capture_output=True, text=True, env=self.case.env)
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(contender, ('write-a', 'write-b')))
        self.assertEqual(sorted(item.returncode for item in results), [0, 2])
        returned = json.loads(next(item.stdout for item in results if item.returncode == 0))
        self.assertIn('external_dispatch', returned, 'The authorization must be explicit')
        self.assertTrue(returned['external_dispatch']['authorized'])
        self.assertEqual([item['kind'] for item in self.attempt()['events']].count('dispatch_authorized'), 1)

    def test_process_death_after_durable_authorization_cannot_reissue_it(self):
        root = Path(recovery.CLI).resolve().parents[2]
        source = '''import importlib.util, json, os, sys
data = json.load(sys.stdin)
def load(name, path):
 spec = importlib.util.spec_from_file_location(name, path)
 module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module); return module
journal = load('test_journal', data['journal'])
state = load('test_state', data['state'])
def authorize(run_context):
 state.authorize_dispatch(data['root'], 'recovery', 'attempt-1', run_id=data['run_id'],
     target_identity={'resource': 'A'}, candidate=data['candidate'], effects=['write'], qa_cli=data['qa'],
     run_context=run_context)
 os._exit(97)
journal.append(data['root'], data['run_id'], 'dispatch', data['action'], data['sequence'],
               authorize_external=authorize)
'''
        data = {'journal': str(root / 'skills/workbench/run_memory.py'),
                'state': str(root / 'skills/workbench/state.py'), 'root': str(self.fixture.root),
                'run_id': self.run['run_id'], 'candidate': self.fixture.candidate,
                'qa': str(fixture_module.QA), 'action': self.action, 'sequence': self.run['sequence']}
        stopped = subprocess.run([sys.executable, '-B', '-c', source], input=json.dumps(data),
                                 capture_output=True, text=True, env=self.case.env)
        self.assertEqual(stopped.returncode, 97, stopped.stderr)
        self.assertEqual(self.attempt()['phase'], 'uncertain')
        self.assertEqual([item['kind'] for item in self.attempt()['events']].count('dispatch_authorized'), 1)
        view = self.case.invoke('--run-id', self.run['run_id'], '--run-action', 'view')['run']
        self.assertNotIn('write-action', [item['id'] for item in view['events']])
        denied = self.command(self.action, view['sequence'], expected=2)
        self.assertIn('reconcil', denied.lower())


if __name__ == '__main__':
    unittest.main()
