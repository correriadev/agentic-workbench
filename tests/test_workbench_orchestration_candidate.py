"""Candidate changes invalidate in-flight actions and their evidence."""
import unittest

import test_workbench_orchestration as base


class CandidateTransitions(base.Orchestration):
    def test_first_known_candidate_retires_unbound_actions_and_old_evidence(self):
        run = self.open_run()['run']
        old = {'id': 'unbound', 'action': 'inspect', 'cause': 'Explain answer',
               'producer': 'reader', 'effects': ['read']}
        run = self.action(run['run_id'], 'dispatch', old, run['sequence'])['run']
        current = dict(old, id='candidate-one', candidate='v1')
        run = self.action(run['run_id'], 'dispatch', current, run['sequence'])['run']
        self.assertNotIn('unbound', run['pending_actions'])
        self.assertIn('unbound', run['invalidated_actions'])
        self.assertNotIn('source.py:1', run['decisive_evidence_refs'])
        self.assertIn('source.py:1', run['evidence_refs'])
        late = {'id': 'unbound-result', 'action_id': 'unbound', 'producer': 'reader', 'outcome': 'observed',
                'summary': 'Late result.', 'evidence_refs': ['unbound proof'], 'resolves': ['Explain answer']}
        self.action(run['run_id'], 'record', late, run['sequence'], expected=2)

    def test_pending_explicit_candidate_is_retired_when_candidate_changes(self):
        run = self.open_run()['run']
        action = {'id': 'candidate-one', 'action': 'inspect', 'cause': 'Explain answer',
                  'producer': 'reader', 'effects': ['read'], 'candidate': 'v1'}
        run = self.action(run['run_id'], 'dispatch', action, run['sequence'])['run']
        run = self.action(run['run_id'], 'dispatch', dict(action, id='candidate-two', candidate='v2'),
                          run['sequence'])['run']
        self.assertNotIn('candidate-one', run['pending_actions'])
        self.assertIn('candidate-one', run['invalidated_actions'])
        late = {'id': 'candidate-one-result', 'action_id': 'candidate-one', 'producer': 'reader',
                'outcome': 'observed', 'summary': 'Late old candidate.', 'evidence_refs': ['old evidence']}
        self.action(run['run_id'], 'record', late, run['sequence'], expected=2)


if __name__ == '__main__':
    unittest.main()
