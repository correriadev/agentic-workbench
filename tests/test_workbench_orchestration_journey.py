"""Auditable CLI journeys for wrong targets and the commit-to-receipt crash."""
import copy
import importlib.util
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / 'skills/workbench/cli.py'
QA = ROOT / 'skills/qa-scope/contract.py'
EXEC = ROOT / 'skills/execute-scope/contract.py'
GUARD = ROOT / 'skills/execute-scope/guarded_write.py'
spec = importlib.util.spec_from_file_location('target_fixture', ROOT / 'skills/qa-scope/tests/test_target_guard.py')
target_fixture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(target_fixture)

CRASH_ADAPTER = '''import os
import sqlite3
class Writer:
 def __init__(self, config): self.config = config
 def __enter__(self):
  self.db = sqlite3.connect(self.config['path']); self.db.execute('BEGIN IMMEDIATE'); return self
 def __exit__(self, kind, value, trace):
  self.db.rollback() if kind else self.db.commit(); self.db.close()
 def identity(self): return {'resource': self.db.execute('SELECT name FROM identity').fetchone()[0]}
 def check(self, pre): return self.db.execute('SELECT COUNT(*) FROM entries WHERE key=?', (pre['key'],)).fetchone()[0] == 1
 def write(self, operation):
  self.db.execute('INSERT INTO entries VALUES (?,?)', (operation['key'], operation['value']))
  self.db.execute('INSERT INTO operations VALUES (?)', (operation['correlation'],))
  self.db.commit()
  os._exit(73)
class Reader:
 def __init__(self, config): self.config = config
 def __enter__(self):
  self.db = sqlite3.connect('file:' + self.config['path'] + '?mode=ro', uri=True); return self
 def __exit__(self, *args): self.db.close()
 def identity(self): return {'resource': self.db.execute('SELECT name FROM identity').fetchone()[0]}
 def read(self, request): return {'rows': [list(row) for row in self.db.execute('SELECT key,value FROM entries WHERE key=?', (request['key'],))]}
 def operation_record(self, correlation):
  if os.path.exists(self.config['hide_correlation']): return None
  row = self.db.execute('SELECT id FROM operations WHERE id=?', (correlation,)).fetchone()
  return {'id': row[0], 'status': 'committed'} if row else None
def bind(config): return Writer(config)
def bind_readonly(config): return Reader(config)
'''

OBSERVER = '''import json, sqlite3, sys
db = sqlite3.connect('file:' + sys.argv[1] + '?mode=ro', uri=True)
identity = {'resource': db.execute('SELECT name FROM identity').fetchone()[0]}
rows = [list(row) for row in db.execute('SELECT key,value FROM entries WHERE key=?', (sys.argv[2],))]
print(json.dumps({'target_observation': {'identity': identity, 'source': 'Fresh SQLite read-only connection'}, 'observed_values': {'rows': rows}}))
'''


