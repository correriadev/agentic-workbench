"""Exercise serialized dispatch, read-only recovery and candidate verification."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import importlib.util
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest


ROOT = Path(__file__).resolve().parents[1]
STATE_PATH = ROOT / 'skills/workbench/state.py'
QA = ROOT / 'skills/qa-scope/contract.py'
spec = importlib.util.spec_from_file_location('recovery_state', STATE_PATH)
api = importlib.util.module_from_spec(spec)
spec.loader.exec_module(api)

ADAPTER = '''import sqlite3
class Resource:
 def __init__(self, config): self.path = config['path']
 def __enter__(self):
  self.db = sqlite3.connect('file:' + self.path + '?mode=ro', uri=True)
  return self
 def __exit__(self, *args): self.db.close()
 def identity(self): return {'resource': self.db.execute('SELECT name FROM identity').fetchone()[0]}
 def read(self, request): return {'writes': self.db.execute('SELECT COUNT(*) FROM operations').fetchone()[0]}
 def operation_record(self, correlation):
  row = self.db.execute('SELECT id FROM operations WHERE id=?', (correlation,)).fetchone()
  return {'id': row[0], 'status': 'committed'} if row else None
def bind_readonly(config): return Resource(config)
'''


def sha(data):
    return hashlib.sha256(data).hexdigest()


def canonical(value):
    return sha(json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(',', ':')).encode())


class Recovery(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='recovery-')
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.root = self.base / 'project'
        self.root.mkdir()
        api.prepare(self.root, authorized=True)
        (self.root / 'README.md').write_text('Initial guidance.\n')
        (self.root / 'tests').mkdir()
        (self.root / 'tests/adapter.py').write_text(ADAPTER)
        self.a, self.b = self.base / 'a.db', self.base / 'b.db'
        for path, name in ((self.a, 'A'), (self.b, 'B')):
            with sqlite3.connect(path) as db:
                db.executescript('CREATE TABLE identity(name TEXT); CREATE TABLE operations(id TEXT);')
                db.execute('INSERT INTO identity VALUES (?)', (name,))
        self.folder = self.root / 'docs/specs/recovery'
        self.folder.mkdir(parents=True)
        scope = b'# Scope\nA1 Configure A.\nR1 Wrong resource.\n'
        (self.folder / 'SCOPE.md').write_bytes(scope)
        contract = {'change_id': 'recovery', 'scope_revision': sha(scope), 'obligations': [], 'risk_coverage': []}
        (self.folder / 'qa.json').write_text(json.dumps({'contract': contract,
            'assessments': [{'id': 'old', 'status': 'PASS', 'candidate': 'unverified-candidate'}]}))
        check = {'id': 'write', 'command': 'guarded_write', 'qa_ids': [], 'files': ['tests/adapter.py'],
                 'guarded_write': {'adapter': 'tests/adapter.py', 'config': {'path': str(self.a)}, 'read': {}}}
        self.plan = {'change_id': 'recovery', 'scope_revision': sha(scope), 'qa_revision': canonical(contract),
                     'tasks': [{'id': 'T1', 'project_path': str(self.root), 'kind': 'implementation',
                                'files_allowed': ['tests/adapter.py'], 'depends_on': [], 'status': 'pending',
                                'phase': 'red_pending', 'evidence_checks': [check]}], 'evidence': []}
        (self.folder / 'tasks.json').write_text(json.dumps(self.plan))
        self.revisions = api.import_legacy(self.root, 'recovery')['revisions']
        self.candidate = self.current_candidate()

    def current_candidate(self):
        result = subprocess.run([sys.executable, '-B', str(QA), str(self.folder), 'candidate',
                                 '--project-root', str(self.root)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)['candidate']

    def require(self, name):
        self.assertTrue(callable(getattr(api, name, None)), f'Durable recovery entry {name} is missing')

    def claim(self, key):
        self.require('claim_dispatch')
        return api.claim_dispatch(self.root, 'recovery', 'T1', attempt_key=key, request_id='request-1',
             request_excerpt='Configure A only.', target_identity={'resource': 'A'}, effects=['write'],
             expected_revisions=self.revisions, candidate=self.candidate, qa_cli=QA, check_id='write',
             correlation='operation-1', expected_values={'writes': 1})

    def test_only_one_competing_dispatch_claims_the_task(self):
        self.require('claim_dispatch')
        barrier = threading.Barrier(2)
        def worker(key):
            barrier.wait()
            return self.claim(key)
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(worker, ['attempt-a', 'attempt-b']))
        self.assertEqual(sum(result['claimed'] for result in results), 1)
        self.assertEqual(len({result['attempt_key'] for result in results}), 1)

    def test_resume_is_read_only_and_requires_exact_target_writer_and_correlation(self):
        for name in ('claim_dispatch', 'record_effect', 'reconcile_effect', 'get_dispatch'):
            self.require(name)
        self.claim('attempt-1')
        with sqlite3.connect(self.a) as db:
            db.execute('INSERT INTO operations VALUES (?)', ('operation-1',))
        receipt = {'id': 'receipt-1', 'candidate': self.candidate,
                   'target_identity': {'resource': 'A'}, 'correlation': 'operation-1'}
        api.record_effect(self.root, 'recovery', 'attempt-1', receipt=receipt)
        (self.root / 'README.md').write_text('Updated guidance.\n')
        final = self.current_candidate()
        result = api.reconcile_effect(self.root, 'recovery', 'attempt-1', final_candidate=final,
                                      qa_cli=QA, require_correlation=True)
        self.assertEqual(result['status'], 'PASS')
        self.assertEqual(result['target_identity'], {'resource': 'A'})
        self.assertEqual(api.get_dispatch(self.root, 'recovery', 'attempt-1')['receipt'], receipt)
        with sqlite3.connect(self.a) as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM operations').fetchone()[0], 1)
            db.execute("UPDATE identity SET name='B'")
        with sqlite3.connect(self.b) as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM operations').fetchone()[0], 0)
        wrong = api.reconcile_effect(self.root, 'recovery', 'attempt-1', final_candidate=final,
                                     qa_cli=QA, require_correlation=True)
        self.assertEqual(wrong['status'], 'INCONCLUSIVE')
        with sqlite3.connect(self.a) as db:
            db.execute("UPDATE identity SET name='A'")
            db.execute("UPDATE operations SET id='different'")
        missing = api.reconcile_effect(self.root, 'recovery', 'attempt-1', final_candidate=final,
                                       qa_cli=QA, require_correlation=True)
        self.assertEqual(missing['status'], 'INCONCLUSIVE')
        adapter = self.root / 'tests/adapter.py'
        adapter.write_text(adapter.read_text() + '\n# A changed writer.\n')
        changed = api.reconcile_effect(self.root, 'recovery', 'attempt-1', final_candidate=self.current_candidate(),
                                       qa_cli=QA, require_correlation=True)
        self.assertEqual(changed['status'], 'INCONCLUSIVE')
        self.assertIn('writer', changed['reason'].lower())

    def test_authority_transfer_rejects_an_unverified_candidate(self):
        bundle = self.base / 'state.zip'
        api.export_portable(self.root, ['recovery'], bundle)
        target = self.base / 'target'
        target.mkdir()
        api.prepare(target, authorized=True)
        api.import_portable(target, bundle)
        folder = target / 'docs/specs/recovery'
        folder.mkdir(parents=True)
        for name in ('SCOPE.md', 'tasks.json', 'qa.json'):
            (folder / name).write_bytes(api.read_snapshot(target, 'recovery', name))
        with self.assertRaisesRegex(ValueError, 'verif'):
            api.transfer_authority(self.root, target, 'recovery', expected=self.revisions,
                                   target_candidate='unverified-candidate', authorized=True)
        self.assertEqual(api.get_change(self.root, 'recovery')['authority_root'], str(self.root))


if __name__ == '__main__':
    unittest.main()
