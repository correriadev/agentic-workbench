"""Atomic persistence and ephemeral cross-process projection checks."""

import importlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / 'skills/workbench/run_memory.py'


class RunMemoryExtraTests(unittest.TestCase):
    def setUp(self):
        self.assertTrue(RUNTIME.is_file(), 'Run-memory runtime is missing')
        self.module = importlib.import_module('skills.workbench.run_memory')
        self.temp = tempfile.TemporaryDirectory(prefix='workbench-extra-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.checkout = self.root / 'checkout'
        self.checkout.mkdir()
        self.memory = self.module.RunMemory.open(checkout=self.checkout, run_id='run-a')
        self.addCleanup(self.memory.close)
        self.query = {'run_id': 'run-a', 'task_id': 'task-a', 'role': 'verifier',
                      'revision': 'r1', 'candidate': 'candidate-1',
                      'target': {'resource': 'staging-a'}, 'limit': 100}
        self.memory.set_context(task_id='task-a', revision='r1', candidate='candidate-1',
                                target=self.query['target'])

    def event(self, number, summary='bounded fact'):
        return {'id': f'event-{number}', 'run_id': 'run-a', 'task_id': 'task-a',
                'revision': 'r1', 'candidate': 'candidate-1', 'target': {'resource': 'staging-a'},
                'kind': 'claim', 'producer': 'producer-session', 'summary': summary,
                'evidence_ref': 'sha256:fixture'}

    def test_failed_checkpoint_publication_leaves_no_destination_and_is_retryable(self):
        self.memory.record(role='builder', event=self.event(1))
        path = self.root / 'checkpoint.json'
        with mock.patch.object(self.module.os, 'link', side_effect=OSError('simulated interruption')):
            with self.assertRaises(OSError):
                self.memory.checkpoint(path)
        self.assertFalse(path.exists())
        self.assertEqual(sorted(p.name for p in self.root.iterdir()), ['checkout'])
        self.memory.checkpoint(path)
        original = path.read_bytes()
        with self.assertRaises(ValueError):
            self.memory.checkpoint(path)
        self.assertEqual(path.read_bytes(), original)

    def test_ephemeral_projection_is_readable_by_another_process_and_removed(self):
        self.assertTrue(hasattr(self.memory, 'publish_view'), 'Ephemeral projection API is missing')
        self.memory.record(role='builder', event=self.event(1))
        expected = self.memory.view(**self.query)
        publication = self.memory.publish_view(**self.query)
        projection = Path(publication['path'])
        self.assertTrue(projection.is_file())
        self.assertTrue(projection.resolve().is_relative_to(Path(self.memory.run_dir).resolve()))
        command = [sys.executable, '-B', str(RUNTIME), 'view', '--checkout', str(self.checkout),
                   '--projection', str(projection), '--run-id', 'run-a', '--task-id', 'task-a',
                   '--role', 'verifier', '--revision', 'r1', '--candidate', 'candidate-1',
                   '--target-json', json.dumps(self.query['target']), '--limit', '100']
        result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), expected)
        wrong = command.copy()
        wrong[wrong.index('--candidate') + 1] = 'other-candidate'
        rejected = subprocess.run(wrong, cwd=ROOT, capture_output=True, text=True, check=False)
        self.assertNotEqual(rejected.returncode, 0)
        self.assertNotIn('bounded fact', rejected.stdout)
        self.memory.close()
        self.assertFalse(projection.exists())

    def test_projection_has_a_byte_limit_even_when_event_limit_is_large(self):
        for index in range(40):
            self.memory.record(role='builder', event=self.event(index, 'x' * 1800))
        view = self.memory.view(**self.query)
        self.assertLessEqual(len(json.dumps(view, ensure_ascii=False).encode()), 16384)
        self.assertIn('event-39', [event['id'] for event in view['events']])
        self.assertGreater(len(view['events']), 0)

    def test_context_advance_revokes_old_projection_without_reusing_its_path(self):
        self.assertTrue(hasattr(self.memory, 'publish_view'), 'Ephemeral projection API is missing')
        self.memory.record(role='builder', event=self.event(1))
        old = Path(self.memory.publish_view(**self.query)['path'])
        self.memory.set_context(task_id='task-a', revision='r2', candidate='candidate-2',
                                target=self.query['target'])
        command = [sys.executable, '-B', str(RUNTIME), 'view', '--checkout', str(self.checkout),
                   '--projection', str(old), '--run-id', 'run-a', '--task-id', 'task-a',
                   '--role', 'verifier', '--revision', 'r1', '--candidate', 'candidate-1',
                   '--target-json', json.dumps(self.query['target']), '--limit', '100']
        rejected = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=False)
        self.assertNotEqual(rejected.returncode, 0)
        self.assertNotIn('bounded fact', rejected.stdout)
        current = dict(self.query, revision='r2', candidate='candidate-2')
        new = Path(self.memory.publish_view(**current)['path'])
        self.assertNotEqual(old, new)
        self.assertTrue(new.exists())


if __name__ == '__main__':
    unittest.main()
