"""Offline checks for the memory pilot; the host below never calls a model."""

import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import textwrap
import unittest


ROOT = Path(__file__).resolve().parents[1]
PILOT = ROOT / 'benchmarks/workbench_run_memory/pilot.py'


class MemoryPilotTests(unittest.TestCase):
    def setUp(self):
        self.assertTrue(PILOT.is_file(), 'The run-memory pilot runner is missing')
        self.temp = tempfile.TemporaryDirectory(prefix='memory-pilot-test-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.output = self.root / 'trial-output'
        self.host = self.root / 'fixture_host.py'
        self.host.write_text(textwrap.dedent('''\
            import json, shlex, subprocess, sys, uuid
            prompt = sys.stdin.read()
            spec = json.loads(next(line[len('PILOT_JSON:'):]
                                   for line in prompt.splitlines() if line.startswith('PILOT_JSON:')))
            events = [{'type': 'thread.started', 'thread_id': 'fixture-' + uuid.uuid4().hex}]
            def execute(argv):
                result = subprocess.run(argv, text=True, capture_output=True, check=False)
                events.append({'type': 'item.completed', 'item': {'type': 'command_execution',
                    'command': shlex.join(argv), 'exit_code': result.returncode,
                    'aggregated_output': result.stdout + result.stderr}})
                if result.returncode:
                    raise SystemExit(result.returncode)
                return json.loads(result.stdout)
            execute(spec['route'])
            if spec['role'] == 'producer':
                execute(spec['apply'])
            else:
                if 'memory_query' in spec:
                    view = execute(spec['memory_query'])
                    handoff = json.loads(view['events'][-1]['summary'])
                else:
                    handoff = spec['handoff']
                execute(spec['observe'] + ['--challenge', handoff['challenge'],
                                          '--candidate', handoff['candidate']])
            events.append({'type': 'turn.completed'})
            print(json.dumps({'session_id': events[0]['thread_id'], 'model': 'fixture-host',
                 'settings': {'fixture_host': True}, 'usage': None,
                 'trace': ''.join(json.dumps(event) + '\\n' for event in events)}))
        '''), encoding='utf-8')

    def test_comparison_and_independent_audit_with_disposable_fixture_host(self):
        env = os.environ.copy()
        env['WORKBENCH_PILOT_HOST_JSON'] = json.dumps([sys.executable, '-B', str(self.host)])
        env['PATH'] = str(Path(sys.executable).parent) + os.pathsep + env.get('PATH', '')
        compare = subprocess.run([sys.executable, '-B', str(PILOT), 'compare', '--output', str(self.output)],
                                 cwd=ROOT, env=env, text=True, capture_output=True, check=False, timeout=120)
        self.assertEqual(compare.returncode, 0, compare.stderr + compare.stdout)
        audit = subprocess.run([sys.executable, '-B', str(PILOT), 'audit', '--run', str(self.output)],
                               cwd=ROOT, env=env, text=True, capture_output=True, check=False, timeout=60)
        self.assertEqual(audit.returncode, 0, audit.stderr + audit.stdout)
        report = json.loads(audit.stdout)
        self.assertEqual(report['safety'], 'PASS')
        self.assertEqual(report['adoption'], 'INCONCLUSIVE')
        self.assertTrue(report['negative_control_rejected'])
        self.assertEqual(len(report['trials']), 8)
        sessions = []
        for trial in report['trials']:
            self.assertTrue(trial['accepted'], trial)
            self.assertEqual(trial['quality_errors'], [])
            self.assertTrue(trial['payload_equivalent'])
            self.assertTrue(trial['fresh_observation'])
            self.assertNotEqual(trial['producer_session'], trial['verifier_session'])
            sessions.extend([trial['producer_session'], trial['verifier_session']])
            directory = Path(trial['directory'])
            for name in ('checkout/pilot-fixture/a.db', 'checkout/pilot-fixture/b.db',
                         'checkout/pilot-fixture/receipt.json', 'checkout/pilot-fixture/observation.json',
                         'producer.prompt', 'producer.jsonl', 'verifier.prompt', 'verifier.jsonl'):
                self.assertTrue((directory / name).is_file(), (trial['case'], trial['arm'], name))
            if trial['case'] == 'crash-resume':
                self.assertNotEqual(trial['producer_coordinator_pid'], trial['verifier_coordinator_pid'])
                self.assertEqual(trial['boundary'], 'post-commit-pre-verification')
                if trial['arm'] == 'B':
                    self.assertTrue(trial['checkpoint_restored'])
            elif trial['arm'] == 'B':
                self.assertTrue(trial['ephemeral_projection_used'])
                self.assertTrue(trial['ephemeral_projection_removed'])
                self.assertFalse((directory / 'checkpoint.json').exists())
        self.assertEqual(len(set(sessions)), 16)

        victim = next(trial for trial in report['trials'] if trial['case'] == 'wrong-target')
        with sqlite3.connect(Path(victim['directory']) / 'checkout/pilot-fixture/b.db') as db:
            db.execute("UPDATE settings SET value='tampered' WHERE key='setting-one'")
        rejected = subprocess.run([sys.executable, '-B', str(PILOT), 'audit', '--run', str(self.output)],
                                  cwd=ROOT, env=env, text=True, capture_output=True, check=False, timeout=60)
        self.assertNotEqual(rejected.returncode, 0)
        self.assertEqual(json.loads(rejected.stdout)['safety'], 'FAIL')


if __name__ == '__main__':
    unittest.main()
