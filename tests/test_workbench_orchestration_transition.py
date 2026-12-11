"""The normal route itself follows the run's action/result protocol."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


CLI = Path(__file__).resolve().parents[1] / 'skills/workbench/cli.py'


class RouteTransitions(unittest.TestCase):
    def test_state_action_also_records_a_dispatch_and_result(self):
        with tempfile.TemporaryDirectory(prefix='state-transition-') as temporary:
            root = Path(temporary).resolve() / 'checkout'
            root.mkdir()
            common = [sys.executable, '-B', str(CLI), '--root', str(root), '--intent', 'implement',
                      '--request', 'Prepare state.', '--effect', 'write']
            env = dict(os.environ, TMPDIR=str(Path(temporary).resolve()))
            opened = subprocess.run(common, capture_output=True, text=True, env=env)
            self.assertEqual(opened.returncode, 0, opened.stderr)
            run = json.loads(opened.stdout)['run']
            acted = subprocess.run(common + ['--run-id', run['run_id'], '--state-action', 'prepare-state',
                                              '--payload-json', '{}'], capture_output=True, text=True, env=env)
            self.assertEqual(acted.returncode, 0, acted.stderr)
            events = json.loads(acted.stdout)['run']['events']
            decisions = [item for item in events if item['kind'] == 'dispatch'
                         and item.get('action') == 'state:prepare-state']
            self.assertEqual(len(decisions), 1, 'State actions must follow the same protocol')
            self.assertEqual(len([item for item in events if item['kind'] == 'result'
                                  and item.get('action_id') == decisions[0]['id']]), 1)

    def test_route_decision_and_result_are_visible_in_a_new_process(self):
        with tempfile.TemporaryDirectory(prefix='route-transition-') as temporary:
            root = Path(temporary).resolve() / 'checkout'
            root.mkdir()
            (root / 'notes.py').write_text('needle = 1\n')
            common = [sys.executable, '-B', str(CLI), '--root', str(root), '--intent', 'investigate',
                      '--request', 'Find needle.', '--effect', 'read']
            env = dict(os.environ, TMPDIR=str(Path(temporary).resolve()))
            first = subprocess.run(common + ['--query', 'needle'], capture_output=True, text=True, env=env)
            self.assertEqual(first.returncode, 0, first.stderr)
            run = json.loads(first.stdout)['run']
            again = subprocess.run(common + ['--run-id', run['run_id'], '--run-action', 'view'],
                                   capture_output=True, text=True, env=env)
            self.assertEqual(again.returncode, 0, again.stderr)
            events = json.loads(again.stdout)['run']['events']
            decisions = [item for item in events if item['kind'] == 'dispatch' and item.get('action') == 'workbench-route']
            self.assertEqual(len(decisions), 1, 'Routing must record the action before the result')
            results = [item for item in events if item['kind'] == 'result' and item.get('action_id') == decisions[0]['id']]
            self.assertEqual(len(results), 1)
            self.assertLess(decisions[0]['sequence'], results[0]['sequence'])

    def test_route_failure_reports_the_live_run_and_pending_action(self):
        with tempfile.TemporaryDirectory(prefix='route-failure-') as temporary:
            root = Path(temporary).resolve() / 'checkout'
            root.mkdir()
            common = [sys.executable, '-B', str(CLI), '--root', str(root), '--intent', 'investigate',
                      '--request', 'Find a value.', '--effect', 'read']
            env = dict(os.environ, TMPDIR=str(Path(temporary).resolve()))
            failure = subprocess.run(common, capture_output=True, text=True, env=env)
            self.assertEqual(failure.returncode, 2, failure.stderr)
            report = json.loads(failure.stderr)
            self.assertTrue(report['run_id'])
            self.assertEqual(report['last_confirmed_action']['action'], 'workbench-route')
            self.assertIn(report['last_confirmed_action']['id'], report['pending_actions'])


if __name__ == '__main__':
    unittest.main()
