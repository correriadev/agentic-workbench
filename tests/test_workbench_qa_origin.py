import importlib.util
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch


spec = importlib.util.spec_from_file_location(
    'origin_state', Path(__file__).resolve().parents[1] / 'skills/workbench/state.py')
state = importlib.util.module_from_spec(spec)
spec.loader.exec_module(state)


class QaOriginTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve() / 'project'
        self.root.mkdir()
        self.folder = self.root / 'docs/specs/change'
        self.folder.mkdir(parents=True)
        self.project = self.root / 'service'
        self.project.mkdir()
        self.artifact = self.project / 'evidence/result.json'
        self.artifact.parent.mkdir()
        self.artifact.write_text('{"attempt_id":"start"}', encoding='utf-8')
        self.cli = self.root / 'verifier.py'
        self.cli.write_text('', encoding='utf-8')
        self.plan = {
            'change_id': 'change',
            'tasks': [{'id': 'task', 'project_path': str(self.project), 'status': 'completed'}],
            'evidence': [{'id': 'start', 'event': 'started', 'task_id': 'task'},
                         {'id': 'result', 'event': 'result', 'attempt_id': 'start',
                          'artifact_ref': 'evidence/result.json'}],
        }
        self.record = {'id': 'result', 'artifact_ref': 'evidence/result.json',
                       'sha256': state._sha(self.artifact.read_bytes())}
        self.response = {'status': 'PASS', 'candidate': 'candidate', 'qa_revision': 'revision',
                         'assessment': {'evidence_revision': state._sha(state._canonical(self.plan['evidence']).encode()),
                                        'plan_revision': self.plan_revision()},
                         'evidence': [self.record]}
        self.write_plan()

    def plan_revision(self):
        definition = {**{key: value for key, value in self.plan.items() if key not in ('tasks', 'evidence')},
                      'tasks': [{key: value for key, value in task.items()
                                 if key not in ('status', 'phase', 'attempts', 'error')}
                                for task in self.plan['tasks']]}
        return state._sha(state._canonical(definition).encode())

    def write_plan(self):
        (self.folder / 'tasks.json').write_text(json.dumps(self.plan), encoding='utf-8')

    def summary(self, side_effect=None):
        response = SimpleNamespace(returncode=0, stdout=json.dumps(self.response))
        with patch.object(state.subprocess, 'run', side_effect=side_effect or (lambda *args, **kwargs: response)):
            return state._qa_verification(self.cli, self.folder, self.root, candidate='candidate',
                                          environments={}, require_pass=True,
                                          qa_revision='revision', return_summary=True)

    def test_result_path_comes_from_its_recorded_task_and_attempt(self):
        summary = self.summary()
        self.assertEqual(state._qa_evidence_origin(summary, self.record), (self.artifact, 'start'))
        root_artifact = self.root / 'evidence/result.json'
        root_artifact.parent.mkdir()
        root_artifact.write_bytes(self.artifact.read_bytes())
        self.assertNotEqual(root_artifact, state._qa_evidence_origin(summary, self.record)[0])

    def test_exact_absolute_artifact_within_task_is_accepted(self):
        self.plan['evidence'][1]['artifact_ref'] = str(self.artifact)
        self.record['artifact_ref'] = str(self.artifact)
        self.response['assessment']['evidence_revision'] = state._sha(state._canonical(self.plan['evidence']).encode())
        self.write_plan()
        self.assertEqual(state._qa_evidence_origin(self.summary(), self.record), (self.artifact, 'start'))

    def test_untrusted_result_or_attempt_is_rejected(self):
        summary = self.summary()
        for wrong in ({**self.record, 'id': 'missing'}, {**self.record, 'artifact_ref': 'other'},
                      {**self.record, 'sha256': 'f' * 64}):
            with self.subTest(record=wrong):
                self.assertIsNone(state._qa_evidence_origin(summary, wrong))
        self.assertIsNone(state._qa_evidence_origin({'status': 'PASS'}, self.record))
        summary['_workbench_qa_snapshot']['tasks']['evidence'][1]['attempt_id'] = 'missing'
        self.assertIsNone(state._qa_evidence_origin(summary, self.record))

    def test_unsafe_refs_and_wrong_root_are_rejected(self):
        wrong = self.root / 'wrong.json'
        wrong.write_bytes(self.artifact.read_bytes())
        (self.project / 'alias').symlink_to(self.artifact.parent, target_is_directory=True)
        for ref in ('../wrong.json', 'evidence/../evidence/result.json', 'evidence//result.json',
                    'https://example.com/result.json', str(wrong), 'alias/result.json'):
            with self.subTest(ref=ref):
                self.plan['evidence'][1]['artifact_ref'] = ref
                self.record['artifact_ref'] = ref
                self.response['assessment']['evidence_revision'] = state._sha(state._canonical(self.plan['evidence']).encode())
                self.write_plan()
                self.assertIsNone(state._qa_evidence_origin(self.summary(), self.record))

    def test_pins_exact_plan_and_evidence_from_summary(self):
        self.response['assessment']['plan_revision'] = '0' * 64
        with self.assertRaises(ValueError):
            self.summary()
        self.response['assessment']['plan_revision'] = self.plan_revision()
        self.response['assessment']['evidence_revision'] = '0' * 64
        with self.assertRaises(ValueError):
            self.summary()

    def test_task_plan_changed_during_verification_is_rejected(self):
        def mutate(*args, **kwargs):
            self.plan['tasks'][0]['project_path'] = str(self.root)
            self.write_plan()
            return SimpleNamespace(returncode=0, stdout=json.dumps(self.response))
        with self.assertRaises(ValueError):
            self.summary(mutate)

    def test_candidate_only_does_not_require_tasks_snapshot(self):
        (self.folder / 'tasks.json').unlink()
        response = SimpleNamespace(returncode=0, stdout='{"candidate":"candidate"}')
        with patch.object(state.subprocess, 'run', return_value=response):
            self.assertEqual(state._qa_verification(self.cli, self.folder, self.root), 'candidate')

    def test_saved_mapping_uses_effective_task_root(self):
        original = '/nonexistent/original/service'
        self.plan['tasks'][0]['project_path'] = original
        mapping = self.root / '.workbench/evidence-root-maps/change.json'
        mapping.parent.mkdir(parents=True)
        mapping.write_text(json.dumps({'version': 1, 'change_id': 'change',
                                       'roots': {original: str(self.project)}, 'snapshots': {}}))
        self.response['assessment']['plan_revision'] = self.plan_revision()
        self.write_plan()
        self.assertEqual(state._qa_evidence_origin(self.summary(), self.record), (self.artifact, 'start'))

    def test_checkout_prefix_alias_is_allowed_but_task_alias_or_escape_is_not(self):
        alias = Path(self.tmp.name) / 'checkout-alias'
        alias.symlink_to(self.root, target_is_directory=True)
        self.plan['tasks'][0]['project_path'] = str(alias / 'service')
        self.response['assessment']['plan_revision'] = self.plan_revision()
        self.write_plan()
        self.assertEqual(state._qa_evidence_origin(self.summary(), self.record), (self.artifact, 'start'))

        (self.root / 'service-alias').symlink_to(self.project, target_is_directory=True)
        outside = Path(self.tmp.name) / 'outside'
        outside.mkdir()
        (self.root / 'escape').symlink_to(outside, target_is_directory=True)
        for project in (self.root / 'service-alias', self.root / 'escape'):
            with self.subTest(project=project):
                self.plan['tasks'][0]['project_path'] = str(project)
                self.response['assessment']['plan_revision'] = self.plan_revision()
                self.write_plan()
                self.assertIsNone(state._qa_evidence_origin(self.summary(), self.record))
        deep = self.root.joinpath(*[f'level-{n}' for n in range(16)])
        deep.mkdir(parents=True)
        deep_alias = Path(self.tmp.name) / 'deep-alias'
        deep_alias.symlink_to(deep, target_is_directory=True)
        self.plan['tasks'][0]['project_path'] = str(deep_alias)
        self.response['assessment']['plan_revision'] = self.plan_revision()
        self.write_plan()
        self.assertIsNone(state._qa_evidence_origin(self.summary(), self.record))

    def test_same_relative_name_in_another_task_uses_the_correct_root(self):
        other = self.root / 'other'
        (other / 'evidence').mkdir(parents=True)
        (other / 'evidence/result.json').write_bytes(self.artifact.read_bytes())
        self.plan['tasks'].append({'id': 'other', 'project_path': str(other), 'status': 'completed'})
        self.plan['evidence'].extend([{'id': 'other-start', 'event': 'started', 'task_id': 'other'},
                                      {'id': 'other-result', 'event': 'result', 'attempt_id': 'other-start',
                                       'artifact_ref': 'evidence/result.json'}])
        other_record = {**self.record, 'id': 'other-result'}
        self.response['evidence'].append(other_record)
        self.response['assessment']['plan_revision'] = self.plan_revision()
        self.response['assessment']['evidence_revision'] = state._sha(state._canonical(self.plan['evidence']).encode())
        self.write_plan()
        summary = self.summary()
        self.assertEqual(state._qa_evidence_origin(summary, self.record), (self.artifact, 'start'))
        self.assertEqual(state._qa_evidence_origin(summary, other_record), (other / 'evidence/result.json', 'other-start'))

    def test_portable_snapshot_uses_the_exact_file_reported_by_qa(self):
        digest = self.record['sha256']
        portable = self.root / '.workbench/portable-evidence/change/objects' / digest
        portable.parent.mkdir(parents=True)
        portable.write_bytes(self.artifact.read_bytes())
        mapping = self.root / '.workbench/evidence-root-maps/change.json'
        mapping.parent.mkdir(parents=True)
        mapping.write_text(json.dumps({'version': 1, 'change_id': 'change', 'roots': {},
                                       'snapshots': {'result': digest}}))
        self.record['local_snapshot'] = str(portable)
        summary = self.summary()
        self.assertEqual(state._qa_evidence_origin(summary, self.record), (portable, 'start'))
        summary['evidence'][0]['local_snapshot'] = str(self.artifact)
        self.assertIsNone(state._qa_evidence_origin(summary, summary['evidence'][0]))

    def test_saved_mapping_changed_during_verification_is_rejected(self):
        mapping = self.root / '.workbench/evidence-root-maps/change.json'
        mapping.parent.mkdir(parents=True)
        mapping.write_text(json.dumps({'version': 1, 'change_id': 'change', 'roots': {}, 'snapshots': {}}))
        def mutate(*args, **kwargs):
            mapping.write_text(json.dumps({'version': 1, 'change_id': 'change', 'roots': {'a': 'b'}, 'snapshots': {}}))
            return SimpleNamespace(returncode=0, stdout=json.dumps(self.response))
        with self.assertRaises(ValueError):
            self.summary(mutate)


if __name__ == '__main__':
    unittest.main()
