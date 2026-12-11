"""Exercise target-bound writes and QA closure through the published CLIs."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SKILLS = Path(__file__).resolve().parents[2]
QA = SKILLS / 'qa-scope/contract.py'
EXECUTE = SKILLS / 'execute-scope/contract.py'
GUARD = SKILLS / 'execute-scope/guarded_write.py'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def canonical(value):
    return sha(json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(',', ':')).encode())


ADAPTER = '''import sqlite3

class Resource:
    def __init__(self, config):
        self.path = config['path']
    def __enter__(self):
        self.db = sqlite3.connect(self.path)
        self.db.execute('BEGIN IMMEDIATE')
        return self
    def __exit__(self, kind, value, trace):
        if kind:
            self.db.rollback()
        else:
            self.db.commit()
        self.db.close()
    def identity(self):
        return {'resource': self.db.execute('SELECT name FROM identity').fetchone()[0]}
    def check(self, preconditions):
        count = self.db.execute('SELECT COUNT(*) FROM entries WHERE key=?', (preconditions['key'],)).fetchone()[0]
        return count == (0 if preconditions.get('state') == 'absent' else 1)
    def write(self, operation):
        self.db.execute('INSERT INTO entries VALUES (?, ?)', (operation['key'], operation['value']))
    def read(self, request):
        # A separate connection cannot see an uncommitted write.
        with sqlite3.connect(self.path) as observer:
            return {'rows': observer.execute('SELECT key, value FROM entries WHERE key=?', (request['key'],)).fetchall()}

def bind(config):
    return Resource(config)
'''


class TargetGuard(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.root = self.base / 'project'
        self.folder = self.root / 'docs/specs/target'
        self.folder.mkdir(parents=True)
        (self.root / 'tests').mkdir()
        (self.root / 'tests/adapter.py').write_text(ADAPTER)
        self.a, self.b = self.base / 'staging-a.db', self.base / 'staging-b.db'
        import sqlite3
        for path, name in ((self.a, 'staging-a'), (self.b, 'staging-b')):
            with sqlite3.connect(path) as db:
                db.executescript('CREATE TABLE identity(name TEXT); CREATE TABLE entries(key TEXT, value TEXT);')
                db.execute('INSERT INTO identity VALUES (?)', (name,))
        with sqlite3.connect(self.b) as db:
            db.execute('INSERT INTO entries VALUES (?, ?)', ('required-key', 'present'))
        scope = b'A1 Apply only to the intended resource.\nR1 Incorrect target or missing prerequisite.\n'
        (self.folder / 'SCOPE.md').write_bytes(scope)
        self.scope = sha(scope)
        self.target = dict(identity={'resource': 'staging-a'}, provenance='Approved staging resource ID',
                           expected_values={'rows': [['changed', 'yes']]})
        obligation = dict(id='QA-1', acceptance_ids=['A1'], risk_ids=['R1'], blocking=True,
                          status='ready', pending_reason=None, failure_to_detect='Wrong resource',
                          preconditions=['Required key exists'], stimulus='Apply a change',
                          observables=['Resource identity and stored entry'], assertions=['Entry is present'],
                          environment='staging fixture', artifacts=['JSON observation'],
                          source_refs=['tests/adapter.py'], target=self.target)
        self.contract = dict(change_id='target', scope_revision=self.scope,
                             risk_coverage=[dict(risk_id='R1', obligation_ids=['QA-1'])],
                             obligations=[obligation])
        self.revision = canonical(self.contract)

    def call(self, cli, *args, payload=None):
        if cli == GUARD:
            args = (*args, '--qa-cli', str(QA), '--project-root', str(self.root))
        return subprocess.run([sys.executable, '-B', str(cli), str(self.folder), *args],
                              input=json.dumps(payload) if payload is not None else None,
                              capture_output=True, text=True)

    def publish(self, cli, op, payload, name):
        path = self.folder / name
        old = sha(path.read_bytes()) if path.exists() else 'absent'
        result = self.call(cli, op, '--expect', old, payload=payload)
        self.assertEqual(result.returncode, 0, result.stderr)

    def plan(self, target_path, *, preconditions=None, operation=None, read=None, runtime_artifacts=None):
        self.publish(QA, 'qa-plan', self.contract, 'qa.json')
        self.check = dict(id='write', command='guarded_write', qa_ids=['QA-1'], files=['tests/adapter.py'],
                          guarded_write=dict(adapter='tests/adapter.py', config={'path': str(target_path)},
                                             preconditions=preconditions or {'key': 'required-key'},
                                             operation=operation or {'key': 'changed', 'value': 'yes'},
                                             read=read or {'key': 'changed'}))
        if runtime_artifacts:
            self.check['runtime_artifacts'] = runtime_artifacts
        self.task = dict(id='T1', kind='evidence', project_path=str(self.root), files_allowed=[],
                         evidence_checks=[self.check], depends_on=[], status='pending', phase='evidence_pending')
        self.plan_doc = dict(change_id='target', scope_revision=self.scope, qa_revision=self.revision,
                             tasks=[self.task], evidence=[])
        self.publish(EXECUTE, 'plan', self.plan_doc, 'tasks.json')
        self.task['status'] = 'in_progress'
        self.publish(EXECUTE, 'build', self.plan_doc, 'tasks.json')

    def rows(self, path):
        import sqlite3
        with sqlite3.connect(path) as db:
            return db.execute('SELECT key, value FROM entries ORDER BY key').fetchall()

    def start(self, candidate, runtime_artifacts=None):
        definition = dict(cwd=str(self.root), check=self.check)
        event = dict(id='start', event='started', task_id='T1', check_id='write',
            definition=definition, definition_digest=canonical(definition), qa_revision=self.revision,
            candidate=candidate, environment='staging fixture')
        if runtime_artifacts is not None:
            event['runtime_artifacts'] = runtime_artifacts
        self.plan_doc['evidence'].append(event)
        self.publish(EXECUTE, 'build', self.plan_doc, 'tasks.json')

    def finish(self, candidate, observation):
        artifact = self.root / '.workbench/evidence/result.json'
        artifact.parent.mkdir(parents=True, exist_ok=True)
        observation.setdefault('attempt_id', 'start')
        artifact.write_text(json.dumps(observation))
        event = dict(id='result', event='result', attempt_id='start', status='observed',
            candidate_after=candidate, environment_after='staging fixture', artifact_ref='.workbench/evidence/result.json',
            exit_code=0, test_refs=['adapter'], assertions=['Entry is present'],
            observed_values=observation['observed_values'], target_observation=observation['target_observation'])
        if 'runtime_artifacts_after' in observation:
            event['runtime_artifacts_after'] = observation['runtime_artifacts_after']
        self.plan_doc['evidence'].append(event)
        self.publish(EXECUTE, 'build', self.plan_doc, 'tasks.json')
        self.task.update(status='completed', phase='completed')
        self.publish(EXECUTE, 'build', self.plan_doc, 'tasks.json')

    def assessment(self, candidate):
        return dict(id='assessment', candidate=candidate, scope_revision=self.scope, qa_revision=self.revision,
                    status='PASS', findings=[dict(id='QA-1', status='PASS', rationale='Observed', evidence_ids=['result'])])

    def candidate(self):
        result = self.call(QA, 'candidate', '--project-root', str(self.root))
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)['candidate']

    def test_wrong_target_and_missing_key_are_refused_before_write(self):
        self.plan(self.b)
        self.start(self.candidate())
        result = self.call(GUARD, 'T1', 'write')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('identity', result.stderr.lower())
        self.assertEqual(self.rows(self.a), [])
        self.assertEqual(self.rows(self.b), [('required-key', 'present')])

    def test_missing_key_on_intended_target_is_refused(self):
        self.plan(self.a)
        self.start(self.candidate())
        result = self.call(GUARD, 'T1', 'write')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('precondition', result.stderr.lower())
        self.assertEqual(self.rows(self.a), [])
        self.assertEqual(self.rows(self.b), [('required-key', 'present')])
        retry = self.call(GUARD, 'T1', 'write')
        self.assertNotEqual(retry.returncode, 0)
        self.assertIn('already used', retry.stderr.lower())

    def test_query_failure_is_not_an_absent_key(self):
        self.plan(self.a)
        self.start(self.candidate())
        import sqlite3
        with sqlite3.connect(self.a) as db:
            db.execute('DROP TABLE entries')
        result = self.call(GUARD, 'T1', 'write')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('query failed', result.stderr.lower())
        self.assertNotIn('precondition not met', result.stderr.lower())

    def assert_changed_candidate_is_refused(self, changed):
        import sqlite3
        with sqlite3.connect(self.a) as db:
            db.execute('INSERT INTO entries VALUES (?, ?)', ('required-key', 'present'))
        self.plan(self.a)
        self.start(self.candidate())
        path = self.root / changed
        path.write_text((path.read_text() if path.exists() else '') + '\n# changed after start\n')
        result = self.call(GUARD, 'T1', 'write')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('candidate', result.stderr.lower())
        self.assertEqual(self.rows(self.a), [('required-key', 'present')])

    def test_changed_adapter_is_refused_before_write(self):
        self.assert_changed_candidate_is_refused('tests/adapter.py')

    def test_changed_candidate_is_refused_before_write(self):
        self.assert_changed_candidate_is_refused('other-source.txt')

    def test_changed_declared_runtime_artifact_is_refused_before_write(self):
        import sqlite3
        with sqlite3.connect(self.a) as db:
            db.execute('INSERT INTO entries VALUES (?, ?)', ('required-key', 'present'))
        runtime = self.root / 'build/provider.bin'
        runtime.parent.mkdir()
        runtime.write_bytes(b'approved runtime')
        self.contract['candidate_policy'] = {'generated_outputs': ['build']}
        self.revision = canonical(self.contract)
        self.plan(self.a, runtime_artifacts=['build/provider.bin'])
        candidate = self.candidate()
        before = {'build/provider.bin': 'sha256:' + sha(runtime.read_bytes())}
        self.start(candidate, runtime_artifacts=before)
        runtime.write_bytes(b'changed runtime')
        self.assertEqual(self.candidate(), candidate)
        result = self.call(GUARD, 'T1', 'write')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('runtime artifact', result.stderr.lower())
        self.assertEqual(self.rows(self.a), [('required-key', 'present')])

    def test_stable_declared_runtime_artifact_is_recorded_after_write(self):
        import sqlite3
        with sqlite3.connect(self.a) as db:
            db.execute('INSERT INTO entries VALUES (?, ?)', ('required-key', 'present'))
        runtime = self.root / 'build/provider.bin'
        runtime.parent.mkdir()
        runtime.write_bytes(b'approved runtime')
        self.contract['candidate_policy'] = {'generated_outputs': ['build']}
        self.revision = canonical(self.contract)
        self.plan(self.a, runtime_artifacts=['build/provider.bin'])
        candidate = self.candidate()
        before = {'build/provider.bin': 'sha256:' + sha(runtime.read_bytes())}
        self.start(candidate, runtime_artifacts=before)
        result = self.call(GUARD, 'T1', 'write')
        self.assertEqual(result.returncode, 0, result.stderr)
        observed = json.loads(result.stdout)
        self.assertEqual(observed['runtime_artifacts_after'], before)
        self.finish(candidate, observed)
        self.publish(QA, 'qa-check', self.assessment(candidate), 'qa.json')

    def test_positive_readback_and_blocking_cli_summary(self):
        import sqlite3
        with sqlite3.connect(self.a) as db:
            db.execute('INSERT INTO entries VALUES (?, ?)', ('required-key', 'present'))
        self.plan(self.a)
        candidate = self.candidate()
        self.start(candidate)
        premature = self.call(QA, 'summary', '--project-root', str(self.root), '--require-pass')
        self.assertNotEqual(premature.returncode, 0)
        result = self.call(GUARD, 'T1', 'write')
        self.assertEqual(result.returncode, 0, result.stderr)
        observed = json.loads(result.stdout)
        self.assertEqual(observed['observed_values'], {'rows': [['changed', 'yes']]})
        self.assertEqual(observed['target_observation']['identity'], self.target['identity'])
        self.finish(candidate, observed)
        self.publish(QA, 'qa-check', self.assessment(candidate), 'qa.json')
        summary = self.call(QA, 'summary', '--project-root', str(self.root), '--require-pass',
                            '--environment-json', json.dumps({'T1/write': 'staging fixture'}))
        self.assertEqual(summary.returncode, 0, summary.stderr)
        self.assertEqual(json.loads(summary.stdout)['status'], 'PASS')
        self.assertEqual(self.rows(self.b), [('required-key', 'present')])

    def test_install_absent_key_on_target_and_read_it_back(self):
        self.target['expected_values'] = {'rows': [['required-key', 'installed']]}
        self.revision = canonical(self.contract)
        self.plan(self.a, preconditions={'key': 'required-key', 'state': 'absent'},
                  operation={'key': 'required-key', 'value': 'installed'}, read={'key': 'required-key'})
        candidate = self.candidate()
        self.start(candidate)
        result = self.call(GUARD, 'T1', 'write')
        self.assertEqual(result.returncode, 0, result.stderr)
        observed = json.loads(result.stdout)
        self.assertEqual(observed['observed_values'], {'rows': [['required-key', 'installed']]})
        self.assertEqual(self.rows(self.a), [('required-key', 'installed')])
        self.assertEqual(self.rows(self.b), [('required-key', 'present')])
        self.finish(candidate, observed)
        self.publish(QA, 'qa-check', self.assessment(candidate), 'qa.json')
        summary = self.call(QA, 'summary', '--project-root', str(self.root), '--require-pass',
                            '--environment-json', json.dumps({'T1/write': 'staging fixture'}))
        self.assertEqual(summary.returncode, 0, summary.stderr)

    def test_observed_absence_can_produce_fail(self):
        import sqlite3
        self.target['expected_values'] = {'rows': [['required-key', 'present']]}
        self.revision = canonical(self.contract)
        self.plan(self.a)
        candidate = self.candidate()
        self.start(candidate)
        with sqlite3.connect(self.a) as db:
            identity = db.execute('SELECT name FROM identity').fetchone()[0]
            rows = db.execute('SELECT key, value FROM entries WHERE key=?', ('required-key',)).fetchall()
        observed = dict(observed_values={'rows': rows}, target_observation=dict(
            identity={'resource': identity}, source='SQLite identity query'))
        self.finish(candidate, observed)
        assessment = self.assessment(candidate)
        assessment['status'] = assessment['findings'][0]['status'] = 'FAIL'
        self.publish(QA, 'qa-check', assessment, 'qa.json')
        summary = self.call(QA, 'summary', '--project-root', str(self.root), '--require-pass',
                            '--environment-json', json.dumps({'T1/write': 'staging fixture'}))
        self.assertEqual(summary.returncode, 1, summary.stderr)
        self.assertEqual(json.loads(summary.stdout)['status'], 'FAIL')

    def test_observed_absence_on_target_cannot_be_claimed_as_pass(self):
        import sqlite3
        self.target['expected_values'] = {'rows': [['required-key', 'present']]}
        self.revision = canonical(self.contract)
        self.plan(self.a)
        candidate = self.candidate()
        self.start(candidate)
        with sqlite3.connect(self.a) as db:
            identity = db.execute('SELECT name FROM identity').fetchone()[0]
            rows = db.execute('SELECT key, value FROM entries WHERE key=?', ('required-key',)).fetchall()
        self.assertEqual(dict(rows).get('required-key', 'fallback'), 'fallback')
        self.assertEqual(self.rows(self.b), [('required-key', 'present')])
        observed = dict(observed_values={'rows': rows}, target_observation=dict(
            identity={'resource': identity}, source='SQLite identity and configuration queries'))
        self.finish(candidate, observed)
        path = self.folder / 'qa.json'
        result = self.call(QA, 'qa-check', '--expect', sha(path.read_bytes()), payload=self.assessment(candidate))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('observed values', result.stderr.lower())

    def test_failed_query_is_inconclusive_in_qa(self):
        self.plan(self.a)
        candidate = self.candidate()
        self.start(candidate)
        self.plan_doc['evidence'].append(dict(id='error', event='result', attempt_id='start',
            status='inconclusive', candidate_after=candidate, environment_after='staging fixture',
            artifact_ref='error.log', diagnostic='Query failed; absence is unknown'))
        self.publish(EXECUTE, 'build', self.plan_doc, 'tasks.json')
        assessment = self.assessment(candidate)
        assessment['status'] = assessment['findings'][0]['status'] = 'INCONCLUSIVE'
        assessment['findings'][0]['evidence_ids'] = []
        self.publish(QA, 'qa-check', assessment, 'qa.json')
        summary = self.call(QA, 'summary', '--project-root', str(self.root), '--require-pass')
        self.assertEqual(summary.returncode, 1, summary.stderr)
        self.assertEqual(json.loads(summary.stdout)['status'], 'INCONCLUSIVE')

    def test_neighbor_readback_cannot_be_recorded_as_pass(self):
        self.plan(self.a)
        candidate = self.candidate()
        self.start(candidate)
        observed = dict(observed_values={'rows': [['changed', 'yes']]},
                        target_observation=dict(identity={'resource': 'staging-b'}, source='SQLite identity query'))
        self.finish(candidate, observed)
        path = self.folder / 'qa.json'
        result = self.call(QA, 'qa-check', '--expect', sha(path.read_bytes()), payload=self.assessment(candidate))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('target', result.stderr.lower())

    def test_neighbor_artifact_cannot_support_forged_record(self):
        self.plan(self.a)
        candidate = self.candidate()
        self.start(candidate)
        observed = dict(observed_values={'rows': [['changed', 'yes']]},
                        target_observation=dict(identity=self.target['identity'], source='SQLite identity query'))
        self.finish(candidate, observed)
        artifact = self.root / '.workbench/evidence/result.json'
        observed['target_observation']['identity'] = {'resource': 'staging-b'}
        artifact.write_text(json.dumps(observed))
        path = self.folder / 'qa.json'
        result = self.call(QA, 'qa-check', '--expect', sha(path.read_bytes()), payload=self.assessment(candidate))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('target', result.stderr.lower())

    def test_target_artifact_must_match_the_persisted_attempt(self):
        self.plan(self.a)
        candidate = self.candidate()
        self.start(candidate)
        observed = dict(attempt_id='old-attempt', observed_values={'rows': [['changed', 'yes']]},
                        target_observation=dict(identity=self.target['identity'], source='SQLite identity query'))
        self.finish(candidate, observed)
        path = self.folder / 'qa.json'
        result = self.call(QA, 'qa-check', '--expect', sha(path.read_bytes()), payload=self.assessment(candidate))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('attempt', result.stderr.lower())

    def test_uncovered_acceptance_cannot_be_published(self):
        scope = b'A1 Apply only to the intended resource.\nA2 Verify the response.\nR1 Incorrect target.\n'
        (self.folder / 'SCOPE.md').write_bytes(scope)
        self.contract['scope_revision'] = sha(scope)
        result = self.call(QA, 'qa-plan', '--expect', 'absent', payload=self.contract)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('acceptance', result.stderr.lower())

    def test_legacy_pass_with_uncovered_criterion_is_inconclusive(self):
        self.plan(self.a)
        candidate = self.candidate()
        self.start(candidate)
        observed = dict(observed_values={'rows': [['changed', 'yes']]},
                        target_observation=dict(identity=self.target['identity'], source='Recorded resource read'))
        self.finish(candidate, observed)
        self.publish(QA, 'qa-check', self.assessment(candidate), 'qa.json')
        scope = b'A1 Apply only to the intended resource.\nA2 Verify response.\nR1 Incorrect target.\n'
        (self.folder / 'SCOPE.md').write_bytes(scope)
        qa_path, tasks_path = self.folder / 'qa.json', self.folder / 'tasks.json'
        qa, tasks = json.loads(qa_path.read_text()), json.loads(tasks_path.read_text())
        new_scope = sha(scope)
        qa['contract']['scope_revision'] = new_scope
        new_revision = canonical(qa['contract'])
        tasks['scope_revision'], tasks['qa_revision'] = new_scope, new_revision
        tasks['evidence'][0]['qa_revision'] = new_revision
        assessment = qa['assessments'][0]
        assessment['scope_revision'], assessment['qa_revision'] = new_scope, new_revision
        assessment['evidence_revision'] = canonical(tasks['evidence'])
        definition = {key: value for key, value in tasks.items() if key not in ('tasks', 'evidence')}
        definition['tasks'] = [{key: value for key, value in task.items()
                                if key not in ('status', 'phase', 'attempts', 'error')}
                               for task in tasks['tasks']]
        assessment['plan_revision'] = canonical(definition)
        qa_path.write_text(json.dumps(qa))
        tasks_path.write_text(json.dumps(tasks))
        summary = self.call(QA, 'summary', '--project-root', str(self.root), '--require-pass',
                            '--environment-json', json.dumps({'T1/write': 'staging fixture'}))
        self.assertEqual(summary.returncode, 1, summary.stderr)
        result = json.loads(summary.stdout)
        self.assertEqual(result['status'], 'INCONCLUSIVE')
        self.assertEqual(result['uncovered_acceptances'], ['A2'])

    def test_advisory_only_coverage_does_not_satisfy_an_acceptance(self):
        self.contract['obligations'][0]['blocking'] = False
        result = self.call(QA, 'qa-plan', '--expect', 'absent', payload=self.contract)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('acceptance', result.stderr.lower())


if __name__ == '__main__':
    unittest.main()
