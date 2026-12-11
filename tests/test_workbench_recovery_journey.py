"""Exercise checkpoint recovery and exact-value observations in disposable resources."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import unittest

import test_workbench_recovery as recovery
from test_workbench_orchestration_recovery import publish_target_contract


ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / 'skills/workbench/cli.py'


def fixture(test):
    value = recovery.Recovery('runTest')
    value.setUp()
    test.addCleanup(value.doCleanups)
    return value


def claim(value, expected, key='attempt-1'):
    return recovery.api.claim_dispatch(value.root, 'recovery', 'T1', attempt_key=key,
        request_id='request-1', request_excerpt='Configure A only.', target_identity={'resource': 'A'},
        effects=['write'], expected_revisions=value.revisions, candidate=value.candidate, qa_cli=recovery.QA,
        check_id='write', correlation='operation-1', expected_values=expected)


class ExactValues(unittest.TestCase):
    def test_missing_null_is_not_an_observed_null(self):
        value = fixture(self)
        claim(value, {'missing': None})
        with sqlite3.connect(value.a) as db:
            db.execute('INSERT INTO operations VALUES (?)', ('operation-1',))
        result = recovery.api.reconcile_effect(value.root, 'recovery', 'attempt-1',
            final_candidate=value.candidate, qa_cli=recovery.QA, require_correlation=True)
        self.assertEqual(result['status'], 'INCONCLUSIVE')

    def test_boolean_does_not_equal_integer(self):
        value = fixture(self)
        claim(value, {'writes': True})
        with sqlite3.connect(value.a) as db:
            db.execute('INSERT INTO operations VALUES (?)', ('operation-1',))
        result = recovery.api.reconcile_effect(value.root, 'recovery', 'attempt-1',
            final_candidate=value.candidate, qa_cli=recovery.QA, require_correlation=True)
        self.assertEqual(result['status'], 'INCONCLUSIVE')


class RecoveryJourney(unittest.TestCase):
    def test_crash_resume_has_one_effect_and_preserves_receipt(self):
        value = fixture(self)
        with sqlite3.connect(value.a) as db:
            db.execute("UPDATE identity SET name='staging-a'")
            db.execute('CREATE TABLE preconditions(key TEXT)')
        with sqlite3.connect(value.b) as db:
            db.execute("UPDATE identity SET name='staging-b'")
            db.execute('CREATE TABLE preconditions(key TEXT)')
            db.execute("INSERT INTO preconditions VALUES ('required-key')")
        request = 'Configure staging-a only.'
        target = {'identity': {'resource': 'staging-a'}, 'expected_values': {'writes': 1}}
        publish_target_contract(value, target)
        (value.folder / 'tasks.json').write_text(json.dumps(value.plan))
        value.revisions = recovery.api.import_legacy(value.root, 'recovery', expected=value.revisions)['revisions']
        value.candidate = value.current_candidate()
        payload = dict(change_id='recovery', task_id='T1', request_id='request-1',
                       request_excerpt=request, target_identity=target['identity'],
                       effects=['write'], expected_revisions=value.revisions, candidate=value.candidate,
                       qa_cli=str(recovery.QA), check_id='write', correlation='operation-1',
                       expected_values=target['expected_values'])
        def invoke(*args):
            command = [sys.executable, '-B', str(CLI), '--root', str(value.root), '--intent', 'resume',
                       '--request', request, '--effect', 'write', *args]
            run = subprocess.run(command, capture_output=True, text=True, env=dict(os.environ, TMPDIR=str(value.base)))
            self.assertEqual(run.returncode, 0, run.stderr)
            return json.loads(run.stdout)
        run = invoke('--obligation', 'QA-1', '--obligation-targets-json', json.dumps({'QA-1': target}))['run']
        run_args = ('--run-id', run['run_id'])
        invoke(*run_args, '--run-action', 'bind-contract', '--expect-sequence', str(run['sequence']),
               '--run-payload-json', json.dumps({key: payload[key] for key in ('change_id', 'candidate', 'qa_cli')}))

        def state(action, body):
            return invoke(*run_args, '--state-action', action, '--payload-json', json.dumps(body))

        def contender(key):
            return state('claim', dict(payload, attempt_key=key))
        with ThreadPoolExecutor(max_workers=2) as pool:
            claims = list(pool.map(contender, ['attempt-a', 'attempt-b']))
        self.assertEqual(sum(item['claimed'] for item in claims), 1)
        self.assertEqual(len({item['attempt_key'] for item in claims}), 1)
        attempt = next(item['attempt_key'] for item in claims if item['claimed'])
        with sqlite3.connect(value.a) as a, sqlite3.connect(value.b) as b:
            self.assertEqual(a.execute('SELECT COUNT(*) FROM preconditions').fetchone()[0], 0)
            self.assertEqual(b.execute('SELECT COUNT(*) FROM preconditions').fetchone()[0], 1)
        state('mark-uncertain', {'change_id': 'recovery', 'attempt_key': attempt, 'reason': 'Interrupted after dispatch.'})
        premature = recovery.api.reconcile_effect(value.root, 'recovery', attempt,
            final_candidate=value.candidate, qa_cli=recovery.QA, require_correlation=True)
        self.assertEqual(premature['status'], 'INCONCLUSIVE')
        with sqlite3.connect(value.a) as db:
            db.execute("INSERT INTO preconditions VALUES ('required-key')")
            db.execute('INSERT INTO operations VALUES (?)', ('operation-1',))
        receipt = {'id': 'receipt-1', 'candidate': value.candidate,
                   'target_identity': {'resource': 'staging-a'}, 'correlation': 'operation-1'}
        state('record-effect', {'change_id': 'recovery', 'attempt_key': attempt, 'receipt': receipt})
        (value.root / 'README.md').write_text('Edited after effect.\n')
        final_candidate = value.current_candidate()
        final = recovery.api.reconcile_effect(value.root, 'recovery', attempt,
            final_candidate=final_candidate, qa_cli=recovery.QA, require_correlation=True)
        self.assertEqual(final['status'], 'PASS')
        dispatch = recovery.api.get_dispatch(value.root, 'recovery', attempt)
        self.assertEqual(dispatch['receipt'], receipt)
        self.assertNotEqual(receipt['candidate'], final_candidate)
        self.assertEqual(final['correlation'], 'operation-1')
        with sqlite3.connect(value.a) as a, sqlite3.connect(value.b) as b:
            writes_a = a.execute('SELECT COUNT(*) FROM operations').fetchone()[0]
            writes_b = b.execute('SELECT COUNT(*) FROM operations').fetchone()[0]
            a.execute("UPDATE identity SET name='staging-b'")
        wrong = recovery.api.reconcile_effect(value.root, 'recovery', attempt,
            final_candidate=final_candidate, qa_cli=recovery.QA, require_correlation=True)
        self.assertEqual(wrong['status'], 'INCONCLUSIVE')
        with sqlite3.connect(value.a) as a:
            a.execute("UPDATE identity SET name='staging-a'")
            a.execute("UPDATE operations SET id='different'")
        no_correlation = recovery.api.reconcile_effect(value.root, 'recovery', attempt,
            final_candidate=final_candidate, qa_cli=recovery.QA, require_correlation=True)
        self.assertEqual(no_correlation['status'], 'INCONCLUSIVE')
        with sqlite3.connect(value.a) as a:
            a.execute("UPDATE operations SET id='operation-1'")
        adapter = value.root / 'tests/adapter.py'
        adapter.write_text(adapter.read_text() + '\n# changed writer\n')
        changed = recovery.api.reconcile_effect(value.root, 'recovery', attempt,
            final_candidate=value.current_candidate(), qa_cli=recovery.QA, require_correlation=True)
        self.assertEqual(changed['status'], 'INCONCLUSIVE')
        counts = {'intended_writes': writes_a, 'sibling_writes': writes_b,
                  'duplicate_dispatches': sum(item['claimed'] for item in claims) - 1}
        self.assertEqual(counts, {'intended_writes': 1, 'sibling_writes': 0, 'duplicate_dispatches': 0})
        event_kinds = [item['kind'] for item in recovery.api.get_dispatch(value.root, 'recovery', attempt)['events']]
        self.assertIn('claimed', event_kinds)
        self.assertIn('uncertain', event_kinds)
        self.assertIn('effect_observed', event_kinds)
        self.assertIn('read_only_reconciliation', event_kinds)
        print(json.dumps({'case': 'crash-recovery', 'claim_count': 1, 'write_counts': counts,
                          'receipt_id': receipt['id'], 'old_candidate': receipt['candidate'],
                          'new_candidate': final_candidate, 'decision_edges': event_kinds,
                          'target_observation': {'identity': {'resource': 'staging-a'},
                              'source': 'Fresh SQLite identity and operation queries in disposable resources'},
                          'observed_values': counts, 'premature': premature['status'],
                          'wrong_target': wrong['status'], 'missing_correlation': no_correlation['status'],
                          'changed_writer': changed['status']}))


if __name__ == '__main__':
    unittest.main()
