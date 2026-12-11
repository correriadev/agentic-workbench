import hashlib
import importlib.util
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest import mock

spec = importlib.util.spec_from_file_location('freshness_state', Path(__file__).resolve().parents[1] / 'skills/workbench/state.py')
state = importlib.util.module_from_spec(spec)
spec.loader.exec_module(state)
spec = importlib.util.spec_from_file_location('freshness_journal', Path(__file__).resolve().parents[1] / 'skills/workbench/run_memory.py')
journal = importlib.util.module_from_spec(spec)
spec.loader.exec_module(journal)


class TargetFreshnessTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / 'checkout'
        self.root.mkdir()
        self.file = self.root / 'evidence.json'
        self.file.write_text('{}')
        self.binding = {'target_bindings': {'one': 'QA-1'}}
        self.run = {'run_id': 'a' * 32, 'candidate': 'c', 'obligations': ['one'],
                    'obligation_targets': {'one': {'identity': {'id': 'a'}, 'expected_values': {'v': 1}}},
                    'events': [{'kind': 'context', 'candidate': 'c'},
                               {'kind': 'dispatch', 'id': 'd', 'cause': 'one', 'candidate': 'c',
                                'effects': ['read'], 'target': {'id': 'a'},
                                'qa_attempt_id': 'wb-read-' + '1' * 32},
                               {'kind': 'result', 'action_id': 'd', 'outcome': 'observed', 'evidence_refs': ['evidence.json']} ]}
        self.summary = {'assessment': {'findings': [{'id': 'QA-1', 'status': 'PASS', 'evidence_ids': ['e']}]},
                        'evidence': [{'id': 'e', 'artifact_ref': 'evidence.json', 'sha256': hashlib.sha256(b'{}').hexdigest()}]}
        patcher = mock.patch.object(state, '_qa_evidence_origin', create=True,
                                    return_value=(self.file.resolve(), self.attempt('d')))
        self.origin = patcher.start()
        self.addCleanup(patcher.stop)

    def attempt(self, action_id, run_id=None):
        if run_id is not None:
            return 'wb-read-' + '3' * 32
        return 'wb-read-' + ({'d': '1', 'd2': '2'}.get(action_id, '4') * 32)

    def check(self):
        state._target_qa_freshness(self.root, self.run, self.binding, self.summary)

    def test_matching_evidence_and_relative_absolute_paths(self):
        self.run['events'][-1]['evidence_refs'] = [str(self.file)]
        self.check()

    def test_qa_artifact_ref_is_resolved_against_its_task_root(self):
        nested = self.root / 'task' / 'evidence.json'
        nested.parent.mkdir()
        nested.write_text('{}')
        self.origin.return_value = (nested.resolve(), self.attempt('d'))
        self.run['events'][-1]['evidence_refs'] = ['task/evidence.json']
        self.check()

    def test_later_absence_or_failed_read_invalidates_pass(self):
        self.run['events'] += [{'kind': 'dispatch', 'id': 'd2', 'cause': 'one', 'effects': ['read'],
                                'target': {'id': 'a'}},
                               {'kind': 'result', 'action_id': 'd2', 'outcome': 'observed', 'evidence_refs': ['absent.json']}]
        with self.assertRaises(ValueError): self.check()
        self.run['events'][-1]['outcome'] = 'failed'
        with self.assertRaises(ValueError): self.check()

    def test_later_dispatch_wins_even_when_older_success_arrives_last(self):
        first_result = self.run['events'].pop()
        self.run['events'] += [{'kind': 'dispatch', 'id': 'd2', 'cause': 'one', 'effects': ['read'],
                                'target': {'id': 'a'}},
                               {'kind': 'result', 'action_id': 'd2', 'outcome': 'failed', 'evidence_refs': []},
                               first_result]
        with self.assertRaises(ValueError): self.check()
        self.run['events'][-2]['outcome'] = 'inconclusive'
        with self.assertRaises(ValueError): self.check()
        self.run['events'][-3]['effects'] = []
        with self.assertRaises(ValueError): self.check()
        del self.run['events'][-2]
        with self.assertRaises(ValueError): self.check()

    def test_qa_attempt_must_belong_to_latest_read_and_current_run(self):
        self.origin.return_value = (self.file.resolve(), self.attempt('d', 'b' * 32))
        with self.assertRaises(ValueError): self.check()
        self.origin.return_value = (self.file.resolve(), self.attempt('other'))
        with self.assertRaises(ValueError): self.check()
        self.origin.return_value = None
        with self.assertRaises(ValueError): self.check()

    def test_legacy_dispatch_without_issued_attempt_needs_a_fresh_read(self):
        self.run['events'][1].pop('qa_attempt_id')
        with self.assertRaises(ValueError): self.check()

    def test_newer_matching_read_requires_its_own_qa_attempt(self):
        self.run['events'] += [{'kind': 'dispatch', 'id': 'd2', 'cause': 'one', 'effects': ['read'],
                                'target': {'id': 'a'}, 'qa_attempt_id': self.attempt('d2')},
                               {'kind': 'result', 'action_id': 'd2', 'outcome': 'observed',
                                'evidence_refs': ['evidence.json']}]
        with self.assertRaises(ValueError): self.check()
        self.origin.return_value = (self.file.resolve(), self.attempt('d2'))
        self.check()

    def test_wrong_or_missing_target_for_same_obligation_blocks_older_pass(self):
        read = {'kind': 'dispatch', 'id': 'sibling', 'cause': 'one', 'effects': ['read'],
                'target': {'id': 'sibling'}}
        self.run['events'] += [read, {'kind': 'result', 'action_id': 'sibling', 'outcome': 'observed',
                                     'evidence_refs': ['evidence.json']}]
        with self.assertRaisesRegex(ValueError, 'original resource'): self.check()
        read.pop('target')
        with self.assertRaisesRegex(ValueError, 'original resource'): self.check()

    def test_unrelated_comparison_read_does_not_replace_scoped_read(self):
        self.run['events'] += [{'kind': 'dispatch', 'id': 'sibling', 'cause': 'compare another resource',
                                'effects': ['read'], 'target': {'id': 'sibling'}},
                               {'kind': 'result', 'action_id': 'sibling', 'outcome': 'failed', 'evidence_refs': []}]
        self.check()

    def test_sibling_dispatch_cannot_reuse_a_passing_artifact(self):
        self.run['events'][1]['target'] = {'id': 'sibling'}
        with self.assertRaisesRegex(ValueError, 'original resource'):
            self.check()

    def test_candidate_epoch_and_escape(self):
        self.run['events'].append({'kind': 'context', 'candidate': 'other'})
        self.run['events'].append({'kind': 'context', 'candidate': 'c'})
        with self.assertRaises(ValueError): self.check()
        self.run['events'] = self.run['events'][:3]
        self.summary['evidence'][0]['artifact_ref'] = '../evidence.json'
        self.origin.return_value = None
        with self.assertRaises(ValueError): self.check()

    def test_missing_stamp_and_changed_hash(self):
        self.binding.pop('target_bindings')
        with self.assertRaises(ValueError): self.check()
        self.binding['target_bindings'] = {'one': 'QA-1'}
        self.file.write_text('{"changed": true}')
        with self.assertRaises(ValueError): self.check()

    def test_mixed_refs_and_symlink_escape_are_rejected(self):
        other = self.root / 'other.json'
        other.write_text('{"absent": true}')
        self.run['events'][-1]['evidence_refs'].append(str(other))
        with self.assertRaises(ValueError): self.check()
        outside = Path(self.tmp.name) / 'outside-freshness.json'
        outside.write_text('{}')
        (self.root / 'link.json').symlink_to(outside)
        self.run['events'][-1]['evidence_refs'] = ['link.json']
        self.summary['evidence'][0]['artifact_ref'] = 'link.json'
        with self.assertRaises(ValueError): self.check()

    def test_journal_refs_must_not_hide_noncanonical_paths(self):
        for ref in ('./evidence.json', 'missing/../evidence.json', 'evidence.json//'):
            with self.subTest(ref=ref):
                self.run['events'][-1]['evidence_refs'] = [ref]
                with self.assertRaises(ValueError): self.check()

    def test_outside_symlink_cannot_alias_approved_artifact(self):
        alias = Path(self.tmp.name) / 'outside-link.json'
        alias.symlink_to(self.file)
        self.run['events'][-1]['evidence_refs'] = [str(alias)]
        with self.assertRaises(ValueError): self.check()


