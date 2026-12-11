"""Original target declarations survive run memory and constrain QA binding."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from skills.workbench import cli, run_memory, state


class OriginalTargets(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / 'checkout'
        self.root.mkdir()
        self.declaration = {'identity': {'resource': 'staging-a'},
                            'expected_values': {'rows': [['app:feature', 'on']]}}

    def test_checkpoint_restore_preserves_declaration_and_rejects_bad_keys(self):
        with mock.patch.object(run_memory.tempfile, 'gettempdir', return_value=self.temp.name):
            with self.assertRaises(ValueError):
                run_memory.create(root=self.root, request='Configure A', intent='implement', effects=[],
                                  obligations=['a'], evidence_refs=[], obligation_targets={'wrong': self.declaration})
            run = run_memory.create(root=self.root, request='Configure A', intent='implement', effects=[],
                                    obligations=['a'], evidence_refs=[], obligation_targets={'a': self.declaration})
            path = str(Path(self.temp.name) / 'checkpoint.json')
            run_memory.checkpoint(self.root, run['run_id'], path, run['sequence'])
            import shutil
            shutil.rmtree(run_memory.run_path(run['run_id'], self.root))
            restored = run_memory.restore(self.root, run['run_id'], path, request='Configure A', effects=[])
            self.assertEqual(restored['obligation_targets'], {'a': self.declaration})

    def test_binding_requires_declared_matching_target_and_unique_qa(self):
        folder = self.root / 'docs/specs/change'
        folder.mkdir(parents=True)
        qa = {'id': 'q1', 'blocking': True, 'target': dict(self.declaration, provenance='request')}
        contract = {'change_id': 'change', 'obligations': [qa]}
        (folder / 'qa.json').write_text(json.dumps({'contract': contract}))
        current = {'run_id': 'a', 'candidate': None, 'obligations': ['a'],
                   'obligation_targets': {'a': self.declaration}}
        payload = {'change_id': 'change', 'candidate': 'candidate', 'qa_cli': '/qa', 'bindings': {'a': ['q1']}}
        spec = mock.Mock()
        spec.loader.exec_module.return_value = None
        with mock.patch.object(cli, 'trusted_qa', return_value='/qa'), \
             mock.patch.object(importlib.util, 'spec_from_file_location', return_value=spec), \
             mock.patch.object(importlib.util, 'module_from_spec', return_value=state), \
             mock.patch.object(state, '_qa_verification'):
            result = cli.bind_contract(self.root, current, payload)
            self.assertEqual(result['target_bindings'], {'a': 'q1'})
            for declaration in ({}, {'a': {'identity': {'resource': 'staging-b'},
                                               'expected_values': self.declaration['expected_values']}},
                                {'a': {'identity': self.declaration['identity'], 'expected_values': {'rows': []}}}):
                with self.assertRaises(ValueError):
                    cli.bind_contract(self.root, dict(current, obligation_targets=declaration), payload)
            qa['target']['expected_values'] = {'enabled': True}
            (folder / 'qa.json').write_text(json.dumps({'contract': contract}))
            numeric_target = dict(self.declaration, expected_values={'enabled': 1})
            with self.assertRaisesRegex(ValueError, 'does not match'):
                cli.bind_contract(self.root, dict(current, obligation_targets={'a': numeric_target}), payload)
            qa['target']['expected_values'] = self.declaration['expected_values']
            second = dict(qa, id='q2')
            contract['obligations'].append(second)
            (folder / 'qa.json').write_text(json.dumps({'contract': contract}))
            sibling = {'identity': {'resource': 'staging-b'}, 'expected_values': self.declaration['expected_values']}
            two = dict(current, obligations=['a', 'b'], obligation_targets={'a': self.declaration, 'b': sibling})
            with self.assertRaises(ValueError):
                cli.bind_contract(self.root, two, dict(payload, bindings={'a': ['q1'], 'b': ['q2']}))
            with self.assertRaises(ValueError):
                cli.bind_contract(self.root, two, dict(payload, bindings={'a': ['q1'], 'b': ['q1']}))
            qa.pop('target')
            (folder / 'qa.json').write_text(json.dumps({'contract': contract}))
            with self.assertRaises(ValueError):
                cli.bind_contract(self.root, current, payload)
            self.assertEqual(cli.bind_contract(self.root, dict(current, obligation_targets={}), payload)['target_bindings'], {})


if __name__ == '__main__':
    unittest.main()
