"""Verify legacy-to-state migration and explicit authority transfer in disposable projects."""
import hashlib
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

import test_workbench_closure as fixture_module


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('state_migration_journey', ROOT / 'skills/workbench/state.py')
STATE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(STATE)


class MigrationJourney(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='migration-journey-')
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.fixture = fixture_module.PlannedClosure('runTest')
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.source = self.fixture.root
        STATE.prepare(self.source, authorized=True)
        self.fixture.record_example()
        self.fixture.assess(self.fixture.review())
        self.assertEqual(self.fixture.summary()['status'], 'PASS')

    def qa_bundle(self, name):
        bundle = self.base / name
        self.fixture.call(fixture_module.QA, 'export-evidence', '--project-root', str(self.source), '--bundle', str(bundle))
        return bundle

    def test_legacy_evidence_relocation_and_single_writer_transfer(self):
        first_bundle = self.qa_bundle('first-evidence.zip')
        folder = self.fixture.folder
        original = {name: (folder / name).read_bytes() for name in ('SCOPE.md', 'context.sqlite', 'tasks.json', 'qa.json')}
        initial = STATE.import_legacy(self.source, 'closure', portable_bundle=first_bundle)
        self.assertEqual({name: (folder / name).read_bytes() for name in original}, original)
        self.assertEqual(STATE.import_legacy(self.source, 'closure', portable_bundle=first_bundle)['row_counts'], initial['row_counts'])
        task_revision = initial['revisions']['task']
        definition = {'cwd': str(self.source), 'check': self.fixture.check}
        start = dict(event='started', id='start-extra', task_id='T1', check_id='command', definition=definition,
                     definition_digest=fixture_module.digest(definition), qa_revision=self.fixture.revision,
                     candidate=self.fixture.candidate, environment='fixture', plan_revision=task_revision)
        self.fixture.plan['evidence'].append(start)
        self.fixture.write(fixture_module.EXEC, 'build', self.fixture.plan, 'tasks.json')
        result = subprocess.run([sys.executable, 'app.py', '--new-flag'], cwd=self.source, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        artifact = folder / 'observation-extra.json'
        artifact.write_text(json.dumps({'output': result.stdout}), encoding='utf-8')
        self.fixture.plan['evidence'].append(dict(event='result', id='result-extra', attempt_id='start-extra',
            status='observed', candidate_after=self.fixture.candidate, environment_after='fixture',
            artifact_ref=artifact.relative_to(self.source).as_posix(), observed_values={'result': result.stdout.strip()},
            exit_code=0, assertions=['Output is accepted.'], test_refs=['app.py'], plan_revision=task_revision))
        self.fixture.write(fixture_module.EXEC, 'build', self.fixture.plan, 'tasks.json')
        self.fixture.result_id = 'result-extra'
        self.fixture.assess(self.fixture.review())
        self.assertEqual(self.fixture.summary()['status'], 'PASS')
        latest_bundle = self.qa_bundle('latest-evidence.zip')
        updated = STATE.import_legacy(self.source, 'closure', expected=initial['revisions'], portable_bundle=latest_bundle)
        self.assertEqual(updated['revisions'], initial['revisions'])
        stored = STATE.get_change(self.source, 'closure')
        extra = next(item for item in stored['observations'] if item['id'] == 'result-extra')
        self.assertEqual(extra['plan_revision'], task_revision)
        self.assertEqual(extra['candidate_after'], self.fixture.candidate)
        bundle = self.base / 'workbench.zip'
        STATE.export_portable(self.source, ['closure'], bundle)
        target = self.base / 'relocated'
        shutil.copytree(self.source, target, ignore=shutil.ignore_patterns('.project-agent', '.workbench', 'specs', '__pycache__'))
        STATE.prepare(target, authorized=True)
        once = STATE.import_portable(target, bundle)
        twice = STATE.import_portable(target, bundle)
        self.assertEqual(once['row_counts'], twice['row_counts'])
        relocated = STATE.get_change(target, 'closure')
        self.assertEqual(relocated['source_root'], str(self.source))
        self.assertEqual(relocated['authority_root'], str(self.source))
        self.assertEqual(relocated['artifacts'], stored['artifacts'])
        restored_bundle = self.base / 'restored-evidence.zip'
        restored_bundle.write_bytes(STATE.read_snapshot(target, 'closure', 'portable-evidence.zip'))
        target_folder = target / 'docs/specs/closure'
        def invoke(cli, operation, *args, payload=None):
            return subprocess.run([sys.executable, '-B', str(cli), str(target_folder), operation, *args],
                                  input=json.dumps(payload) if payload is not None else None,
                                  text=True, capture_output=True)
        imported = invoke(fixture_module.QA, 'import-evidence', '--project-root', str(target), '--bundle', str(restored_bundle))
        self.assertEqual(imported.returncode, 0, imported.stderr)
        current = invoke(fixture_module.QA, 'candidate', '--project-root', str(target))
        self.assertEqual(current.returncode, 0, current.stderr)
        target_candidate = json.loads(current.stdout)['candidate']
        self.assertEqual(target_candidate, self.fixture.candidate)
        before_transfer = invoke(fixture_module.QA, 'qa-check', '--expect', 'unused', payload={})
        self.assertNotEqual(before_transfer.returncode, 0)
        self.assertIn('not the authoritative writer', before_transfer.stderr)
        read = invoke(fixture_module.EXEC, 'preflight', 'T1')
        self.assertEqual(read.returncode, 0, read.stderr)
        target_app = target / 'app.py'
        original_app = target_app.read_bytes()
        target_app.write_bytes(original_app + b'\n# Changed after verification.\n')
        with self.assertRaisesRegex(ValueError, 'verif'):
            STATE.transfer_authority(self.source, target, 'closure', expected=updated['revisions'],
                target_candidate=target_candidate, qa_cli=fixture_module.QA,
                environments={'T1/command': 'fixture'}, authorized=True)
        self.assertEqual(STATE.get_change(self.source, 'closure')['authority_root'], str(self.source))
        target_app.write_bytes(original_app)
        moved = STATE.transfer_authority(self.source, target, 'closure', expected=updated['revisions'],
                                         target_candidate=target_candidate, qa_cli=fixture_module.QA,
                                         environments={'T1/command': 'fixture'}, authorized=True)
        self.assertEqual(moved['authority_root'], str(target))
        source_guard = subprocess.run([sys.executable, '-B', str(fixture_module.QA), str(folder), 'qa-check', '--expect', 'unused'],
                                      input='{}', text=True, capture_output=True)
        self.assertNotEqual(source_guard.returncode, 0)
        self.assertIn('not the authoritative writer', source_guard.stderr)
        for cli, operation in ((fixture_module.NEW, 'apply'), (fixture_module.EXEC, 'build')):
            blocked = subprocess.run([sys.executable, '-B', str(cli), str(folder), operation, '--expect', '0'],
                                     input='{}', text=True, capture_output=True)
            self.assertIn('not the authoritative writer', blocked.stderr)
        target_qa = json.loads((target_folder / 'qa.json').read_text(encoding='utf-8'))
        assessment = dict(target_qa['assessments'][-1], id='relocated-assessment')
        expected_qa = hashlib.sha256((target_folder / 'qa.json').read_bytes()).hexdigest()
        written = invoke(fixture_module.QA, 'qa-check', '--expect', expected_qa, payload=assessment)
        self.assertEqual(written.returncode, 0, written.stderr)
        final = invoke(fixture_module.QA, 'summary', '--project-root', str(target), '--environment-json',
                       json.dumps({'T1/command': 'fixture'}))
        self.assertEqual(final.returncode, 0, final.stderr)
        self.assertEqual(json.loads(final.stdout)['status'], 'PASS')
        self.assertEqual((folder / 'context.sqlite').read_bytes(), original['context.sqlite'])
        print(json.dumps({'case': 'relocation-and-authority', 'revision_set': updated['revisions'],
                          'verdict': relocated['assessments'][-1]['status'], 'candidate': target_candidate,
                          'artifact_hashes': [item['sha256'] for item in relocated['artifacts']],
                          'row_counts': once['row_counts'], 'old_writer_blocked': True,
                          'new_writer_enabled': True, 'observation_plan_revision': extra['plan_revision']}))

    def test_shared_lock_is_not_a_candidate_input(self):
        candidate = self.fixture.call(fixture_module.QA, 'candidate', '--project-root', str(self.source))['candidate']
        guard = self.fixture.folder.parent / '.contract-closure.guard'
        self.assertTrue(guard.is_file())
        guard.write_bytes(b'lock bookkeeping')
        after_lock = self.fixture.call(fixture_module.QA, 'candidate', '--project-root', str(self.source))['candidate']
        self.assertEqual(candidate, after_lock)
        extra = self.fixture.folder.parent / 'unrelated.md'
        extra.write_text('A real project input.\n')
        after_document = self.fixture.call(fixture_module.QA, 'candidate', '--project-root', str(self.source))['candidate']
        self.assertNotEqual(after_lock, after_document)
        print(json.dumps({'case': 'lock-candidate-boundary', 'lock_ignored': True, 'other_document_fingerprinted': True}))

    def test_observation_only_database_change_does_not_change_spec_revision(self):
        original = self.fixture.folder / 'context.sqlite'
        copied = self.base / 'context-copy.sqlite'
        shutil.copyfile(original, copied)
        scope = (self.fixture.folder / 'SCOPE.md').read_bytes()
        before = STATE._spec_digest(scope, copied.read_bytes())
        with sqlite3.connect(copied) as db:
            db.execute("INSERT INTO nodes(id,kind,title,content,state,origin,details) VALUES (?,?,?,?,?,?,?)",
                       ('EV1', 'evidence', 'Observation', 'Observed locally.', 'observed', 'execution', '{}'))
            db.execute("INSERT INTO evidence(id,scenario_id,plan_revision,candidate,environment,observed_at,command,exit_code,observations,artifact) VALUES (?,?,?,?,?,?,?,?,?,?)",
                       ('EV1', 'S1', 1, 'historical-candidate', 'fixture', '2026-12-09', 'python tests/runner.py', 0, '{}', 'artifact'))
            db.execute('UPDATE spec_meta SET revision=revision+1')
        after = STATE._spec_digest(scope, copied.read_bytes())
        self.assertEqual(before, after)
        with sqlite3.connect(copied) as db:
            db.execute("UPDATE nodes SET content='Changed behavior.' WHERE id='B1'")
        changed = STATE._spec_digest(scope, copied.read_bytes())
        self.assertNotEqual(after, changed)
        print(json.dumps({'case': 'logical-revision', 'before': before, 'after_observation': after,
                          'after_scope_change': changed}))


if __name__ == '__main__':
    unittest.main()
