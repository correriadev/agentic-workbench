"""Exercise opt-in SQLite authority across fresh local processes."""
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import unittest

import test_workbench_sqlite_store as fixture


ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / 'skills/workbench/state.py'


class StoreJourney(unittest.TestCase):
    def test_restart_reads_live_rows_and_preserves_legacy_contracts(self):
        value = fixture.SQLiteAuthority('runTest')
        value.setUp()
        self.addCleanup(value.doCleanups)
        payload = json.dumps({'change_id': 'alpha', 'expected': value.imported['revisions']})
        activated = subprocess.run([sys.executable, '-B', str(fixture.WORKBENCH), '--root', str(value.root),
                                    '--intent', 'implement', '--request', 'Use local state.', '--effect', 'write',
                                    '--state-action', 'activate-sqlite', '--payload-json', payload],
                                   text=True, capture_output=True)
        self.assertEqual(activated.returncode, 0, activated.stderr)
        self.assertEqual(json.loads(activated.stdout)['owner'], 'sqlite')
        program = '''import importlib.util,json,sys
s=importlib.util.spec_from_file_location("state",sys.argv[1]); m=importlib.util.module_from_spec(s); s.loader.exec_module(m)
root=sys.argv[2]; doc,digest=m.read_canonical(root,"alpha","tasks.json")
if sys.argv[3]=="write":
 doc["evidence"].append({"id":"restart-event","event":"started","candidate":"candidate-after-restart"})
 m.write_canonical(root,"alpha","tasks.json",doc,expected=digest,authorized=True)
 doc,digest=m.read_canonical(root,"alpha","tasks.json")
print(json.dumps({"document":doc,"digest":digest,"owner":m.get_change(root,"alpha")["owner"]}))
'''
        def fresh(operation):
            run = subprocess.run([sys.executable, '-B', '-c', program, str(STATE), str(value.root), operation],
                                 text=True, capture_output=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            return json.loads(run.stdout)
        written = fresh('write')
        restarted = fresh('read')
        self.assertEqual(written, restarted)
        self.assertEqual(restarted['document']['evidence'][-1]['id'], 'restart-event')
        self.assertEqual({name: (value.folder / name).read_bytes() for name in value.originals}, value.originals)
        denied = subprocess.run([sys.executable, '-B', str(fixture.EXEC), str(value.folder), 'inspect'],
                                text=True, capture_output=True)
        self.assertNotEqual(denied.returncode, 0)
        self.assertIn('SQLite', denied.stderr)
        (value.folder / 'tasks.json').unlink()
        (value.folder / 'qa.json').unlink()
        after_removal = fresh('read')
        self.assertEqual(after_removal, restarted)
        self.assertFalse((value.folder / 'tasks.json').exists())
        self.assertFalse((value.folder / 'qa.json').exists())
        self.assertEqual(fixture.STATE.read_snapshot(value.root, 'alpha', 'tasks.json'), value.originals['tasks.json'])
        with sqlite3.connect(fixture.STATE.paths(value.root, mode='local')['work']) as db:
            rows = db.execute("SELECT name FROM canonical_documents WHERE change_id='alpha' ORDER BY name").fetchall()
        self.assertEqual(rows, [('qa.json',), ('tasks.json',)])
        print(json.dumps({'case': 'sqlite-opt-in-restart', 'authority': restarted['owner'],
                          'live_event': restarted['document']['evidence'][-1]['id'],
                          'legacy_hashes': 'unchanged before disposable deletion', 'legacy_writer': 'refused',
                          'json_recreated': False, 'canonical_rows': [row[0] for row in rows],
                          'snapshot_role': 'historical copy'}))


if __name__ == '__main__':
    unittest.main()
