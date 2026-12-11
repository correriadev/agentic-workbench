"""An exact artifact target survives every cross-process handoff."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


CLI = Path(__file__).resolve().parents[1] / 'skills/workbench/cli.py'


class TargetBinding(unittest.TestCase):
    def test_artifact_target_is_retained_and_cannot_be_retargeted(self):
        with tempfile.TemporaryDirectory(prefix='workbench-target-') as temporary:
            base = Path(temporary).resolve()
            checkout = base / 'checkout'
            checkout.mkdir()
            artifact = base / 'device.bin'
            artifact.write_bytes(b'firmware')
            other = base / 'other.bin'
            other.write_bytes(b'other')
            common = [sys.executable, '-B', str(CLI), '--root', str(checkout), '--intent', 'investigate',
                      '--request', 'Inspect this firmware.', '--effect', 'read']
            env = dict(os.environ, TMPDIR=str(base))
            opened = subprocess.run(common + ['--target-kind', 'artifact', '--target', str(artifact)],
                                    capture_output=True, text=True, env=env)
            self.assertEqual(opened.returncode, 0, opened.stderr)
            output = json.loads(opened.stdout)
            self.assertEqual(output['handoff']['target'], str(artifact))
            run = output['run']
            self.assertEqual(run.get('target'), str(artifact), 'Run must carry the exact artifact target')
            view = subprocess.run(common + ['--run-id', run['run_id'], '--run-action', 'view'],
                                  capture_output=True, text=True, env=env)
            self.assertEqual(view.returncode, 0, view.stderr)
            self.assertEqual(json.loads(view.stdout)['run']['target'], str(artifact))
            changed = subprocess.run(common + ['--run-id', run['run_id'], '--run-action', 'view',
                                                '--target-kind', 'artifact', '--target', str(other)],
                                     capture_output=True, text=True, env=env)
            self.assertNotEqual(changed.returncode, 0)
            self.assertIn('target', changed.stderr.lower())

            action = {'id': 'inspect-artifact', 'action': 'inspect', 'cause': 'Inspect the firmware',
                      'producer': 'coordinator', 'effects': ['read']}
            dispatch = common + ['--run-id', run['run_id'], '--run-action', 'dispatch',
                                 '--expect-sequence', str(run['sequence']), '--run-payload-json']
            denied = subprocess.run(dispatch + [json.dumps(dict(action, target=str(other)))],
                                    capture_output=True, text=True, env=env)
            self.assertEqual(denied.returncode, 2, denied.stdout or denied.stderr)
            self.assertIn('artifact target', denied.stderr.lower())
            accepted = subprocess.run(dispatch + [json.dumps(action)], capture_output=True, text=True, env=env)
            self.assertEqual(accepted.returncode, 0, accepted.stderr)
            self.assertEqual(json.loads(accepted.stdout)['handoff']['target'], str(artifact))


if __name__ == '__main__':
    unittest.main()
