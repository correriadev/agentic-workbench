"""Require durable attempts to recover a run after loss of temporary memory."""
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import unittest

import test_workbench_recovery as recovery


CLI = Path(__file__).resolve().parents[1] / 'skills/workbench/cli.py'
TARGET = {'identity': {'resource': 'A'}, 'expected_values': {'writes': 1}}


def publish_target_contract(fixture, target=TARGET):
    qa_file = fixture.folder / 'qa.json'
    qa = json.loads(qa_file.read_text())
    qa['contract']['obligations'] = [{'id': 'QA-1', 'acceptance_ids': ['A1'], 'risk_ids': ['R1'],
        'blocking': True, 'status': 'ready', 'pending_reason': None, 'failure_to_detect': 'Wrong resource',
        'preconditions': ['The resource exists'], 'stimulus': 'Apply the operation',
        'observables': ['Operation count'], 'assertions': ['One operation'], 'environment': 'fixture',
        'artifacts': ['JSON observation'], 'source_refs': ['tests/adapter.py'],
        'target': dict(target, provenance='Request')}]
    qa['contract']['risk_coverage'] = [{'risk_id': 'R1', 'obligation_ids': ['QA-1']}]
    qa_file.write_text(json.dumps(qa))
    fixture.plan['qa_revision'] = recovery.canonical(qa['contract'])
    fixture.plan['tasks'][0]['evidence_checks'][0]['qa_ids'] = ['QA-1']


class DurableRun(unittest.TestCase):
    def setUp(self):
        self.fixture = recovery.Recovery('runTest')
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.env = dict(os.environ, TMPDIR=str(self.fixture.base))
        value = self.fixture
        publish_target_contract(value)
        (value.folder / 'tasks.json').write_text(json.dumps(value.plan))
        value.revisions = recovery.api.import_legacy(value.root, 'recovery', expected=value.revisions)['revisions']
        value.candidate = value.current_candidate()

    def invoke(self, *args, ok=True):
        command = [sys.executable, '-B', str(CLI), '--root', str(self.fixture.root),
                   '--intent', 'implement', '--request', 'Configure A only.', '--effect', 'write', *args]
        result = subprocess.run(command, capture_output=True, text=True, env=self.env)
        if ok:
            self.assertEqual(result.returncode, 0, result.stderr)
            return json.loads(result.stdout)
        self.assertNotEqual(result.returncode, 0)
        return result.stderr

    def claim_operation(self, *effects):
        value = self.fixture
        run = self.invoke(*effects, '--obligation', 'Observe A', '--obligation-targets-json',
                          json.dumps({'Observe A': TARGET}))['run']
        binding = {'change_id': 'recovery', 'candidate': value.candidate, 'qa_cli': str(recovery.QA),
                   'bindings': {'Observe A': ['QA-1']}}
        run = self.invoke('--run-id', run['run_id'], '--run-action', 'bind-contract',
                          '--expect-sequence', str(run['sequence']), '--run-payload-json', json.dumps(binding))['run']
        claim = {'change_id': 'recovery', 'task_id': 'T1', 'attempt_key': 'attempt-1',
                 'request_id': 'request-1', 'request_excerpt': 'Configure A only.',
                 'target_identity': TARGET['identity'], 'effects': ['write'],
                 'expected_revisions': value.revisions, 'candidate': value.candidate,
                 'qa_cli': str(recovery.QA), 'check_id': 'write', 'correlation': 'operation-1',
                 'expected_values': TARGET['expected_values']}
        result = self.invoke('--run-id', run['run_id'], '--state-action', 'claim', '--payload-json', json.dumps(claim))
        self.assertTrue(result['claimed'])
        return result['run']

    def test_claim_binds_run_before_effect_and_restores_after_journal_loss(self):
        value = self.fixture
        run = self.claim_operation()
        attempt = recovery.api.get_dispatch(value.root, 'recovery', 'attempt-1')
        self.assertEqual(attempt.get('run_id'), run['run_id'],
                         'The durable attempt must be discoverable by run ID before any write')
        with sqlite3.connect(value.a) as db:
            db.execute('INSERT INTO operations VALUES (?)', ('operation-1',))
        journal = value.base / f'workbench-runs-{os.getuid()}' / run['run_id']
        shutil.rmtree(journal)
        recovered = self.invoke('--run-id', run['run_id'], '--run-action', 'recover',
                                '--run-payload-json', '{}')['run']
        self.assertEqual(recovered['authorized_effects'], ['write'])
        self.assertEqual(recovered['recovered_attempts'][0]['attempt_key'], 'attempt-1')
        observed = self.invoke('--run-id', run['run_id'], '--state-action', 'reconcile',
                               '--payload-json', json.dumps({'change_id': 'recovery', 'attempt_key': 'attempt-1',
                                   'final_candidate': value.candidate, 'qa_cli': str(recovery.QA),
                                   'require_correlation': True}))
        self.assertEqual(observed['status'], 'PASS')
        self.assertEqual(observed['qa_verdict'], 'unassessed')
        self.assertEqual(observed['correlation'], 'operation-1')
        self.assertEqual(recovery.api.get_dispatch(value.root, 'recovery', 'attempt-1')['receipt'], None)
        self.assertIn('effect', self.invoke('--run-id', run['run_id'], '--run-action', 'view',
                                             '--effect', 'deploy', ok=False).lower())


if __name__ == '__main__':
    unittest.main()
