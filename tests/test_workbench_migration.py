"""Exercise transactional migration, logical revisions, and portable history."""
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest


STATE = Path(__file__).resolve().parents[1] / 'skills/workbench/state.py'
spec = importlib.util.spec_from_file_location('migration_state', STATE)
api = importlib.util.module_from_spec(spec)
spec.loader.exec_module(api)


def sha(value):
    return hashlib.sha256(value).hexdigest()


def canonical(value):
    return sha(json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(',', ':')).encode())


class Migration(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='migration-')
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.root = self.base / 'original'
        self.root.mkdir()
        api.prepare(self.root, authorized=True)
        self.require_api('import_legacy')
        self.require_api('get_change')
        self.require_api('export_portable')
        self.require_api('import_portable')

    def require_api(self, name):
        self.assertTrue(callable(getattr(api, name, None)), f'Transactional migration entry {name} is missing')

    def legacy(self, change, *, duplicate=False):
        folder = self.root / 'docs/specs' / change
        folder.mkdir(parents=True)
        scope = b'# Scope\nA1 Verified behavior.\nR1 Failure.\n'
        (folder / 'SCOPE.md').write_bytes(scope)
        contract = {'change_id': change, 'scope_revision': sha(scope), 'obligations': [], 'risk_coverage': []}
        qa = {'contract': contract, 'assessments': [{'id': 'assessment-1', 'status': 'PASS', 'candidate': 'candidate-1'}]}
        event = {'id': 'event-1', 'event': 'result', 'plan_revision': 'plan-original', 'candidate_after': 'candidate-1',
                 'artifact_ref': 'observations/result.json'}
        events = [event, dict(event, candidate_after='different')] if duplicate else [event]
        tasks = {'change_id': change, 'scope_revision': sha(scope), 'qa_revision': canonical(contract),
                 'tasks': [{'id': 'T1', 'kind': 'implementation', 'status': 'completed', 'phase': 'completed'}],
                 'evidence': events}
        (folder / 'tasks.json').write_text(json.dumps(tasks), encoding='utf-8')
        (folder / 'qa.json').write_text(json.dumps(qa), encoding='utf-8')
        artifact = self.root / 'observations/result.json'
        artifact.parent.mkdir(exist_ok=True)
        artifact.write_text('{"observed":true}', encoding='utf-8')
        return folder, tasks, qa, artifact

    def test_repeated_import_preserves_rows_and_original_files(self):
        folder, tasks, qa, artifact = self.legacy('alpha')
        originals = {p.name: p.read_bytes() for p in folder.iterdir()}
        first = api.import_legacy(self.root, 'alpha')
        second = api.import_legacy(self.root, 'alpha')
        self.assertEqual(first['row_counts'], second['row_counts'])
        restored = api.get_change(self.root, 'alpha')
        self.assertEqual(restored['owner'], 'legacy')
        self.assertEqual(restored['observations'][0]['plan_revision'], 'plan-original')
        self.assertEqual(restored['observations'][0]['candidate_after'], 'candidate-1')
        self.assertEqual(restored['assessments'][0]['status'], 'PASS')
        self.assertEqual(restored['artifacts'][0]['sha256'], sha(artifact.read_bytes()))
        self.assertEqual({p.name: p.read_bytes() for p in folder.iterdir()}, originals)

    def test_partial_import_rolls_back_and_leaves_legacy_usable(self):
        folder, tasks, qa, artifact = self.legacy('broken', duplicate=True)
        before = (folder / 'tasks.json').read_bytes()
        with self.assertRaises(ValueError):
            api.import_legacy(self.root, 'broken')
        self.assertIsNone(api.get_change(self.root, 'broken'))
        self.assertEqual((folder / 'tasks.json').read_bytes(), before)
        self.assertTrue(artifact.is_file())

    def test_stale_revisions_fail_and_portable_changes_keep_identity(self):
        folder, tasks, qa, artifact = self.legacy('alpha')
        self.legacy('beta')
        original = api.import_legacy(self.root, 'alpha')
        api.import_legacy(self.root, 'beta')
        old = original['revisions']
        new_scope = b'# Scope\nA1 Revised behavior.\nR1 Failure.\n'
        (folder / 'SCOPE.md').write_bytes(new_scope)
        qa['contract']['scope_revision'] = sha(new_scope)
        tasks['scope_revision'] = sha(new_scope)
        tasks['qa_revision'] = canonical(qa['contract'])
        (folder / 'qa.json').write_text(json.dumps(qa), encoding='utf-8')
        (folder / 'tasks.json').write_text(json.dumps(tasks), encoding='utf-8')
        updated = api.import_legacy(self.root, 'alpha', expected=old)
        self.assertNotEqual(updated['revisions']['spec'], old['spec'])
        with self.assertRaises(ValueError):
            api.import_legacy(self.root, 'alpha', expected=old)
        bundle = self.base / 'portable.zip'
        api.export_portable(self.root, ['alpha', 'beta'], bundle)
        destination = self.base / 'destination'
        destination.mkdir()
        api.prepare(destination, authorized=True)
        api.import_portable(destination, bundle)
        once = api.get_change(destination, 'alpha')
        api.import_portable(destination, bundle)
        again = api.get_change(destination, 'alpha')
        self.assertEqual(once, again)
        self.assertEqual(once['assessments'][0]['candidate'], 'candidate-1')
        self.assertEqual(once['artifacts'][0]['sha256'], sha(artifact.read_bytes()))
        self.assertEqual(api.get_change(destination, 'beta')['change_id'], 'beta')


if __name__ == '__main__':
    unittest.main()
