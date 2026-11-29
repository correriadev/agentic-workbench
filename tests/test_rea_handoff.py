"""Exercise a real REA evidence bundle through the Journey Verifier initializer."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
REA = ROOT / 'components/rea/scripts/rea.mjs'
BUILT = ROOT / 'components/rea/dist/cli-runtime/cli.js'
JOURNEY = ROOT / 'skills/journey-verifier/scripts/init_suite.py'


@unittest.skipUnless(BUILT.is_file() and shutil.which('node') and shutil.which('git'),
                     'Build the REA component and install Node.js and Git first')
class ReaJourneyHandoff(unittest.TestCase):
    def test_analysis_bundle_is_authenticated_and_initializes_a_separate_suite(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            target = root / 'target'
            target.mkdir()
            marker = root / 'target-executed'
            (target / 'package.json').write_text(json.dumps({'name': 'fixture', 'version': '1.0.0', 'main': 'index.js'}))
            (target / 'index.js').write_text(
                f'require("fs").writeFileSync({json.dumps(str(marker))}, "unexpected");\n'
                'exports.reply = name => `hello ${name}`;\n', encoding='utf-8')
            bundle = root / 'evidence.json'
            command = ['node', str(REA), 'analyze-javascript-application', str(target),
                       '--semantic-analysis', 'structure-only', '--evidence_output', str(bundle), '--json']
            result = subprocess.run(command, capture_output=True, text=True, timeout=90)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertFalse(marker.exists(), 'the static analysis did not execute this fixture')
            evidence = json.loads(bundle.read_text(encoding='utf-8'))
            self.assertEqual(len(evidence['records']), 1)
            record = evidence['records'][0]
            self.assertEqual(record['operation'], 'analyze_javascript_application')
            inspection = subprocess.run(['node', str(REA), 'inspect-evidence-bundle',
                                         json.dumps({'path': str(bundle)}), '--json'],
                                        capture_output=True, text=True, timeout=30)
            self.assertEqual(inspection.returncode, 0, inspection.stderr)
            self.assertEqual(json.loads(inspection.stdout)['records'][0]['evidence_id'], record['evidence_id'])
            suite = root / 'e2e-suite'
            initialized = subprocess.run([sys.executable, '-B', str(JOURNEY), '--bundle', str(bundle), str(suite)],
                                         capture_output=True, text=True, timeout=30)
            self.assertEqual(initialized.returncode, 0, initialized.stderr)
            handoff = json.loads(initialized.stdout)
            self.assertEqual(handoff['bundle_sha256'], hashlib.sha256(bundle.read_bytes()).hexdigest())
            self.assertEqual(Path(handoff['suite']), suite)
            self.assertTrue((suite / '.git').is_dir())


if __name__ == '__main__':
    unittest.main()
