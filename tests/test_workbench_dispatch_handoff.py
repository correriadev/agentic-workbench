"""Exercise the worker handoff at the normal cross-process dispatch boundary."""
import importlib.util
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path

import test_workbench_orchestration as base
import test_workbench_orchestration_recovery as recovery


class DispatchHandoff(unittest.TestCase):
    def setUp(self):
        self.case = base.Orchestration('runTest')
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)

    def dispatch(self, run, identifier, target, candidate, **extra):
        action = {'id': identifier, 'action': 'verify', 'cause': 'Explain answer',
                  'producer': 'coordinator', 'effects': ['read'], 'target': target,
                  'candidate': candidate, **extra}
        return action, self.case.action(run['run_id'], 'dispatch', action, run['sequence'])

    def record(self, run, action, identifier, ref, resolves=None):
        result = {'id': identifier, 'action_id': action['id'], 'producer': 'reader',
                  'outcome': 'observed', 'summary': identifier, 'evidence_refs': [ref]}
        if resolves:
            result['resolves'] = resolves
        return self.case.action(run['run_id'], 'record', result, run['sequence'])['run']

    def test_handoff_is_scoped_to_action_target_and_worker_authority(self):
        run = self.case.open_run()['run']
        target_a, target_b = {'resource': 'A'}, {'resource': 'B'}
        action, response = self.dispatch(run, 'observe-a', target_a, 'candidate-1')
        run = self.record(response['run'], action, 'result-a', 'proof-a')
        action, response = self.dispatch(run, 'observe-b', target_b, 'candidate-1')
        run = self.record(response['run'], action, 'result-b', 'proof-b', ['Explain answer'])
        action, response = self.dispatch(run, 'verify-a', target_a, 'candidate-1')
        self.assertIn('handoff', response, 'Dispatch must return the worker handoff directly')
        handoff = response['handoff']
        self.assertEqual(handoff['run_id'], run['run_id'])
        self.assertEqual(handoff['sequence'], response['run']['sequence'])
        self.assertEqual(handoff['request_excerpt'], 'Find the answer.')
        self.assertEqual(handoff['checkout'], str(self.case.checkout))
        self.assertEqual(handoff['target'], target_a)
        self.assertEqual(handoff['candidate'], 'candidate-1')
        self.assertEqual(handoff['authorized_effects'], ['read'])
        self.assertEqual(handoff['action']['id'], action['id'])
        self.assertEqual(handoff['pending_obligations'], ['Explain answer'])
        self.assertEqual(handoff['decisive_evidence_refs'], ['proof-a'])
        self.assertEqual([item['id'] for item in handoff['prior_results']], ['result-a'])
        self.assertEqual(handoff['qa_verdict'], 'unassessed')
        self.assertNotIn('proof-b', json.dumps(handoff))
        run = self.record(response['run'], action, 'verified-a', 'proof-a-verified', ['Explain answer'])
        checkpoint = self.case.base / 'scoped-results.json'
        self.case.action(run['run_id'], 'checkpoint', {'path': str(checkpoint)}, run['sequence'])
        self.case.action(run['run_id'], 'close', {'mode': 'abandon'}, run['sequence'])
        restored = self.case.action(run['run_id'], 'restore', {'path': str(checkpoint)})['run']
        self.assertEqual(restored['run_id'], run['run_id'])

    def test_a_candidate_cycle_does_not_resurrect_old_evidence_or_dispatch(self):
        run = self.case.open_run()['run']
        target = {'resource': 'A'}
        action, first = self.dispatch(run, 'old', target, 'candidate-1')
        run = self.record(first['run'], action, 'old-result', 'old-proof')
        _, second = self.dispatch(run, 'other-candidate', target, 'candidate-2')
        _, current = self.dispatch(second['run'], 'back-to-candidate', target, 'candidate-1')
        self.assertIn('handoff', current, 'Dispatch must return the worker handoff directly')
        handoff = current['handoff']
        self.assertNotIn('old-proof', json.dumps(handoff))
        denied = self.case.action(run['run_id'], 'dispatch', action, run['sequence'], expected=2)
        self.assertIn('inactive', denied.lower())

    def test_handoff_reports_omitted_matching_results(self):
        run = self.case.open_run()['run']
        target = {'resource': 'A'}
        for index in range(5):
            action, response = self.dispatch(run, f'observe-{index}', target, 'candidate-1')
            run = self.record(response['run'], action, f'result-{index}', f'proof-{index}')
        _, response = self.dispatch(run, 'verify', target, 'candidate-1')
        handoff = response['handoff']
        self.assertEqual([item['id'] for item in handoff['prior_results']],
                         ['result-2', 'result-3', 'result-4'])
        self.assertEqual(handoff['decisive_evidence_refs'], ['proof-2', 'proof-3', 'proof-4'])
        self.assertEqual(handoff['omitted_result_count'], 2)
        self.assertEqual(handoff['omitted_attempt_count'], 0)
        self.assertLessEqual(len(json.dumps(handoff).encode()), 16384)

    def test_handoff_keeps_progress_when_evidence_history_exceeds_the_response_budget(self):
        run = self.case.open_run()['run']
        target = {'resource': 'A'}
        for index in range(18):
            action, response = self.dispatch(run, f'observe-{index}', target, 'candidate-1')
            evidence = [f'evidence/check-{index}/artifact-{item}-' + 'x' * 180 for item in range(6)]
            result = {'id': f'result-{index}', 'action_id': action['id'], 'producer': 'reader',
                      'outcome': 'observed', 'summary': 'Observed configuration.', 'evidence_refs': evidence}
            run = self.case.action(run['run_id'], 'record', result, response['run']['sequence'])['run']
        _, response = self.dispatch(run, 'verify', target, 'candidate-1')
        self.assertEqual(response['handoff']['pending_obligations'], ['Explain answer'])
        self.assertIn(evidence[-1], response['handoff']['decisive_evidence_refs'])
        self.assertGreater(response['run']['omitted_decisive_evidence_ref_count'], 0)
        self.assertLessEqual(len(json.dumps(response['run'], separators=(',', ':')).encode()), 16384)
        first = self.case.action(run['run_id'], 'event', {'id': 'result-0'})['event']
        self.assertEqual(len(first['evidence_refs']), 6)
        self.assertTrue(first['evidence_refs'][0].startswith('evidence/check-0/'))


