"""Verify a distributed skill runs the pinned Phone Harness source."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
COMPONENT = ROOT / 'components' / 'phone-harness'
SKILL = COMPONENT / 'skills' / 'phone-harness'
LAUNCHER = Path('scripts/run_phone_harness.py')


@unittest.skipUnless((SKILL / LAUNCHER).is_file(), 'Initialize the Phone Harness fork')
class PhoneHarnessAdapter(unittest.TestCase):
    def test_relocated_skill_reads_the_fork_reference_without_a_device(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            installed = root / 'agent' / 'phone-harness'
            shutil.copytree(SKILL, installed)
            env = dict(os.environ, PHONE_HARNESS_HOME=str(root / 'state'),
                       PH_AGENT_WORKSPACE=str(root / 'workspace'))
            result = subprocess.run(
                [sys.executable, str(installed / LAUNCHER), '--checkout', str(COMPONENT), '--', 'skill'],
                cwd=root, env=env, capture_output=True, text=True, timeout=20,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout, (COMPONENT / 'SKILL.md').read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
