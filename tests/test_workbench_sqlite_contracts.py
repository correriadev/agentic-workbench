"""Exercise the SQLite contract backend through real command-line boundaries."""
import importlib.util
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import unittest

import test_workbench_closure as closure
import test_workbench_sqlite_store as store


ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / 'skills/qa-scope/tests/test_target_guard.py'
spec = importlib.util.spec_from_file_location('sqlite_target_fixture', TARGET)
target = importlib.util.module_from_spec(spec)
spec.loader.exec_module(target)
STATE = store.STATE
NEW = ROOT / 'skills/new-scope/contract.py'
EXEC = ROOT / 'skills/execute-scope/contract.py'
QA = ROOT / 'skills/qa-scope/contract.py'
GUARD = ROOT / 'skills/execute-scope/guarded_write.py'


class SQLiteContracts(unittest.TestCase):
    def target_fixture(self, sibling=False, git=False):
        value = target.TargetGuard('runTest')
        value.setUp()
        self.addCleanup(value.doCleanups)
        with sqlite3.connect(value.a) as db:
            db.execute('INSERT INTO entries VALUES (?,?)', ('required-key', 'present'))
        if git:
            initialized = subprocess.run(['git', '-C', str(value.root), 'init', '-q'], text=True, capture_output=True)
            self.assertEqual(initialized.returncode, 0, initialized.stderr)
        STATE.prepare(value.root, authorized=True)
        value.plan(value.b if sibling else value.a)
        imported = STATE.import_legacy(value.root, 'target')
        STATE.activate_sqlite(value.root, 'target', expected=imported['revisions'], authorized=True)
        for name in ('tasks.json', 'qa.json'):
            (value.folder / name).unlink()
        return value

    def run_cli(self, value, cli, *args, payload=None, expected=0):
        result = subprocess.run([sys.executable, '-B', str(cli), str(value.folder), *args, '--storage', 'sqlite'],
                                input=json.dumps(payload) if payload is not None else None, text=True, capture_output=True)
        self.assertEqual(result.returncode, expected, result.stderr or result.stdout)
        return json.loads(result.stdout) if result.stdout else result.stderr

    def record_start(self, value, candidate):
        document, digest = STATE.read_canonical(value.root, 'target', 'tasks.json')
        definition = {'cwd': str(value.root), 'check': value.check}
        document['evidence'].append(dict(id='start-sqlite', event='started', task_id='T1', check_id='write',
            definition=definition, definition_digest=target.canonical(definition), qa_revision=value.revision,
            candidate=candidate, environment='staging fixture'))
        self.run_cli(value, EXEC, 'build', '--expect', digest, payload=document)

    def test_real_guard_and_qa_use_live_sqlite_without_json_files(self):
        value = self.target_fixture()
        candidate = self.run_cli(value, QA, 'candidate', '--project-root', str(value.root))['candidate']
        self.assertTrue(candidate.startswith('sha256:v5:'))
        selected = self.run_cli(value, EXEC, 'preflight', 'T1')
        self.assertEqual(selected['task']['status'], 'in_progress')
        self.record_start(value, candidate)
        observation = self.run_cli(value, GUARD, 'T1', 'write', '--qa-cli', str(QA), '--project-root', str(value.root))
        self.assertEqual(observation['target_observation']['identity'], {'resource': 'staging-a'})
        self.assertEqual(observation['observed_values'], {'rows': [['changed', 'yes']]})
        self.assertEqual(value.rows(value.b), [('required-key', 'present')])
        artifact = value.root / '.workbench/evidence/result.json'
        artifact.parent.mkdir(parents=True, exist_ok=True)
        observation['attempt_id'] = 'start-sqlite'
        artifact.write_text(json.dumps(observation))
        document, digest = STATE.read_canonical(value.root, 'target', 'tasks.json')
        document['evidence'].append(dict(id='result-sqlite', event='result', attempt_id='start-sqlite', status='observed',
            candidate_after=candidate, environment_after='staging fixture', artifact_ref='.workbench/evidence/result.json',
            exit_code=0, test_refs=['tests/adapter.py'], assertions=['Entry is present'],
            observed_values=observation['observed_values'], target_observation=observation['target_observation']))
        self.run_cli(value, EXEC, 'build', '--expect', digest, payload=document)
        document, digest = STATE.read_canonical(value.root, 'target', 'tasks.json')
        document['tasks'][0].update(status='completed', phase='completed')
        self.run_cli(value, EXEC, 'build', '--expect', digest, payload=document)
        qa, digest = STATE.read_canonical(value.root, 'target', 'qa.json')
        assessment = value.assessment(candidate)
        assessment['findings'][0]['evidence_ids'] = ['result-sqlite']
        self.run_cli(value, QA, 'qa-check', '--expect', digest, payload=assessment)
        summary = self.run_cli(value, QA, 'summary', '--project-root', str(value.root), '--require-pass',
                               '--environment-json', json.dumps({'T1/write': 'staging fixture'}))
        self.assertEqual(summary['status'], 'PASS')
        self.assertEqual(STATE.get_change(value.root, 'target')['assessments'][-1]['id'], 'assessment')
        self.assertFalse((value.folder / 'tasks.json').exists())
        self.assertFalse((value.folder / 'qa.json').exists())

    def test_guard_rejects_sibling_with_sqlite_candidate(self):
        value = self.target_fixture(sibling=True)
        candidate = self.run_cli(value, QA, 'candidate', '--project-root', str(value.root))['candidate']
        self.record_start(value, candidate)
        result = subprocess.run([sys.executable, '-B', str(GUARD), str(value.folder), 'T1', 'write',
                                 '--qa-cli', str(QA), '--project-root', str(value.root), '--storage', 'sqlite'],
                                text=True, capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('identity', result.stderr.lower())
        self.assertEqual(value.rows(value.a), [('required-key', 'present')])
        self.assertEqual(value.rows(value.b), [('required-key', 'present')])

    def test_new_scope_projects_from_sqlite_after_legacy_json_removal(self):
        value = closure.PlannedClosure('runTest')
        value.setUp()
        self.addCleanup(value.doCleanups)
        STATE.prepare(value.root, authorized=True)
        imported = STATE.import_legacy(value.root, 'closure')
        STATE.activate_sqlite(value.root, 'closure', expected=imported['revisions'], authorized=True)
        for name in ('tasks.json', 'qa.json'):
            (value.folder / name).unlink()
        projection = self.run_cli(value, NEW, 'export-execute-scope')
        self.assertEqual([item['id'] for item in projection['tasks']], ['T1'])
        self.assertTrue(projection['evidence'])
        self.assertFalse((value.folder / 'tasks.json').exists())
        self.assertFalse((value.folder / 'qa.json').exists())

    def test_sqlite_candidate_ignores_only_other_identified_operational_state(self):
        value = self.target_fixture(git=True)
        def candidate():
            return self.run_cli(value, QA, 'candidate', '--project-root', str(value.root))['candidate']
        before = candidate()
        other = value.root / 'docs/specs/other'
        for op in ('init', 'render-scope'):
            run = subprocess.run([sys.executable, '-B', str(NEW), str(other), op], text=True, capture_output=True)
            self.assertEqual(run.returncode, 0, run.stderr)
        (other / 'tasks.json').write_text('{"change_id":"other","tasks":[]}\n')
        self.assertEqual(candidate(), before)
        guide = other / 'guide.md'
        guide.write_text('Important project guidance.\n')
        self.assertNotEqual(candidate(), before)
        guide.unlink()
        self.assertEqual(candidate(), before)
        for args in (('add', '-f', 'docs/specs/other/tasks.json'),):
            run = subprocess.run(['git', '-C', str(value.root), *args], text=True, capture_output=True)
            self.assertEqual(run.returncode, 0, run.stderr)
        tracked = candidate()
        self.assertNotEqual(tracked, before)
        (other / 'tasks.json').write_text('{"tracked":"changed"}\n')
        self.assertNotEqual(candidate(), tracked)


if __name__ == '__main__':
    unittest.main()