class RecoveredHandoff(unittest.TestCase):
    def claimed(self):
        case = recovery.DurableRun('runTest')
        case.setUp()
        self.addCleanup(case.doCleanups)
        return case, case.claim_operation('--effect', 'read')

    def test_original_attempt_is_returned_only_for_its_resource(self):
        case, run = self.claimed()
        value = case.fixture
        shutil.rmtree(value.base / f'workbench-runs-{os.getuid()}' / run['run_id'])
        recovered = case.invoke('--effect', 'read', '--run-id', run['run_id'], '--run-action', 'recover')['run']
        action = {'id': 'verify-a', 'action': 'verify', 'cause': 'Observe A', 'producer': 'coordinator',
                  'effects': ['read'], 'target': {'resource': 'A'}, 'candidate': 'new-candidate'}
        result = case.invoke('--effect', 'read', '--run-id', run['run_id'], '--run-action', 'dispatch',
                             '--expect-sequence', str(recovered['sequence']), '--run-payload-json', json.dumps(action))
        self.assertIn('handoff', result, 'Recovered dispatch must return the worker handoff directly')
        handoff = result['handoff']
        self.assertEqual(handoff['authorized_effects'], ['read'])
        self.assertEqual(handoff['recovered_attempts'][0]['correlation'], 'operation-1')
        self.assertEqual(handoff['recovered_attempts'][0]['candidate'], value.candidate)
        sibling = dict(action, id='verify-b', target={'resource': 'B'})
        referenced_sibling = dict(sibling, attempt_ref={'change_id': 'recovery', 'attempt_key': 'attempt-1'})
        denied = case.invoke('--effect', 'read', '--run-id', run['run_id'], '--run-action', 'dispatch',
                             '--expect-sequence', str(result['run']['sequence']),
                             '--run-payload-json', json.dumps(referenced_sibling), ok=False)
        self.assertIn('target', denied.lower())
        other = case.invoke('--effect', 'read', '--run-id', run['run_id'], '--run-action', 'dispatch',
                            '--expect-sequence', str(result['run']['sequence']),
                            '--run-payload-json', json.dumps(sibling))['handoff']
        self.assertEqual(other['recovered_attempts'], [])
        self.assertNotIn('operation-1', json.dumps(other))

    def test_explicit_readback_returns_original_attempt_with_a_live_journal(self):
        case, run = self.claimed()
        ref = {'change_id': 'recovery', 'attempt_key': 'attempt-1'}
        uncertain = case.invoke('--run-id', run['run_id'], '--state-action', 'mark-uncertain',
                                '--payload-json', json.dumps(dict(ref, reason='Worker was interrupted.')))
        action = {'id': 'read-original', 'action': 'verify', 'cause': 'Observe A', 'producer': 'coordinator',
                  'effects': ['read'], 'target': {'resource': 'A'}, 'candidate': 'new-candidate', 'attempt_ref': ref}
        response = case.invoke('--effect', 'read', '--run-id', run['run_id'], '--run-action', 'dispatch',
                               '--expect-sequence', str(uncertain['run']['sequence']), '--run-payload-json', json.dumps(action))
        handoff = response['handoff']
        self.assertEqual(handoff['attempt'], dict(ref, phase='uncertain', correlation='operation-1',
                                                 candidate=case.fixture.candidate, target_identity={'resource': 'A'}))
        self.assertEqual(handoff['candidate'], 'new-candidate')
        self.assertEqual(handoff['authorized_effects'], ['read'])
        self.assertEqual(handoff['qa_verdict'], 'unassessed')

    def test_explicit_readback_cannot_authorize_writes(self):
        case, run = self.claimed()
        action = {'id': 'rewrite', 'action': 'verify', 'cause': 'Observe A', 'producer': 'coordinator',
                  'effects': ['write'], 'target': {'resource': 'A'},
                  'attempt_ref': {'change_id': 'recovery', 'attempt_key': 'attempt-1'}}
        denied = case.invoke('--run-id', run['run_id'], '--run-action', 'dispatch',
                             '--expect-sequence', str(run['sequence']), '--run-payload-json', json.dumps(action), ok=False)
        self.assertIn('read-only', denied.lower())

    def test_oversized_handoff_refuses_before_external_authorization(self):
        path = Path(__file__).resolve().parents[1] / 'skills/workbench/run_memory.py'
        spec = importlib.util.spec_from_file_location('handoff_journal', path)
        journal = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(journal)
        with tempfile.TemporaryDirectory(prefix='workbench-handoff-') as temporary:
            checkout = Path(temporary) / 'checkout'
            checkout.mkdir()
            obligations = [str(i) + 'o' * 949 for i in range(6)]
            run = journal.create(root=checkout, request='r' * 3800, intent='implement',
                                 effects=['write'], obligations=obligations, evidence_refs=[])
            action = {'id': 'write', 'action': 'write', 'cause': 'needed', 'producer': 'producer',
                      'effects': ['write'], 'target': {'resource': 'v' * 7400}, 'candidate': 'candidate',
                      'external': True, 'attempt_ref': {'change_id': 'change', 'attempt_key': 'attempt'}}
            called = []
            try:
                with self.assertRaisesRegex(ValueError, 'Blocking obligations'):
                    journal.append(checkout, run['run_id'], 'dispatch', action, run['sequence'],
                                   authorize_external=lambda _: called.append(True), return_handoff=True)
                self.assertEqual(called, [])
                self.assertEqual(journal.snapshot(checkout, run['run_id'])['sequence'], run['sequence'])
            finally:
                journal.close(checkout, run['run_id'], journal.snapshot(checkout, run['run_id'])['sequence'],
                              'abandon')


if __name__ == '__main__':
    unittest.main()
