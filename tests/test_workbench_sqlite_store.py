"""Verify live SQLite authority and fail-closed legacy access in disposable roots."""
import hashlib
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import unittest

import test_workbench_migration as migration


ROOT = Path(__file__).resolve().parents[1]
STATE = migration.api
WORKBENCH = ROOT / 'skills/workbench/cli.py'
EXEC = ROOT / 'skills/execute-scope/contract.py'
QA = ROOT / 'skills/qa-scope/contract.py'
NEW = ROOT / 'skills/new-scope/contract.py'


def sha(data):
    return hashlib.sha256(data).hexdigest()


class SQLiteAuthority(unittest.TestCase):
    def setUp(self):
        fixture = migration.Migration('runTest')
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.root = fixture.root
        self.folder, self.tasks, self.qa, self.artifact = fixture.legacy('alpha')
        self.originals = {name: (self.folder / name).read_bytes() for name in ('SCOPE.md', 'tasks.json', 'qa.json')}
        self.imported = STATE.import_legacy(self.root, 'alpha')

    def require(self, name):
        self.assertTrue(callable(getattr(STATE, name, None)), f'SQLite authority entry {name} is missing')
        return getattr(STATE, name)

    def activate(self):
        return self.require('activate_sqlite')(self.root, 'alpha', expected=self.imported['revisions'], authorized=True)

    def test_activation_requires_authorization_and_exact_imported_sources(self):
        activate = self.require('activate_sqlite')
        with self.assertRaises(PermissionError):
            activate(self.root, 'alpha', expected=self.imported['revisions'])
        with self.assertRaisesRegex(ValueError, 'revision|stale'):
            activate(self.root, 'alpha', expected={'spec': 'stale', 'task': 'stale', 'qa': 'stale'}, authorized=True)
        self.assertEqual(STATE.get_change(self.root, 'alpha')['owner'], 'legacy')
        task_file = self.folder / 'tasks.json'
        task_file.write_bytes(self.originals['tasks.json'] + b' ')
        with self.assertRaisesRegex(ValueError, 'changed|snapshot|stale'):
            activate(self.root, 'alpha', expected=self.imported['revisions'], authorized=True)
        task_file.write_bytes(self.originals['tasks.json'])
        result = activate(self.root, 'alpha', expected=self.imported['revisions'], authorized=True)
        self.assertEqual(result['owner'], 'sqlite')
        self.assertEqual(STATE.get_change(self.root, 'alpha')['authority_root'], str(self.root))
        self.assertEqual({name: (self.folder / name).read_bytes() for name in self.originals}, self.originals)

    def test_live_rows_survive_stale_legacy_files_and_reject_stale_writes(self):
        self.activate()
        read = self.require('read_canonical')
        write = self.require('write_canonical')
        original, original_digest = read(self.root, 'alpha', 'tasks.json')
        self.assertEqual(original, self.tasks)
        self.assertEqual(original_digest, sha(self.originals['tasks.json']))
        (self.folder / 'tasks.json').write_text('{"stale": true}\n', encoding='utf-8')
        self.assertEqual(read(self.root, 'alpha', 'tasks.json')[0], original)
        updated = json.loads(json.dumps(original))
        updated['evidence'].append({'id': 'event-2', 'event': 'result', 'candidate_after': 'candidate-2'})
        saved = write(self.root, 'alpha', 'tasks.json', updated, expected=original_digest, authorized=True)
        self.assertNotEqual(saved['sha256'], original_digest)
        with self.assertRaisesRegex(ValueError, 'stale|changed|digest'):
            write(self.root, 'alpha', 'tasks.json', original, expected=original_digest, authorized=True)
        self.assertEqual(read(self.root, 'alpha', 'tasks.json')[0], updated)
        self.assertEqual(STATE.read_snapshot(self.root, 'alpha', 'tasks.json'), self.originals['tasks.json'])
        self.assertEqual({item['id'] for item in STATE.get_change(self.root, 'alpha')['observations']}, {'event-1', 'event-2'})
        with sqlite3.connect(STATE.paths(self.root, mode='local')['work']) as db:
            current = db.execute("SELECT content FROM canonical_documents WHERE change_id='alpha' AND name='tasks.json'").fetchone()[0]
        self.assertEqual(json.loads(current), updated)

    def test_legacy_contract_commands_are_refused_after_activation(self):
        self.activate()
        cases = [(EXEC, ['inspect'], None), (EXEC, ['preflight', 'T1'], None),
                 (QA, ['inspect'], None), (QA, ['qa-plan', '--expect', sha(self.originals['qa.json'])], self.qa['contract']),
                 (NEW, ['apply', '--expect', '0'], {})]
        for cli, args, payload in cases:
            with self.subTest(cli=cli.name, operation=args[0]):
                run = subprocess.run([sys.executable, '-B', str(cli), str(self.folder), *args],
                                     input=json.dumps(payload) if payload is not None else None,
                                     text=True, capture_output=True)
                self.assertNotEqual(run.returncode, 0)
                self.assertIn('SQLite', run.stderr)
        self.assertEqual({name: (self.folder / name).read_bytes() for name in self.originals}, self.originals)

    def test_cli_exposes_authorized_opt_in(self):
        self.require('activate_sqlite')
        payload = json.dumps({'change_id': 'alpha', 'expected': self.imported['revisions']})
        command = [sys.executable, '-B', str(WORKBENCH), '--root', str(self.root), '--intent', 'implement',
                   '--request', 'Activate local contract storage.', '--state-action', 'activate-sqlite', '--payload-json', payload]
        denied = subprocess.run(command, text=True, capture_output=True)
        self.assertNotEqual(denied.returncode, 0)
        self.assertEqual(STATE.get_change(self.root, 'alpha')['owner'], 'legacy')
        accepted = subprocess.run(command + ['--effect', 'write'], text=True, capture_output=True)
        self.assertEqual(accepted.returncode, 0, accepted.stderr)
        self.assertEqual(json.loads(accepted.stdout)['owner'], 'sqlite')


if __name__ == '__main__':
    unittest.main()