class Journeys(unittest.TestCase):
    def fixture(self, name):
        evidence = os.environ.get('WORKBENCH_ORCH_EVIDENCE')
        destination = Path(evidence).resolve() / name if evidence else None
        if destination:
            destination.mkdir(parents=True, exist_ok=True)
        old = tempfile.tempdir
        try:
            if destination:
                tempfile.tempdir = str(destination)
            fixture = target_fixture.TargetGuard('runTest')
            fixture.setUp()
        finally:
            tempfile.tempdir = old
        if destination:
            for callback, _, _ in fixture._cleanups:
                temporary = getattr(callback, '__self__', None)
                if isinstance(temporary, tempfile.TemporaryDirectory):
                    temporary._finalizer.detach()
        else:
            self.addCleanup(fixture.doCleanups)
        self.trace = []
        original = fixture.call
        def call(cli, *args, payload=None):
            result = original(cli, *args, payload=payload)
            self.trace.append({'cli': str(cli), 'args': list(args), 'payload': copy.deepcopy(payload),
                               'exit_code': result.returncode, 'stdout': result.stdout, 'stderr': result.stderr})
            return result
        fixture.call = call
        self.destination = destination
        return fixture

    def save(self, value, name, details):
        if self.destination:
            manifest = {'case': name, 'fixture': str(value.base.resolve()), 'project': str(value.root.resolve()),
                        'target_db': str(value.a.resolve()), 'sibling_db': str(value.b.resolve()),
                        'details': details, 'trace': self.trace}
            (self.destination / 'manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
            print(json.dumps({'case': name, 'manifest': str(self.destination / 'manifest.json')}))

    def wb(self, value, *args, request, expected=0):
        command = [sys.executable, '-B', str(CLI), '--root', str(value.root.resolve()), '--intent', 'implement',
                   '--request', request, '--effect', 'write', '--effect', 'read', *args]
        result = subprocess.run(command, capture_output=True, text=True,
                                env=dict(os.environ, TMPDIR=str(value.base.resolve())))
        self.trace.append({'cli': str(CLI), 'args': command[3:], 'exit_code': result.returncode,
                           'stdout': result.stdout, 'stderr': result.stderr})
        self.assertEqual(result.returncode, expected, result.stderr)
        return json.loads(result.stdout) if expected == 0 else result.stderr

    def transition(self, value, run, action, payload, request, expected=0):
        return self.wb(value, '--run-id', run['run_id'], '--run-action', action,
                       '--expect-sequence', str(run['sequence']), '--run-payload-json', json.dumps(payload),
                       request=request, expected=expected)

    def open_target_run(self, fixture, request, targets):
        declarations = {key: {name: target[name] for name in ('identity', 'expected_values')}
                        for key, target in targets.items()}
        obligations = [part for key in declarations for part in ('--obligation', key)]
        return self.wb(fixture, *obligations, '--obligation-targets-json', json.dumps(declarations),
                       request=request)['run']

    def state(self, value, run, action, payload, request):
        return self.wb(value, '--run-id', run['run_id'], '--state-action', action,
                       '--payload-json', json.dumps(payload), request=request)

    def started(self, fixture, check, name, candidate):
        definition = {'cwd': fixture.task['project_path'], 'check': check}
        return {'id': name, 'event': 'started', 'task_id': 'T1', 'check_id': check['id'],
                'definition': definition, 'definition_digest': target_fixture.canonical(definition),
                'qa_revision': fixture.revision, 'candidate': candidate, 'environment': 'staging fixture'}

    def observed(self, fixture, start, name, candidate, observation):
        task_root = Path(fixture.task['project_path'])
        folder = task_root / '.workbench/evidence'
        folder.mkdir(parents=True, exist_ok=True)
        observation = dict(observation, attempt_id=start)
        file = folder / (name + '.json')
        file.write_text(json.dumps(observation), encoding='utf-8')
        return {'id': name, 'event': 'result', 'attempt_id': start, 'status': 'observed',
                'candidate_after': candidate, 'environment_after': 'staging fixture',
                'artifact_ref': file.relative_to(task_root).as_posix(), 'exit_code': 0,
                'test_refs': ['independent SQLite read'], 'assertions': ['Expected values'],
                'observed_values': observation['observed_values'], 'target_observation': observation['target_observation']}

    def test_crash_after_commit_recovers_original_attempt_and_independent_qa(self):
        f = self.fixture('crash')
        request = 'Apply the change to staging-a and verify it.'
        (f.root / 'tests/adapter.py').write_text(CRASH_ADAPTER)
        for db_path in (f.a, f.b):
            with sqlite3.connect(db_path) as db:
                db.execute('CREATE TABLE operations(id TEXT)')
        with sqlite3.connect(f.a) as db:
            db.execute('INSERT INTO entries VALUES (?,?)', ('required-key', 'present'))
        f.publish(QA, 'qa-plan', f.contract, 'qa.json')
        f.check = {'id': 'write', 'command': 'guarded_write', 'qa_ids': ['QA-1'], 'files': ['tests/adapter.py'],
                   'guarded_write': {'adapter': 'tests/adapter.py',
                       'config': {'path': str(f.a), 'hide_correlation': str(f.base / 'hide-correlation')},
                       'preconditions': {'key': 'required-key'},
                       'operation': {'key': 'changed', 'value': 'yes', 'correlation': 'operation-1'},
                       'read': {'key': 'changed'}}}
        verify = {'id': 'verify', 'command': 'reconcile-readonly', 'qa_ids': ['QA-1'], 'files': ['tests/adapter.py']}
        f.task = {'id': 'T1', 'kind': 'evidence', 'project_path': str(f.root), 'files_allowed': [],
                  'evidence_checks': [f.check, verify], 'depends_on': [], 'status': 'pending', 'phase': 'evidence_pending'}
        f.plan_doc = {'change_id': 'target', 'scope_revision': f.scope, 'qa_revision': f.revision,
                      'tasks': [f.task], 'evidence': []}
        f.publish(EXEC, 'plan', f.plan_doc, 'tasks.json')
        run = self.open_target_run(f, request, {'QA-1': f.target})
        prepared = self.state(f, run, 'prepare-state', {}, request)
        run = prepared['run']
        imported = self.state(f, run, 'import-legacy', {'change_id': 'target'}, request)
        run = imported['run']
        candidate = f.candidate()
        binding = {'change_id': 'target', 'candidate': candidate, 'qa_cli': str(QA)}
        run = self.transition(f, run, 'bind-contract', binding, request)['run']
        claim = {'change_id': 'target', 'task_id': 'T1', 'attempt_key': 'attempt-1', 'request_id': 'request-1',
                 'request_excerpt': request, 'target_identity': {'resource': 'staging-a'}, 'effects': ['write'],
                 'expected_revisions': imported['revisions'], 'candidate': candidate, 'qa_cli': str(QA),
                 'check_id': 'write', 'correlation': 'operation-1', 'expected_values': {'rows': [['changed', 'yes']]}}
        claimed = self.state(f, run, 'claim', claim, request)
        self.assertTrue(claimed['claimed'])
        run = claimed['run']
        checkpoint = f.base / 'before-dispatch.json'
        run = self.transition(f, run, 'checkpoint', {'path': str(checkpoint)}, request)['run']
        external = {'id': 'write-action', 'action': 'guarded-write', 'cause': 'QA-1', 'producer': 'builder',
                    'effects': ['write'], 'candidate': candidate, 'target': {'resource': 'staging-a'},
                    'external': True, 'attempt_ref': {'change_id': 'target', 'attempt_key': 'attempt-1'}}
        wrong = dict(external, id='wrong-action', target={'resource': 'staging-b'})
        rejected = self.transition(f, run, 'dispatch', wrong, request, expected=2)
        self.assertIn('target', rejected.lower())
        with sqlite3.connect(f.a) as a, sqlite3.connect(f.b) as b:
            self.assertEqual(a.execute('SELECT COUNT(*) FROM operations').fetchone()[0], 0)
            self.assertEqual(b.execute('SELECT COUNT(*) FROM operations').fetchone()[0], 0)
        stale = dict(run, sequence=run['sequence'] - 1)
        rejected = self.transition(f, stale, 'dispatch', external, request, expected=2)
        self.assertIn('sequence', rejected.lower())
        authorized = self.transition(f, run, 'dispatch', external, request)
        self.assertIs(authorized['external_dispatch']['authorized'], True)
        self.assertEqual(authorized['external_dispatch']['phase'], 'uncertain')
        self.assertEqual(authorized['handoff']['target'], {'resource': 'staging-a'})
        self.assertEqual(authorized['handoff']['authorized_effects'], ['write'])
        self.assertEqual(authorized['handoff']['qa_verdict'], 'unassessed')
        run = authorized['run']
        denied = self.transition(f, run, 'dispatch', external, request, expected=2)
        self.assertIn('reconcil', denied.lower())
        f.task['status'] = 'in_progress'
        f.publish(EXEC, 'build', f.plan_doc, 'tasks.json')
        f.plan_doc['evidence'].append(self.started(f, f.check, 'start', candidate))
        f.publish(EXEC, 'build', f.plan_doc, 'tasks.json')
        crashed = f.call(GUARD, 'T1', 'write')
        self.assertEqual(crashed.returncode, 73, crashed.stderr)
        self.assertEqual(crashed.stdout, '')
        before = self.state(f, run, 'inspect', {'change_id': 'target', 'attempt_key': 'attempt-1'}, request)
        self.assertIsNone(before['receipt'])
        self.assertEqual(before['phase'], 'uncertain')
        self.assertEqual(before['run_id'], run['run_id'])
        self.assertEqual(before['correlation'], 'operation-1')
        with sqlite3.connect(f.a) as a, sqlite3.connect(f.b) as b:
            self.assertEqual(a.execute('SELECT id FROM operations').fetchall(), [('operation-1',)])
            self.assertEqual(b.execute('SELECT id FROM operations').fetchall(), [])
        journal = Path(f.base).resolve() / f'workbench-runs-{os.getuid()}' / run['run_id']
        shutil.rmtree(journal)
        restored = self.transition(f, run, 'restore', {'path': str(checkpoint)}, request)['run']
        denied = self.transition(f, restored, 'dispatch', external, request, expected=2)
        self.assertIn('reconcil', denied.lower())
        shutil.rmtree(journal)
        recovered = self.wb(f, '--run-id', run['run_id'], '--run-action', 'recover', request=request)['run']
        self.assertEqual(recovered['recovered_attempts'][0]['attempt_key'], 'attempt-1')
        self.assertEqual(recovered['obligation_targets'], run['obligation_targets'])
        denied = self.transition(f, recovered, 'dispatch', external, request, expected=2)
        self.assertIn('reconcil', denied.lower())
        reconcile = {'change_id': 'target', 'attempt_key': 'attempt-1', 'final_candidate': candidate,
                     'qa_cli': str(QA), 'require_correlation': False}
        no_proof = self.state(f, recovered, 'reconcile', reconcile, request)
        self.assertEqual(no_proof['status'], 'INCONCLUSIVE')
        self.assertEqual(no_proof['run']['events'][-1]['reference']['phase'], 'uncertain')
        provisional = {'id': 'provisional', 'action': 'readback', 'cause': 'QA-1', 'producer': 'verifier',
                       'effects': ['read'], 'candidate': candidate, 'target': {'resource': 'staging-a'},
                       'attempt_ref': {'change_id': 'target', 'attempt_key': 'attempt-1'}}
        dispatched = self.transition(f, no_proof['run'], 'dispatch', provisional, request)
        handoff = dispatched['handoff']
        self.assertEqual(handoff['run_id'], run['run_id'])
        self.assertEqual(handoff['candidate'], candidate)
        self.assertEqual(handoff['authorized_effects'], ['read'])
        self.assertEqual(handoff['pending_obligations'], ['QA-1'])
        self.assertEqual(handoff['recovered_attempts'][0]['correlation'], 'operation-1')
        self.assertEqual(handoff['attempt']['attempt_key'], 'attempt-1')
        self.assertEqual(handoff['attempt']['correlation'], 'operation-1')
        self.assertEqual(handoff['attempt']['candidate'], candidate)
        self.assertEqual(handoff['qa_verdict'], 'unassessed')
        self.assertNotIn('events', handoff)
        provisional_run = dispatched['run']
        provisional_result = {'id': 'provisional-result', 'action_id': 'provisional', 'producer': 'verifier',
                              'outcome': 'observed', 'summary': 'Values were read without operation correlation.',
                              'evidence_refs': ['uncorrelated observation'], 'resolves': ['QA-1']}
        provisional_run = self.transition(f, provisional_run, 'record', provisional_result, request)['run']
        premature = {'mode': 'validated', **binding, 'environments': {'T1/verify': 'staging fixture'}}
        denied = self.transition(f, provisional_run, 'close', premature, request, expected=2)
        self.assertIn('reconcil', denied.lower())
        (f.base / 'hide-correlation').touch()
        reconcile['require_correlation'] = True
        unavailable = self.state(f, provisional_run, 'reconcile', reconcile, request)
        self.assertEqual(unavailable['status'], 'INCONCLUSIVE')
        (f.base / 'hide-correlation').unlink()
        f.plan_doc['evidence'].append({'id': 'crashed-result', 'event': 'result', 'attempt_id': 'start',
            'status': 'inconclusive', 'candidate_after': candidate, 'environment_after': 'staging fixture',
            'artifact_ref': 'crash.log', 'diagnostic': 'Writer exited 73 after commit before returning a receipt.'})
        f.publish(EXEC, 'build', f.plan_doc, 'tasks.json')
        action = {'id': 'verify-action', 'action': 'readback', 'cause': 'QA-1', 'producer': 'verifier',
                  'effects': ['read'], 'candidate': candidate, 'target': {'resource': 'staging-a'},
                  'attempt_ref': {'change_id': 'target', 'attempt_key': 'attempt-1'}}
        dispatched = self.transition(f, unavailable['run'], 'dispatch', action, request)
        start = dispatched['handoff']['qa_attempt_id']
        f.plan_doc['evidence'].append(self.started(f, verify, start, candidate))
        f.publish(EXEC, 'build', f.plan_doc, 'tasks.json')
        observation = self.state(f, dispatched['run'], 'reconcile', reconcile, request)
        self.assertEqual(observation['status'], 'PASS')
        self.assertEqual(observation['qa_verdict'], 'unassessed')
        self.assertEqual(observation['correlation'], 'operation-1')
        f.plan_doc['evidence'].append(self.observed(f, start, 'result', candidate, observation))
        f.publish(EXEC, 'build', f.plan_doc, 'tasks.json')
        f.task.update(status='completed', phase='completed')
        f.publish(EXEC, 'build', f.plan_doc, 'tasks.json')
        f.publish(QA, 'qa-check', f.assessment(candidate), 'qa.json')
        run = observation['run']
        result = {'id': 'verify-result', 'action_id': 'verify-action', 'producer': 'verifier',
                  'outcome': 'observed', 'summary': 'Fresh target and operation record were observed.',
                  'evidence_refs': ['.workbench/evidence/result.json']}
        run = self.transition(f, run, 'record', result, request)['run']
        close = {'mode': 'validated', **binding, 'environments': {'T1/verify': 'staging fixture'}}
        closed = self.transition(f, run, 'close', close, request)['run']
        self.assertEqual(closed['qa_verdict'], 'PASS')
        self.save(f, 'crash', {'run_id': run['run_id'], 'candidate': candidate, 'attempt': 'attempt-1',
                              'correlation': 'operation-1', 'exit_after_commit': crashed.returncode,
                              'unavailable': unavailable['status'], 'qa': closed['qa_verdict']})

    def test_two_configuration_obligations_reject_lookalike_and_accept_exact_target(self):
        for positive in (False, True):
            with self.subTest(positive=positive):
                self.configuration_case(positive)

    def test_subproject_reads_are_verified_at_the_task_root(self):
        self.configuration_case(True, nested=True)

    def app_settings_fixture(self, name):
        fixture = self.fixture(name)
        scope = b'A1 Verify App Settings on staging-a.\nR1 App Settings on the wrong target.\n'
        (fixture.folder / 'SCOPE.md').write_bytes(scope)
        fixture.scope = target_fixture.sha(scope)
        fixture.contract['scope_revision'] = fixture.scope
        fixture.target['expected_values'] = {'rows': [['app:feature', 'on']]}
        (fixture.root / 'tests/observe.py').write_text(OBSERVER)
        fixture.contract['obligations'][0]['source_refs'] = ['tests/observe.py']
        fixture.revision = target_fixture.canonical(fixture.contract)
        with sqlite3.connect(fixture.a) as database:
            database.execute('INSERT INTO entries VALUES (?, ?)', ('app:feature', 'on'))
        self.publish_app_settings_plan(fixture)
        return fixture

    def publish_app_settings_plan(self, fixture):
        fixture.publish(QA, 'qa-plan', fixture.contract, 'qa.json')
        fixture.check = {'id': 'observe-app', 'command': 'observe', 'qa_ids': ['QA-1'], 'files': ['tests/observe.py']}
        fixture.task = {'id': 'T1', 'kind': 'evidence', 'project_path': str(fixture.root), 'files_allowed': [],
                        'evidence_checks': [fixture.check], 'depends_on': [], 'status': 'pending', 'phase': 'evidence_pending'}
        fixture.plan_doc = {'change_id': 'target', 'scope_revision': fixture.scope, 'qa_revision': fixture.revision,
                            'tasks': [fixture.task], 'evidence': []}
        fixture.publish(EXEC, 'plan', fixture.plan_doc, 'tasks.json')
        fixture.task['status'] = 'in_progress'
        fixture.publish(EXEC, 'build', fixture.plan_doc, 'tasks.json')

    def assess_app_settings(self, fixture, candidate, start='start'):
        fixture.plan_doc['evidence'].append(self.started(fixture, fixture.check, start, candidate))
        fixture.publish(EXEC, 'build', fixture.plan_doc, 'tasks.json')
        operation = subprocess.run([sys.executable, '-B', str(fixture.root / 'tests/observe.py'),
                                    str(fixture.a), 'app:feature'], capture_output=True, text=True)
        self.assertEqual(operation.returncode, 0, operation.stderr)
        fixture.plan_doc['evidence'].append(self.observed(fixture, start, 'result', candidate, json.loads(operation.stdout)))
        fixture.publish(EXEC, 'build', fixture.plan_doc, 'tasks.json')
        fixture.task.update(status='completed', phase='completed')
        fixture.publish(EXEC, 'build', fixture.plan_doc, 'tasks.json')
        fixture.publish(QA, 'qa-check', fixture.assessment(candidate), 'qa.json')
        environments = {'T1/observe-app': 'staging fixture'}
        summary = fixture.call(QA, 'summary', '--project-root', str(fixture.root), '--require-pass',
                               '--environment-json', json.dumps(environments))
        self.assertEqual(summary.returncode, 0, summary.stderr)
        self.assertEqual(json.loads(summary.stdout)['qa_revision'], fixture.revision)
        return environments

    def test_one_blocking_qa_obligation_cannot_cover_two_independent_run_obligations(self):
        fixture = self.app_settings_fixture('merged-qa-binding')
        candidate = fixture.candidate()
        self.assess_app_settings(fixture, candidate)
        self.assertNotIn(('config:feature', 'on'), fixture.rows(fixture.a))
        request = 'Verify both App Settings and ConfigMap on staging-a.'
        configmap = dict(fixture.target, expected_values={'rows': [['config:feature', 'on']]})
        run = self.open_target_run(fixture, request, {'Confirm App Settings': fixture.target,
                                                       'Confirm ConfigMap': configmap})
        binding = {'change_id': 'target', 'candidate': candidate, 'qa_cli': str(QA),
                   'bindings': {'Confirm App Settings': ['QA-1'], 'Confirm ConfigMap': ['QA-1']}}
        denied = self.transition(fixture, run, 'bind-contract', binding, request, expected=2)
        self.assertIn('distinct blocking QA obligation', denied)
        self.save(fixture, 'merged-qa-binding', {'candidate': candidate, 'bindings': binding['bindings']})

    def test_new_assessment_cannot_replace_the_bound_qa_revision_at_closure(self):
        fixture = self.app_settings_fixture('changed-qa-revision')
        candidate = fixture.candidate()
        original_revision = fixture.revision
        request = 'Verify App Settings on staging-a.'
        run = self.open_target_run(fixture, request, {'QA-1': fixture.target})
        binding = {'change_id': 'target', 'candidate': candidate, 'qa_cli': str(QA)}
        run = self.transition(fixture, run, 'bind-contract', binding, request)['run']

        fixture.contract['obligations'][0]['assertions'] = ['App Settings are on at staging-a']
        fixture.revision = target_fixture.canonical(fixture.contract)
        self.publish_app_settings_plan(fixture)
        self.assertEqual(fixture.candidate(), candidate)
        action = {'id': 'confirm-app', 'action': 'observe-app', 'cause': 'QA-1', 'producer': 'verifier',
                  'effects': ['read'], 'candidate': candidate, 'target': {'resource': 'staging-a'}}
        dispatched = self.transition(fixture, run, 'dispatch', action, request)
        run = dispatched['run']
        environments = self.assess_app_settings(fixture, candidate, dispatched['handoff']['qa_attempt_id'])
        result = {'id': 'app-result', 'action_id': action['id'], 'producer': 'verifier', 'outcome': 'observed',
                  'summary': 'Read App Settings on staging-a.', 'evidence_refs': ['.workbench/evidence/result.json'],
                  'resolves': ['QA-1']}
        run = self.transition(fixture, run, 'record', result, request)['run']
        close = {'mode': 'validated', **binding, 'environments': environments}
        denied = self.transition(fixture, run, 'close', close, request, expected=2)
        self.assertIn('QA contract changed', denied)
        rebound = self.transition(fixture, run, 'bind-contract', binding, request)['run']
        self.assertEqual(rebound['contract_binding']['qa_revision'], fixture.revision)
        self.assertEqual(self.transition(fixture, rebound, 'close', close, request)['run']['qa_verdict'], 'PASS')
        self.save(fixture, 'changed-qa-revision', {'candidate': candidate, 'previous_revision': original_revision,
                                                    'final_revision': fixture.revision})

    def configuration_case(self, positive, *, nested=False):
        name = 'nested-project' if nested else ('right-target' if positive else 'wrong-target')
        f = self.fixture(name)
        request = 'Configure App Settings and ConfigMap on staging-a.'
        task_root = f.root / 'service' if nested else f.root
        observer = task_root / 'tests/observe.py'
        observer.parent.mkdir(parents=True, exist_ok=True)
        observer.write_text(OBSERVER)
        required = [('app:feature', 'on'), ('config:feature', 'on')]
        with sqlite3.connect(f.b) as db:
            db.executemany('INSERT INTO entries VALUES (?,?)', required)
        if positive:
            with sqlite3.connect(f.a) as db:
                db.executemany('INSERT INTO entries VALUES (?,?)', required)
        scope = b'A1 Verify App Settings on staging-a.\nA2 Verify ConfigMap on staging-a.\nR1 Wrong target or values.\n'
        (f.folder / 'SCOPE.md').write_bytes(scope)
        f.scope = target_fixture.sha(scope)
        template = f.contract['obligations'][0]
        definitions = [('QA-APP', 'A1', 'app:feature'), ('QA-MAP', 'A2', 'config:feature')]
        obligations = []
        for obligation_id, acceptance, key in definitions:
            item = copy.deepcopy(template)
            item.update(id=obligation_id, acceptance_ids=[acceptance], source_refs=[observer.relative_to(f.root).as_posix()],
                        target={'identity': {'resource': 'staging-a'}, 'provenance': 'Approved target ID',
                                'expected_values': {'rows': [[key, 'on']]}})
            obligations.append(item)
        f.contract = {'change_id': 'target', 'scope_revision': f.scope,
                      'risk_coverage': [{'risk_id': 'R1', 'obligation_ids': ['QA-APP', 'QA-MAP']}],
                      'obligations': obligations}
        f.revision = target_fixture.canonical(f.contract)
        f.publish(QA, 'qa-plan', f.contract, 'qa.json')
        checks = [{'id': label, 'command': 'observe-' + label, 'qa_ids': [obligation_id],
                   'files': ['tests/observe.py']} for (obligation_id, _, _), label in zip(definitions, ('app', 'map'))]
        f.task = {'id': 'T1', 'kind': 'evidence', 'project_path': str(task_root), 'files_allowed': [],
                  'evidence_checks': checks, 'depends_on': [], 'status': 'pending', 'phase': 'evidence_pending'}
        f.plan_doc = {'change_id': 'target', 'scope_revision': f.scope, 'qa_revision': f.revision,
                      'tasks': [f.task], 'evidence': []}
        f.publish(EXEC, 'plan', f.plan_doc, 'tasks.json')
        f.task['status'] = 'in_progress'
        f.publish(EXEC, 'build', f.plan_doc, 'tasks.json')
        candidate = f.candidate()
        targets = {obligation_id: {'identity': {'resource': 'staging-a'}, 'expected_values': {'rows': [[key, 'on']]}}
                   for obligation_id, _, key in definitions}
        run = self.open_target_run(f, request, targets)
        binding = {'change_id': 'target', 'candidate': candidate, 'qa_cli': str(QA)}
        incomplete = dict(binding, bindings={'QA-APP': ['QA-APP']})
        rejected = self.transition(f, run, 'bind-contract', incomplete, request, expected=2)
        self.assertIn('blocking QA obligation', rejected)
        run = self.transition(f, run, 'bind-contract', binding, request)['run']
        actual = {}
        for (obligation_id, _, key), check in zip(definitions, checks):
            action = {'id': 'action-' + check['id'], 'action': 'observe-' + check['id'], 'cause': obligation_id,
                      'producer': 'verifier', 'effects': ['read'], 'candidate': candidate,
                      'target': {'resource': 'staging-a'}}
            dispatched = self.transition(f, run, 'dispatch', action, request)
            handoff = dispatched['handoff']
            self.assertEqual(handoff['target'], {'resource': 'staging-a'})
            self.assertEqual(handoff['candidate'], candidate)
            self.assertIn(obligation_id, handoff['pending_obligations'])
            self.assertEqual(handoff['authorized_effects'], ['read'])
            run = dispatched['run']
            start = handoff['qa_attempt_id']
            f.plan_doc['evidence'].append(self.started(f, check, start, candidate))
            f.publish(EXEC, 'build', f.plan_doc, 'tasks.json')
            observations = {}
            for label, database in (('target', f.a), ('sibling', f.b)):
                command = [sys.executable, '-B', str(observer), str(database), key]
                result = subprocess.run(command, capture_output=True, text=True)
                self.trace.append({'cli': command[2], 'args': command[3:], 'exit_code': result.returncode,
                                   'stdout': result.stdout, 'stderr': result.stderr})
                self.assertEqual(result.returncode, 0, result.stderr)
                observations[label] = json.loads(result.stdout)
            actual[obligation_id] = observations
            self.assertEqual(observations['target']['target_observation']['identity'], {'resource': 'staging-a'})
            self.assertEqual(observations['sibling']['target_observation']['identity'], {'resource': 'staging-b'})
            self.assertEqual(observations['sibling']['observed_values']['rows'], [[key, 'on']])
            self.assertEqual(observations['target']['observed_values']['rows'], [[key, 'on']] if positive else [])
            event = self.observed(f, start, 'result-' + check['id'], candidate, observations['target'])
            f.plan_doc['evidence'].append(event)
            f.publish(EXEC, 'build', f.plan_doc, 'tasks.json')
            result = {'id': 'journal-' + check['id'], 'action_id': action['id'], 'producer': 'verifier',
                      'outcome': 'observed', 'summary': 'Independent target query returned values.',
                      'evidence_refs': [(task_root / event['artifact_ref']).relative_to(f.root).as_posix()],
                      'resolves': [obligation_id]}
            run = self.transition(f, run, 'record', result, request)['run']
        f.task.update(status='completed', phase='completed')
        f.publish(EXEC, 'build', f.plan_doc, 'tasks.json')
        assessment = {'id': 'assessment', 'candidate': candidate, 'scope_revision': f.scope,
                      'qa_revision': f.revision, 'status': 'PASS',
                      'findings': [{'id': obligation_id, 'status': 'PASS', 'rationale': 'Observed',
                                    'evidence_ids': ['result-' + check['id']]}
                                   for (obligation_id, _, _), check in zip(definitions, checks)]}
        if not positive:
            fake_pass = f.call(QA, 'qa-check', '--expect', target_fixture.sha((f.folder / 'qa.json').read_bytes()),
                               payload=assessment)
            self.assertNotEqual(fake_pass.returncode, 0)
            self.assertIn('observed values', fake_pass.stderr.lower())
            assessment['status'] = 'FAIL'
            for finding in assessment['findings']:
                finding['status'] = 'FAIL'
        f.publish(QA, 'qa-check', assessment, 'qa.json')
        environments = {'T1/app': 'staging fixture', 'T1/map': 'staging fixture'}
        summary = f.call(QA, 'summary', '--project-root', str(f.root), '--require-pass',
                         '--environment-json', json.dumps(environments))
        self.assertEqual(summary.returncode, 0 if positive else 1, summary.stderr)
        self.assertEqual(json.loads(summary.stdout)['status'], 'PASS' if positive else 'FAIL')
        wrong_contract = {'mode': 'validated', **binding, 'change_id': 'another-change', 'environments': environments}
        self.transition(f, run, 'close', wrong_contract, request, expected=2)
        close = {'mode': 'validated', **binding, 'environments': environments}
        if positive:
            closed = self.transition(f, run, 'close', close, request)['run']
            self.assertEqual(closed['qa_verdict'], 'PASS')
        else:
            rejected = self.transition(f, run, 'close', close, request, expected=2)
            self.assertIn('qa', rejected.lower())
        self.save(f, name, {'run_id': run['run_id'], 'candidate': candidate, 'observations': actual,
                            'qa': json.loads(summary.stdout)['status']})


if __name__ == '__main__':
    unittest.main()
