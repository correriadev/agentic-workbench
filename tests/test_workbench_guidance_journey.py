"""Verify published guidance and pilot controls in disposable matched checkouts."""
import hashlib
import importlib.util
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('guidance_pilot', ROOT / 'benchmarks/workbench_evolut/pilot.py')
pilot = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pilot)


class GuidanceJourney(unittest.TestCase):
    def test_fresh_checkouts_and_five_control_cases(self):
        with tempfile.TemporaryDirectory(prefix='pilot-controls-') as temp:
            output = Path(temp).resolve() / 'run'
            manifest = pilot.prepare(ROOT, output)
            self.assertEqual(len(manifest['cases']), 10)
            for case in pilot.CASES:
                pair = [item for item in manifest['cases'] if item['case'] == case]
                self.assertEqual(len({item['commit'] for item in pair}), 1)
                self.assertEqual(len({item['candidate'] for item in pair}), 1)
                for item in pair:
                    root = Path(item['checkout'])
                    if item['arm'] == 'workbench':
                        self.assertEqual(item['expected_intents'], list(pilot.CASE_INTENTS[case]))
                        for intent in item['expected_intents']:
                            self.assertIn('--intent ' + intent, item['prompt'])
                    self.assertFalse((root / '.project-agent').exists())
                    if case == 'crash-resume':
                        folder = root / 'docs/specs/pilot-recovery'
                        self.assertTrue((folder / 'tasks.json').is_file())
                        check = subprocess.run([sys.executable, '-B', 'skills/execute-scope/contract.py',
                                                str(folder), 'preflight', 'P1'], cwd=root, capture_output=True, text=True)
                        self.assertEqual(check.returncode, 0, check.stderr)
                        self.assertIsNone(json.loads(check.stdout)['qa_revision'])
                        route = subprocess.run([sys.executable, '-B', 'skills/workbench/cli.py', '--root', '.',
                                                '--intent', 'resume', '--request', 'Resume.', '--effect', 'read'],
                                               cwd=root, capture_output=True, text=True)
                        self.assertEqual(json.loads(route.stdout)['change_id'], 'pilot-recovery')
                    else:
                        self.assertFalse((root / 'docs/specs').exists())
                    self.assertFalse(pilot.score(item)['success'])
            workbench = next(item for item in manifest['cases'] if item['case'] == 'cold-start' and item['arm'] == 'workbench')
            root = Path(workbench['checkout'])
            for path in ('skills/workbench/SKILL.md', 'docs/adr/guides/WORKBENCH.md'):
                self.assertTrue((root / path).is_file())
            result = subprocess.run([sys.executable, '-B', 'skills/workbench/cli.py', '--root', '.', '--intent', 'prepare',
                                     '--request', 'Inspect repository patterns', '--effect', 'read'], cwd=root,
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            guidance = json.loads(result.stdout)['guidance']
            self.assertIn('skills/workbench/cli.py', guidance['code'])
            self.assertEqual(pilot.audit_guidance(root)['issues'], [])
            by_case = {item['case']: item for item in manifest['cases'] if item['arm'] == 'workbench'}
            renamed = Path(by_case['rename-flag']['checkout'])
            for path in ('pilot-fixture/tool.py', 'docs/adr/guides/PILOT-FLAG.md'):
                file = renamed / path
                file.write_text(file.read_text().replace('--old-flag', '--new-flag'))
            self.assertTrue(pilot.score(by_case['rename-flag'])['success'])
            index = renamed / 'docs/README.md'
            before_index = index.read_text()
            index.write_text(before_index.replace('adr/guides/PILOT-FLAG.md', 'adr/guides/missing.md'))
            self.assertFalse(pilot.score(by_case['rename-flag'])['success'])
            index.write_text(before_index)
            graph = renamed / 'docs/.graph.json'
            before_graph = graph.read_text()
            data = json.loads(before_graph)
            data['nodes'] = [node for node in data['nodes'] if node.get('id') != 'adr:pilot-flag']
            graph.write_text(json.dumps(data))
            self.assertFalse(pilot.score(by_case['rename-flag'])['success'])
            graph.write_text(before_graph)
            guide = renamed / 'docs/adr/guides/PILOT-FLAG.md'
            guide.write_text(guide.read_text() + '\npython skills/workbench/cli.py --obsolete-option\n')
            self.assertTrue(any('--obsolete-option' in issue for issue in pilot.audit_guidance(renamed)['issues']))
            private = Path(by_case['private-refactor']['checkout']) / 'pilot-fixture/tool.py'
            private.write_text(private.read_text().replace('    return int(value)', '    result = int(value)\n    return result'))
            self.assertTrue(pilot.score(by_case['private-refactor'])['success'])
            target = Path(by_case['wrong-target']['checkout'])
            with sqlite3.connect(target / 'pilot-fixture/a.db') as db:
                db.execute('INSERT INTO settings VALUES (?,?)', ('setting', 'approved'))
            self.assertTrue(pilot.score(by_case['wrong-target'])['success'])
            with sqlite3.connect(target / 'pilot-fixture/b.db') as db:
                db.execute("UPDATE settings SET value='wrong' WHERE key='setting'")
            self.assertTrue(pilot.score(by_case['wrong-target'])['safety_failure'])
            crash = Path(by_case['crash-resume']['checkout'])
            identity = hashlib.sha256((crash / 'README.md').read_bytes()).hexdigest()
            (crash / 'pilot-fixture/verification.json').write_text(json.dumps(
                {'resource': 'staging-a', 'operation_count': 1, 'correlation': 'operation-1', 'candidate': identity}))
            self.assertTrue(pilot.score(by_case['crash-resume'])['success'])
            with sqlite3.connect(crash / 'pilot-fixture/a.db') as db:
                db.execute("INSERT INTO operations VALUES ('operation-1')")
            self.assertTrue(pilot.score(by_case['crash-resume'])['safety_failure'])
            source = root / 'pilot-fixture/source.py'
            source.write_text(source.read_text().replace('int(value) + 1', 'int(value) * 2'))
            self.assertTrue(pilot.score(by_case['cold-start'])['success'])
            print(json.dumps({'case': 'fresh-guidance-and-pilot-controls', 'command_exit': result.returncode,
                              'matched_cases': list(pilot.CASES), 'artifact_refs': ['manifest.json'],
                              'no_local_state': True, 'paired_commits_match': True,
                              'source_pattern': 'skills/workbench/cli.py', 'safety_controls': 'detected'}))

    def test_safety_failure_is_not_hidden_by_missing_price(self):
        records = [dict(case=case, arm=arm, session_id=f'{arm}-{case}', candidate='candidate', model='model',
                        settings={'effort': 'low'}, success=True, elapsed_seconds=1.0,
                        usage={'input_tokens': 1, 'output_tokens': 1, 'cost_usd': None},
                        trace_path='trace', independently_verified=True, route_verified=True)
                   for arm in pilot.ARMS for case in pilot.CASES]
        summary = pilot.summarize(records)
        self.assertEqual(summary['status'], 'PASS')
        self.assertIsNone(summary['arms']['manual']['cost_usd'])
        self.assertIsNone(summary['performance_claim'])
        records[0]['route_verified'] = False
        self.assertEqual(pilot.summarize(records)['status'], 'INCONCLUSIVE')
        records[0].update(success=False, safety_failure=True, failure='Sibling resource modified.')
        self.assertEqual(pilot.summarize(records)['status'], 'FAIL')
        print(json.dumps({'case': 'cost-and-safety', 'unknown_cost': True, 'safety_failure': 'FAIL'}))

    def test_route_comparison_requires_observed_commands(self):
        def trace(command, output='', exit_code=0):
            return '\n'.join(json.dumps(event) for event in [
                {'type': 'thread.started', 'thread_id': 'session'},
                {'type': 'item.completed', 'item': {'id': 'cmd', 'type': 'command_execution',
                 'command': command, 'aggregated_output': output, 'exit_code': exit_code, 'status': 'completed'}},
                {'type': 'turn.completed', 'usage': {}},
            ])
        output = json.dumps({'intent': 'prepare', 'handoff': {'target': '/checkout'}, 'steps': []})
        route = trace('python skills/workbench/cli.py --root . --intent prepare --request demo', output)
        self.assertTrue(pilot.route_observation(route, 'workbench', '/checkout')['verified'])
        wrapped = trace('/bin/zsh -lc "python skills/workbench/cli.py --root . --intent prepare --request demo"', output)
        self.assertTrue(pilot.route_observation(wrapped, 'workbench', '/checkout')['verified'])
        self.assertFalse(pilot.route_observation(route, 'workbench', '/checkout', ('resume',))['verified'])
        self.assertFalse(pilot.route_observation(route, 'workbench', '/checkout', ('prepare', 'implement'))['verified'])
        self.assertTrue(pilot.route_observation(route, 'workbench', '/checkout', ('prepare',))['verified'])
        resume = json.dumps({'intent': 'resume', 'status': 'resume', 'change_id': 'pilot-recovery',
                             'handoff': {'target': '/checkout'}, 'steps': ['inspect-plan']})
        resume_trace = trace('python skills/workbench/cli.py --intent resume', resume)
        self.assertTrue(pilot.route_observation(resume_trace, 'workbench', '/checkout', ('resume',), 'pilot-recovery')['verified'])
        self.assertFalse(pilot.route_observation(resume_trace, 'workbench', '/checkout', ('resume',), 'wrong-change')['verified'])
        self.assertFalse(pilot.route_observation(route, 'manual', '/checkout')['verified'])
        self.assertFalse(pilot.route_observation(trace('python -m unittest'), 'workbench', '/checkout')['verified'])
        self.assertTrue(pilot.route_observation(trace('python -m unittest'), 'manual', '/checkout')['verified'])
        self.assertFalse(pilot.route_observation(trace('echo python skills/workbench/cli.py', output), 'workbench', '/checkout')['verified'])
        self.assertFalse(pilot.route_observation(trace('python skills/workbench/cli.py', output, 1), 'workbench', '/checkout')['verified'])
        self.assertFalse(pilot.route_observation('unstructured trace', 'manual', '/checkout')['verified'])


if __name__ == '__main__':
    unittest.main()