class TargetReadHandoffTest(unittest.TestCase):
    def journal_fixture(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        patcher = mock.patch.object(journal.tempfile, 'gettempdir', return_value=temporary.name)
        patcher.start()
        self.addCleanup(patcher.stop)
        root = Path(temporary.name) / 'checkout'
        root.mkdir()
        declaration = {'identity': {'id': 'a'}, 'expected_values': {'v': 1}}
        run = journal.create(root=root, request='Read A', intent='investigate', effects=['read'],
                             obligations=['one'], evidence_refs=[], obligation_targets={'one': declaration})
        action = {'id': 'd', 'action': 'verify', 'cause': 'one', 'producer': 'reader',
                  'effects': ['read'], 'target': {'id': 'a'}, 'candidate': 'c'}
        return Path(temporary.name), root, run, action, declaration

    def test_checkpoint_captured_dispatch_retries_with_same_issued_id(self):
        directory, root, run, action, _ = self.journal_fixture()
        run, first = journal.append(root, run['run_id'], 'dispatch', action, run['sequence'], return_handoff=True)
        self.assertEqual(journal.event(root, run['run_id'], 'd').get('qa_attempt_id'), first['qa_attempt_id'])
        checkpoint = directory / 'after.json'
        journal.checkpoint(root, run['run_id'], checkpoint, run['sequence'])
        shutil.rmtree(journal.run_path(run['run_id'], root.resolve()))
        restored = journal.restore(root, run['run_id'], checkpoint, request='Read A', effects=['read'])
        _, retry = journal.append(root, run['run_id'], 'dispatch', action, restored['sequence'], return_handoff=True)
        self.assertEqual(retry['qa_attempt_id'], first['qa_attempt_id'])

    def test_checkpoint_before_dispatch_reissues_attempt_for_reused_action_id(self):
        directory, root, run, action, _ = self.journal_fixture()
        checkpoint = directory / 'before.json'
        journal.checkpoint(root, run['run_id'], checkpoint, run['sequence'])
        _, first = journal.append(root, run['run_id'], 'dispatch', action, run['sequence'], return_handoff=True)
        shutil.rmtree(journal.run_path(run['run_id'], root.resolve()))
        restored = journal.restore(root, run['run_id'], checkpoint, request='Read A', effects=['read'])
        restored, retry = journal.append(root, run['run_id'], 'dispatch', action, restored['sequence'], return_handoff=True)
        self.assertNotEqual(retry['qa_attempt_id'], first['qa_attempt_id'])
        artifact = root / 'evidence.json'
        artifact.write_text('{}')
        result = {'id': 'result', 'action_id': 'd', 'producer': 'reader', 'outcome': 'observed',
                  'summary': 'Observed A.', 'evidence_refs': ['evidence.json'], 'resolves': ['one']}
        restored = journal.append(root, run['run_id'], 'result', result, restored['sequence'])
        summary = {'assessment': {'findings': [{'id': 'QA-1', 'status': 'PASS', 'evidence_ids': ['e']}]},
                   'evidence': [{'id': 'e', 'artifact_ref': 'evidence.json', 'sha256': hashlib.sha256(b'{}').hexdigest()}]}
        with mock.patch.object(state, '_qa_evidence_origin', return_value=(artifact.resolve(), first['qa_attempt_id'])) as origin:
            with self.assertRaises(ValueError):
                state._target_qa_freshness(root, restored, {'target_bindings': {'one': 'QA-1'}}, summary)
            origin.return_value = (artifact.resolve(), retry['qa_attempt_id'])
            state._target_qa_freshness(root, restored, {'target_bindings': {'one': 'QA-1'}}, summary)

    def test_recovered_run_reissues_attempt_for_reused_action_id(self):
        _, root, run, action, declaration = self.journal_fixture()
        _, first = journal.append(root, run['run_id'], 'dispatch', action, run['sequence'], return_handoff=True)
        shutil.rmtree(journal.run_path(run['run_id'], root.resolve()))
        recovered = journal.create(root=root, run_id=run['run_id'], request='Read A', intent='investigate',
                                   effects=['read'], obligations=['one'], evidence_refs=[],
                                   obligation_targets={'one': declaration}, recovered=[{'attempt_key': 'durable'}])
        _, retry = journal.append(root, run['run_id'], 'dispatch', action, recovered['sequence'], return_handoff=True)
        self.assertNotEqual(retry['qa_attempt_id'], first['qa_attempt_id'])

    def test_caller_cannot_supply_qa_attempt_id(self):
        _, root, run, action, _ = self.journal_fixture()
        action['qa_attempt_id'] = 'wb-read-' + '0' * 32
        with self.assertRaisesRegex(ValueError, 'Unknown dispatch fields'):
            journal.append(root, run['run_id'], 'dispatch', action, run['sequence'], return_handoff=True)

    def test_scoped_read_attempt_is_immutable_distinct_and_bounded(self):
        with tempfile.TemporaryDirectory() as directory, mock.patch.object(journal.tempfile, 'gettempdir', return_value=directory):
            root = Path(directory) / 'checkout'
            root.mkdir()
            declaration = {'identity': {'id': 'a'}, 'expected_values': {'v': 1}}
            run = journal.create(root=root, request='Read A', intent='investigate', effects=['read'],
                                 obligations=['one'], evidence_refs=[], obligation_targets={'one': declaration})
            action = {'id': 'd', 'action': 'verify', 'cause': 'one', 'producer': 'reader',
                      'effects': ['read'], 'target': {'id': 'a'}}
            _, handoff = journal.append(root, run['run_id'], 'dispatch', action, run['sequence'], return_handoff=True)
            self.assertIn('qa_attempt_id', handoff)
            expected = handoff['qa_attempt_id']
            self.assertRegex(expected, r'^wb-read-[0-9a-f]{32}$')
            _, retry = journal.append(root, run['run_id'], 'dispatch', action, run['sequence'], return_handoff=True)
            self.assertEqual(retry['qa_attempt_id'], expected)
            self.assertLessEqual(len(journal.canonical(handoff).encode()), journal.MAX_BYTES)
            run2 = journal.create(root=root, request='Read A', intent='investigate', effects=['read'],
                                  obligations=['one'], evidence_refs=[], obligation_targets={'one': declaration})
            _, other = journal.append(root, run2['run_id'], 'dispatch', action, run2['sequence'], return_handoff=True)
            self.assertNotEqual(other['qa_attempt_id'], expected)

    def test_untargeted_or_unrelated_actions_get_no_attempt_id(self):
        with tempfile.TemporaryDirectory() as directory, mock.patch.object(journal.tempfile, 'gettempdir', return_value=directory):
            root = Path(directory) / 'checkout'
            root.mkdir()
            declaration = {'identity': {'id': 'a'}, 'expected_values': {'v': 1}}
            run = journal.create(root=root, request='Read A', intent='investigate', effects=['read'],
                                 obligations=['one'], evidence_refs=[], obligation_targets={'one': declaration})
            for i, changes in enumerate(({'cause': 'other'}, {'target': {'id': 'b'}})):
                action = {'id': f'd{i}', 'action': 'verify', 'cause': 'one', 'producer': 'reader',
                          'effects': ['read'], 'target': {'id': 'a'}}
                action.update(changes)
                run, handoff = journal.append(root, run['run_id'], 'dispatch', action, run['sequence'], return_handoff=True)
                self.assertNotIn('qa_attempt_id', handoff)

    def test_scoped_read_with_no_effects_gets_an_attempt_id(self):
        with tempfile.TemporaryDirectory() as directory, mock.patch.object(journal.tempfile, 'gettempdir', return_value=directory):
            root = Path(directory) / 'checkout'
            root.mkdir()
            declaration = {'identity': {'id': 'a'}, 'expected_values': {'v': 1}}
            run = journal.create(root=root, request='Read A', intent='investigate', effects=[],
                                 obligations=['one'], evidence_refs=[], obligation_targets={'one': declaration})
            action = {'id': 'd', 'action': 'verify', 'cause': 'one', 'producer': 'reader',
                      'effects': [], 'target': {'id': 'a'}}
            _, handoff = journal.append(root, run['run_id'], 'dispatch', action, run['sequence'], return_handoff=True)
            self.assertRegex(handoff.get('qa_attempt_id', ''), r'^wb-read-[0-9a-f]{32}$')
            self.assertEqual(journal.event(root, run['run_id'], 'd').get('qa_attempt_id'), handoff['qa_attempt_id'])

if __name__ == '__main__':
    unittest.main()
