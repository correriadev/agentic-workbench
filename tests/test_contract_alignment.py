"""Standalone skills must judge the same task contract identically."""
import ast
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
SHARED = ('validate_blueprint', 'task_state', 'task_definition', 'validate_tasks',
          'validate_task_contract', 'validate_runtime_artifacts', 'scoped_acceptance_ids')


def functions(skill):
    tree = ast.parse((ROOT / 'skills' / skill / 'contract.py').read_text(encoding='utf-8'))
    return {node.name: ast.dump(node, include_attributes=False)
            for node in tree.body if isinstance(node, ast.FunctionDef)}


class StandaloneContractAlignment(unittest.TestCase):
    def test_qa_and_executor_keep_common_validation_in_sync(self):
        qa, execute = functions('qa-scope'), functions('execute-scope')
        for name in SHARED:
            with self.subTest(validator=name):
                self.assertIn(name, qa)
                self.assertIn(name, execute)
                self.assertEqual(qa[name], execute[name], f'Reconcile the shared {name} contract')


if __name__ == '__main__':
    unittest.main()
