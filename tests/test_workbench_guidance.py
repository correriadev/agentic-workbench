"""Check distributed guidance and matched-pilot reporting boundaries."""
import importlib.util
from pathlib import Path
import shutil
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
PILOT = ROOT / 'benchmarks/workbench_evolut/pilot.py'


def pilot(test):
    test.assertTrue(PILOT.is_file(), 'The versioned workbench pilot entry is missing')
    spec = importlib.util.spec_from_file_location('workbench_pilot', PILOT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Guidance(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='guidance-')
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        cli = self.root / 'skills/workbench/cli.py'
        cli.parent.mkdir(parents=True)
        shutil.copyfile(ROOT / 'skills/workbench/cli.py', cli)
        self.guide = self.root / 'docs/adr/guides/nested.md'
        self.guide.parent.mkdir(parents=True)
        (self.root / 'README.md').write_text('python skills/workbench/cli.py --root . --intent prepare --request demo --effect read\n')

    def test_nested_obsolete_flag_and_local_state_dependency_are_rejected(self):
        runner = pilot(self)
        self.guide.write_text('python skills/workbench/cli.py --root . --intent prepare --request demo --old-route\n')
        result = runner.audit_guidance(self.root)
        self.assertTrue(any('docs/adr/guides/nested.md' in issue and '--old-route' in issue for issue in result['issues']))
        self.guide.write_text('python skills/workbench/cli.py --root . --intent implement --request demo --tasks-file .project-agent/work/tasks.json\n')
        result = runner.audit_guidance(self.root)
        self.assertTrue(any('.project-agent' in issue for issue in result['issues']))
        self.guide.write_text('python skills/workbench/cli.py --root . --intent investigate --request demo --query invoice --effect read\n')
        self.assertEqual(runner.audit_guidance(self.root)['issues'], [])

    def test_results_keep_failures_missing_cost_and_session_isolation(self):
        runner = pilot(self)
        records = []
        for arm in ('manual', 'workbench'):
            for number, case in enumerate(runner.CASES):
                records.append(dict(case=case, arm=arm, session_id=f'{arm}-{number}', candidate='same-candidate',
                                    model='same-model', success=True, elapsed_seconds=1.0,
                                    usage={'input_tokens': 10, 'output_tokens': 2, 'cost_usd': 0.01},
                                    trace_path=f'{arm}-{number}.json', independently_verified=True))
        records[0]['success'] = False
        records[-1]['usage'] = None
        summary = runner.summarize(records)
        self.assertEqual(summary['arms']['manual']['accepted'], 4)
        self.assertTrue(summary['failures'])
        self.assertIsNone(summary['arms']['workbench']['cost_usd'])
        self.assertTrue(any('usage' in item.lower() for item in summary['limitations']))
        self.assertIsNone(summary['performance_claim'])
        records[1]['session_id'] = records[0]['session_id']
        duplicate = runner.summarize(records)
        self.assertEqual(duplicate['status'], 'INCONCLUSIVE')
        self.assertTrue(any('session' in item.lower() for item in duplicate['limitations']))


if __name__ == '__main__':
    unittest.main()
