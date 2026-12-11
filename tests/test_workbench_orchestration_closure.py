"""Distinguish focused local closure from candidate-bound independent QA."""
import json
from pathlib import Path
import subprocess
import sys
import unittest

import test_workbench_orchestration as base


class Closure(base.Orchestration):
    def invoke_write(self, *flags, expected=0):
        command = [sys.executable, '-B', str(base.CLI), '--root', str(self.checkout), '--intent', 'implement',
                   '--request', 'Change the answer.', '--effect', 'write', *flags]
        result = subprocess.run(command, capture_output=True, text=True, env=self.env)
        self.assertEqual(result.returncode, expected, result.stderr)
        return json.loads(result.stdout) if expected == 0 else result.stderr

    def transition(self, run, action, payload, expected=0):
        return self.invoke_write('--run-id', run['run_id'], '--run-action', action,
                                 '--expect-sequence', str(run['sequence']),
                                 '--run-payload-json', json.dumps(payload), expected=expected)

    def test_small_local_change_closes_with_a_real_focused_check_and_no_formal_qa(self):
        opened = self.invoke_write('--obligation', 'Check the answer')
        self.assertIn('eligible_actions', opened)
        self.assertEqual(opened['steps'], [])
        run = opened['run']
        (self.checkout / 'source.py').write_text('answer = 43\n')
        result = subprocess.run([sys.executable, '-B', '-c',
                                 'import source; assert source.answer == 43'],
                                cwd=self.checkout, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        action = {'id': 'check', 'action': 'focused-check', 'cause': 'Check the answer',
                  'producer': 'coordinator', 'effects': ['write'], 'candidate': 'candidate-local'}
        run = self.transition(run, 'dispatch', action)['run']
        observed = {'id': 'check-result', 'action_id': 'check', 'producer': 'reader',
                    'outcome': 'observed', 'summary': 'Python assertion exited successfully.',
                    'evidence_refs': ['python assertion exit 0'], 'resolves': ['Check the answer']}
        run = self.transition(run, 'record', observed)['run']
        closed = self.transition(run, 'close', {'mode': 'local'})['run']
        self.assertEqual(closed['status'], 'closed')
        self.assertEqual(closed['qa_verdict'], 'unassessed')
        self.assertFalse((self.checkout / 'docs/specs').exists())

    def test_failed_check_on_new_candidate_cannot_close_using_old_success(self):
        run = self.invoke_write()['run']
        source = self.checkout / 'source.py'
        action = {'action': 'focused-check', 'cause': 'Check the answer',
                  'producer': 'coordinator', 'effects': []}
        for version, answer, outcome in [('v1', 43, 'observed'), ('v2', 44, 'failed')]:
            source.write_text(f'answer = {answer}\n')
            run = self.transition(run, 'dispatch', dict(action, id=version, candidate=version))['run']
            check = subprocess.run([sys.executable, '-B', '-c', 'import source; assert source.answer == 43'],
                                   cwd=self.checkout, capture_output=True, text=True)
            self.assertEqual(check.returncode, 0 if outcome == 'observed' else 1)
            run = self.transition(run, 'record', {
                'id': f'{version}-result', 'action_id': version, 'producer': 'reader', 'outcome': outcome,
                'summary': 'Checked the exact candidate.', 'evidence_refs': [f'{version} exit {check.returncode}'],
            })['run']
        self.transition(run, 'close', {'mode': 'local'}, expected=2)
        self.assertNotIn('v1 exit 0', run['decisive_evidence_refs'])
        self.assertNotIn('v2 exit 1', run['decisive_evidence_refs'])

    def test_arbitrary_qa_script_and_unbound_change_cannot_fabricate_a_pass(self):
        run = self.invoke_write()['run']
        qa = self.base / 'fake-qa.py'
        qa.write_text('import json\nprint(json.dumps({"candidate": "fake", "status": "PASS"}))\n')
        folder = self.checkout / 'docs/specs/unrelated'
        folder.mkdir(parents=True)
        payload = {'mode': 'validated', 'change_id': 'unrelated', 'candidate': 'fake',
                   'qa_cli': str(qa), 'environments': {}}
        error = self.transition(run, 'close', payload, expected=2)
        self.assertTrue('qa' in error.lower() or 'contract' in error.lower())


if __name__ == '__main__':
    unittest.main()
