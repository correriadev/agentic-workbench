"""Check the original target at each durable effect authorization boundary."""
import copy
import hashlib
import json
import os
import shutil
import sqlite3
import tempfile
import unittest
from pathlib import Path

import test_workbench_orchestration_journey as journey


class OriginalTargetEffects(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.installed = tempfile.TemporaryDirectory(prefix='workbench-installed-')
        cls.addClassCleanup(cls.installed.cleanup)
        skills = Path(cls.installed.name) / 'skills'
        for name in ('workbench', 'qa-scope', 'execute-scope'):
            shutil.copytree(journey.ROOT / 'skills' / name, skills / name,
                            ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
        cls.old_paths = (journey.CLI, journey.QA, journey.EXEC, journey.GUARD,
                         journey.target_fixture.QA, journey.target_fixture.EXECUTE, journey.target_fixture.GUARD)
        journey.CLI = skills / 'workbench/cli.py'
        journey.QA = journey.target_fixture.QA = skills / 'qa-scope/contract.py'
        journey.EXEC = journey.target_fixture.EXECUTE = skills / 'execute-scope/contract.py'
        journey.GUARD = journey.target_fixture.GUARD = skills / 'execute-scope/guarded_write.py'
        cls.addClassCleanup(cls.restore_paths)

    @classmethod
    def restore_paths(cls):
        (journey.CLI, journey.QA, journey.EXEC, journey.GUARD,
         journey.target_fixture.QA, journey.target_fixture.EXECUTE, journey.target_fixture.GUARD) = cls.old_paths

    def setUp(self):
        self.h = journey.Journeys('runTest')
        self.addCleanup(self.h.doCleanups)
        self.request = 'Apply the required change on staging-a only.'

    def fixture(self, *, planned='staging-a', declare=True, expected=None):
        f = self.h.fixture('original-target')
        values = {'rows': [['changed', 'yes']]} if expected is None else expected
        original = {'identity': {'resource': 'staging-a'}, 'expected_values': values}
        f.target['identity'] = {'resource': planned}
        f.target['expected_values'] = values
        f.revision = journey.target_fixture.canonical(f.contract)
        f.plan(f.a if planned == 'staging-a' else f.b)
        f.task.update(status='pending', phase='evidence_pending')
        f.publish(journey.EXEC, 'plan', f.plan_doc, 'tasks.json')
        if declare:
            run = self.h.open_target_run(f, self.request, {'requirement': original})
        else:
            run = self.h.wb(f, '--obligation', 'requirement', request=self.request)['run']
        run = self.h.state(f, run, 'prepare-state', {}, self.request)['run']
        imported = self.h.state(f, run, 'import-legacy', {'change_id': 'target'}, self.request)
        candidate = f.candidate()
        binding = {'change_id': 'target', 'candidate': candidate, 'qa_cli': str(journey.QA),
                   'bindings': {'requirement': ['QA-1']}}
        claim = {'change_id': 'target', 'task_id': 'T1', 'attempt_key': 'attempt-1',
                 'request_id': 'request-1', 'request_excerpt': self.request,
                 'target_identity': {'resource': planned}, 'effects': ['write'],
                 'expected_revisions': imported['revisions'], 'candidate': candidate, 'qa_cli': str(journey.QA),
                 'check_id': 'write', 'correlation': 'operation-1', 'expected_values': values}
        return f, imported['run'], binding, claim

    def claim(self, f, run, payload, *, expected=0):
        return self.h.wb(f, '--run-id', run['run_id'], '--state-action', 'claim',
                         '--payload-json', json.dumps(payload), request=self.request, expected=expected)

    def database(self, f):
        return sqlite3.connect(f.root / '.project-agent/work/workbench.sqlite')

    def assert_untouched(self, f):
        self.assertEqual(f.rows(f.a), [])
        self.assertEqual(f.rows(f.b), [('required-key', 'present')])

    def test_wrong_original_target_cannot_be_claimed_after_rejected_bind(self):
        f, run, binding, claim = self.fixture(planned='staging-b')
        denied = self.h.transition(f, run, 'bind-contract', binding, self.request, expected=2)
        self.assertIn('original obligation target', denied)
        denied = self.claim(f, run, claim, expected=2)
        self.assertIn('target', denied.lower())
        with self.database(f) as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM dispatches').fetchone()[0], 0)
        self.assert_untouched(f)

    def test_undeclared_or_unbound_target_cannot_be_claimed(self):
        for declare in (False, True):
            with self.subTest(original_declaration=declare):
                f, run, _, claim = self.fixture(declare=declare)
                denied = self.claim(f, run, claim, expected=2)
                self.assertIn('target', denied.lower())
                with self.database(f) as db:
                    self.assertEqual(db.execute('SELECT COUNT(*) FROM dispatches').fetchone()[0], 0)
                self.assert_untouched(f)

    def test_claim_compares_expected_values_as_canonical_json(self):
        f, run, binding, claim = self.fixture(expected={'enabled': True})
        run = self.h.transition(f, run, 'bind-contract', binding, self.request)['run']
        claim['expected_values'] = {'enabled': 1}
        denied = self.claim(f, run, claim, expected=2)
        self.assertIn('value', denied.lower())
        with self.database(f) as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM dispatches').fetchone()[0], 0)
        self.assert_untouched(f)

    def test_dispatch_refuses_legacy_or_mismatched_stored_context_without_consuming_claim(self):
        f, run, binding, claim = self.fixture(expected={'enabled': True})
        run = self.h.transition(f, run, 'bind-contract', binding, self.request)['run']
        run = self.claim(f, run, claim)['run']
        action = {'id': 'write-action', 'action': 'guarded-write', 'cause': 'requirement',
                  'producer': 'builder', 'effects': ['write'], 'candidate': claim['candidate'],
                  'target': {'resource': 'staging-a'}, 'external': True,
                  'attempt_ref': {'change_id': 'target', 'attempt_key': 'attempt-1'}}
        with self.database(f) as db:
            original = json.loads(db.execute('SELECT payload FROM dispatches').fetchone()[0])
        variants = []
        legacy = copy.deepcopy(original)
        legacy['run_context'].pop('obligation_targets')
        legacy['run_context'].pop('contract_binding')
        variants.append(legacy)
        for field, value in (('qa_revision', 'stale'), ('candidate', 'stale'),
                             ('target_bindings', {'requirement': 'other'})):
            changed = copy.deepcopy(original)
            changed['run_context']['contract_binding'][field] = value
            variants.append(changed)
        wrong_original = copy.deepcopy(original)
        wrong_original['run_context']['obligation_targets']['requirement']['identity'] = {'resource': 'staging-b'}
        variants.append(wrong_original)
        wrong_values = copy.deepcopy(original)
        wrong_values['expected_values'] = {'enabled': 1}
        variants.append(wrong_values)
        for variant in variants:
            with self.subTest(variant=variant):
                with self.database(f) as db:
                    db.execute('UPDATE dispatches SET payload=?', (json.dumps(variant),))
                self.h.transition(f, run, 'dispatch', action, self.request, expected=2)
                with self.database(f) as db:
                    self.assertEqual(db.execute('SELECT phase FROM dispatches').fetchone()[0], 'claimed')
                    self.assertEqual(db.execute("SELECT COUNT(*) FROM dispatch_events WHERE kind='dispatch_authorized'").fetchone()[0], 0)
                self.assert_untouched(f)
        with self.database(f) as db:
            db.execute('UPDATE dispatches SET payload=?', (json.dumps(original),))
        authorized = self.h.transition(f, run, 'dispatch', action, self.request)
        self.assertTrue(authorized['external_dispatch']['authorized'])
        self.assertEqual(authorized['external_dispatch']['phase'], 'uncertain')
        self.assert_untouched(f)

    def test_rebinding_after_claim_cannot_change_dispatch_authority(self):
        f = self.h.fixture('changed-binding')
        another = copy.deepcopy(f.contract['obligations'][0])
        another['id'] = 'QA-2'
        f.contract['obligations'].append(another)
        f.contract['risk_coverage'][0]['obligation_ids'].append('QA-2')
        f.revision = journey.target_fixture.canonical(f.contract)
        f.plan(f.a)
        f.task.update(status='pending', phase='evidence_pending')
        f.publish(journey.EXEC, 'plan', f.plan_doc, 'tasks.json')
        run = self.h.open_target_run(f, self.request, {'requirement': f.target})
        run = self.h.state(f, run, 'prepare-state', {}, self.request)['run']
        imported = self.h.state(f, run, 'import-legacy', {'change_id': 'target'}, self.request)
        candidate = f.candidate()
        binding = {'change_id': 'target', 'candidate': candidate, 'qa_cli': str(journey.QA),
                   'bindings': {'requirement': ['QA-1', 'QA-2']}}
        run = self.h.transition(f, imported['run'], 'bind-contract', binding, self.request)['run']
        self.assertEqual(run['contract_binding']['target_bindings'], {'requirement': 'QA-1'})
        claim = {'change_id': 'target', 'task_id': 'T1', 'attempt_key': 'attempt-1',
                 'request_id': 'request-1', 'request_excerpt': self.request,
                 'target_identity': {'resource': 'staging-a'}, 'effects': ['write'],
                 'expected_revisions': imported['revisions'], 'candidate': candidate, 'qa_cli': str(journey.QA),
                 'check_id': 'write', 'correlation': 'operation-1',
                 'expected_values': {'rows': [['changed', 'yes']]}}
        run = self.claim(f, run, claim)['run']
        binding['bindings']['requirement'].reverse()
        run = self.h.transition(f, run, 'bind-contract', binding, self.request)['run']
        self.assertEqual(run['contract_binding']['target_bindings'], {'requirement': 'QA-2'})
        action = {'id': 'write-action', 'action': 'guarded-write', 'cause': 'requirement',
                  'producer': 'builder', 'effects': ['write'], 'candidate': candidate,
                  'target': {'resource': 'staging-a'}, 'external': True,
                  'attempt_ref': {'change_id': 'target', 'attempt_key': 'attempt-1'}}
        denied = self.h.transition(f, run, 'dispatch', action, self.request, expected=2)
        self.assertIn('binding', denied.lower())
        with self.database(f) as db:
            self.assertEqual(db.execute('SELECT phase FROM dispatches').fetchone()[0], 'claimed')
            self.assertEqual(db.execute("SELECT COUNT(*) FROM dispatch_events WHERE kind='dispatch_authorized'").fetchone()[0], 0)
        self.assert_untouched(f)

    def test_one_original_obligation_can_bind_multiple_matching_qa_ids(self):
        for variant in ('matching', 'wrong-target', 'wrong-values'):
            with self.subTest(secondary_qa=variant):
                f = self.h.fixture('multiple-matching-qa')
                another = copy.deepcopy(f.contract['obligations'][0])
                another['id'] = 'QA-2'
                if variant == 'wrong-target':
                    another['target']['identity'] = {'resource': 'staging-b'}
                elif variant == 'wrong-values':
                    another['target']['expected_values'] = {'rows': [['changed', 'no']]}
                f.contract['obligations'].append(another)
                f.contract['risk_coverage'][0]['obligation_ids'].append('QA-2')
                f.revision = journey.target_fixture.canonical(f.contract)
                f.plan(f.a)
                f.check['qa_ids'].append('QA-2')
                f.task.update(status='pending', phase='evidence_pending')
                f.publish(journey.EXEC, 'plan', f.plan_doc, 'tasks.json')
                run = self.h.open_target_run(f, self.request, {'requirement': f.target})
                run = self.h.state(f, run, 'prepare-state', {}, self.request)['run']
                imported = self.h.state(f, run, 'import-legacy', {'change_id': 'target'}, self.request)
                candidate = f.candidate()
                binding = {'change_id': 'target', 'candidate': candidate, 'qa_cli': str(journey.QA),
                           'bindings': {'requirement': ['QA-1', 'QA-2']}}
                run = self.h.transition(f, imported['run'], 'bind-contract', binding, self.request)['run']
                self.assertEqual(run['contract_binding']['target_bindings'], {'requirement': 'QA-1'})
                claim = {'change_id': 'target', 'task_id': 'T1', 'attempt_key': 'attempt-1',
                         'request_id': 'request-1', 'request_excerpt': self.request,
                         'target_identity': {'resource': 'staging-a'}, 'effects': ['write'],
                         'expected_revisions': imported['revisions'], 'candidate': candidate, 'qa_cli': str(journey.QA),
                         'check_id': 'write', 'correlation': 'operation-1',
                         'expected_values': {'rows': [['changed', 'yes']]}}
                if variant != 'matching':
                    self.assertIn('target', self.claim(f, run, claim, expected=2).lower())
                    with self.database(f) as db:
                        self.assertEqual(db.execute('SELECT COUNT(*) FROM dispatches').fetchone()[0], 0)
                else:
                    run = self.claim(f, run, claim)['run']
                    action = {'id': 'write-action', 'action': 'guarded-write', 'cause': 'requirement',
                              'producer': 'builder', 'effects': ['write'], 'candidate': candidate,
                              'target': {'resource': 'staging-a'}, 'external': True,
                              'attempt_ref': {'change_id': 'target', 'attempt_key': 'attempt-1'}}
                    self.assertTrue(self.h.transition(f, run, 'dispatch', action, self.request)['external_dispatch']['authorized'])
                self.assert_untouched(f)

    def test_legacy_unbound_claim_remains_inspectable_and_recoverable_but_not_dispatchable(self):
        f, run, binding, claim = self.fixture(declare=False)
        keys = ('run_id', 'checkout', 'target', 'request_excerpt', 'intent', 'authorized_effects',
                'obligations', 'evidence_refs', 'obligation_targets', 'contract_binding')
        legacy = dict(claim, run_id=run['run_id'], run_context={key: run[key] for key in keys},
                      check=f.check, adapter='tests/adapter.py',
                      revisions=claim['expected_revisions'],
                      writer_sha256=hashlib.sha256((f.root / 'tests/adapter.py').read_bytes()).hexdigest())
        with self.database(f) as db:
            db.execute('INSERT INTO dispatches VALUES (?,?,?,?,?,?)',
                       ('target', 'attempt-1', 'T1', json.dumps(legacy), 'claimed', None))
            db.execute('INSERT INTO dispatch_events VALUES (?,?,?,?,?)',
                       ('target', 'old-claim', 'attempt-1', 'claimed', json.dumps({'kind': 'claimed'})))
        denied = self.h.transition(f, run, 'bind-contract', binding, self.request, expected=2)
        self.assertIn('original obligation target', denied)
        inspected = self.h.state(f, run, 'inspect', {'change_id': 'target', 'attempt_key': 'attempt-1'}, self.request)
        self.assertEqual(inspected['phase'], 'claimed')
        self.assertEqual(inspected['correlation'], 'operation-1')
        run = inspected['run']
        action = {'id': 'legacy-write', 'action': 'guarded-write', 'cause': 'requirement',
                  'producer': 'builder', 'effects': ['write'], 'candidate': claim['candidate'],
                  'target': {'resource': 'staging-a'}, 'external': True,
                  'attempt_ref': {'change_id': 'target', 'attempt_key': 'attempt-1'}}
        self.h.transition(f, run, 'dispatch', action, self.request, expected=2)
        with self.database(f) as db:
            self.assertEqual(db.execute('SELECT phase FROM dispatches').fetchone()[0], 'claimed')
            self.assertEqual(db.execute("SELECT COUNT(*) FROM dispatch_events WHERE kind='dispatch_authorized'").fetchone()[0], 0)
        journal = Path(f.base).resolve() / f'workbench-runs-{os.getuid()}' / run['run_id']
        shutil.rmtree(journal)
        recovered = self.h.wb(f, '--run-id', run['run_id'], '--run-action', 'recover', request=self.request)['run']
        self.assertEqual(recovered['recovered_attempts'][0]['attempt_key'], 'attempt-1')
        self.assertEqual(recovered['recovered_attempts'][0]['correlation'], 'operation-1')
        denied = self.h.transition(f, recovered, 'dispatch', action, self.request, expected=2)
        self.assertIn('reconcil', denied.lower())
        with self.database(f) as db:
            self.assertEqual(db.execute('SELECT phase FROM dispatches').fetchone()[0], 'claimed')
            self.assertEqual(db.execute("SELECT COUNT(*) FROM dispatch_events WHERE kind='dispatch_authorized'").fetchone()[0], 0)
        self.assert_untouched(f)


if __name__ == '__main__':
    unittest.main()
