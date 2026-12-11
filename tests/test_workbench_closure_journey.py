"""Verify closure and distributed-surface discovery in disposable projects."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

import test_workbench_closure as closure


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('qa_closure_journey', ROOT / 'skills/qa-scope/contract.py')
QA = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(QA)


class GitSurfaceJourney(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='tracked-guidance-')
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.git_env = dict(os.environ, GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull,
                            GIT_OPTIONAL_LOCKS='0')
        subprocess.run(['git', 'init', '-q', str(self.root)], check=True, capture_output=True, env=self.git_env)
        for path, value in {'.gitignore': 'docs/ignored.md\n', 'README.md': 'Introduction.\n',
                            'docs/guide.md': 'Current instructions.\n',
                            'feature/AGENTS.md': 'Last tracked agent instruction.\n'}.items():
            file = self.root / path
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(value, encoding='utf-8')
        subprocess.run(['git', '-C', str(self.root), 'add', '--', '.gitignore', 'README.md',
                        'docs/guide.md', 'feature/AGENTS.md'], check=True, capture_output=True, env=self.git_env)
        (self.root / 'feature/AGENTS.md').unlink()
        self.review = dict(candidate='candidate', scope_revision='scope', qa_revision='qa',
                           surfaces=[self.surface('README.md'), self.surface('docs/guide.md'),
                                     self.surface('feature/AGENTS.md', removed=True)],
                           example_checks=dict(applicable=False, reason='No command changed.'))
        self.document = dict(tasks=[dict(id='T1', kind='implementation')], evidence=[])

    def surface(self, path, removed=False):
        return dict(path=path, owner='orchestrator' if path.endswith('AGENTS.md') else 'project-memory',
                    status='updated' if removed else 'already_accurate', reason='Reviewed against the change.',
                    evidence=['src/example.py:1'],
                    content_sha256=None if removed else hashlib.sha256((self.root / path).read_bytes()).hexdigest())

    def issue(self):
        return QA.documentation_issue(self.root, self.document, {'documentation_review': self.review},
                                      'scope', 'qa', 'candidate')

    def test_ignored_guidance_is_not_distributed(self):
        (self.root / 'docs/ignored.md').write_text('Local note, not distributed.\n', encoding='utf-8')
        self.assertIsNone(self.issue())
        print(json.dumps({'case': 'ignored-guidance', 'issue': None}))

    def test_last_removed_agent_instruction_still_needs_disposition(self):
        self.review['surfaces'].pop()
        issue = self.issue()
        self.assertIsNotNone(issue)
        self.assertIn('feature/AGENTS.md', issue)
        self.review['surfaces'].append(self.surface('feature/AGENTS.md', removed=True))
        self.assertIsNone(self.issue())
        print(json.dumps({'case': 'removed-agent-instruction', 'missing_issue': issue, 'resolved': True}))

    def test_new_delivery_guidance_requires_explicit_declaration(self):
        (self.root / 'docs/new.md').write_text('New delivery guidance.\n', encoding='utf-8')
        self.assertIsNone(self.issue())
        self.review['new_paths'] = ['docs/new.md']
        self.assertIn('docs/new.md', self.issue())
        self.review['surfaces'].append(self.surface('docs/new.md'))
        self.assertIsNone(self.issue())
        print(json.dumps({'case': 'new-delivery-guidance', 'declared_path': 'docs/new.md'}))


class FinalCandidateJourney(unittest.TestCase):
    def test_old_assessment_cannot_close_after_documentation_edit(self):
        fixture = closure.PlannedClosure('runTest')
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        guide = fixture.root / 'docs/adr/guides/nested.md'
        guide.write_text('Run: python app.py --old-flag\n', encoding='utf-8')
        fixture.record_example()
        old_candidate = fixture.candidate
        fixture.assess()
        missing = fixture.summary()['status']
        fixture.assess(fixture.review())
        obsolete = fixture.summary()['status']
        self.assertEqual((missing, obsolete), ('INCONCLUSIVE', 'INCONCLUSIVE'))
        guide.write_text('Run: python app.py --new-flag\n', encoding='utf-8')
        stale = fixture.summary()['status']
        self.assertEqual(stale, 'INCONCLUSIVE')
        fixture.record_example()
        new_candidate = fixture.candidate
        self.assertNotEqual(old_candidate, new_candidate)
        fixture.assess(fixture.review())
        final = fixture.summary()['status']
        self.assertEqual(final, 'PASS')
        print(json.dumps({'case': 'final-candidate', 'old_candidate': old_candidate,
                          'new_candidate': new_candidate, 'missing_review': missing,
                          'obsolete_example': obsolete, 'stale_assessment': stale,
                          'final_status': final, 'example_output': 'accepted'}))

    def test_distributed_readme_example_runs_from_disposable_copy(self):
        with tempfile.TemporaryDirectory(prefix='shipped-example-') as temp:
            target = Path(temp)
            shutil.copyfile(ROOT / 'README.md', target / 'README.md')
            for skill in ('qa-scope', 'execute-scope'):
                shutil.copytree(ROOT / 'skills' / skill, target / 'skills' / skill,
                                ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
            readme = (target / 'README.md').read_text(encoding='utf-8')
            self.assertIn("-p 'test_candidate_evidence.py' -k test_exported_evidence_survives_relocation -v", readme)
            command = ['python3', '-m', 'unittest', 'discover', '-s', 'skills/qa-scope/tests',
                       '-p', 'test_candidate_evidence.py', '-k', 'test_exported_evidence_survives_relocation', '-v']
            result = subprocess.run(command, cwd=target, text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('OK', result.stderr)
            print(json.dumps({'case': 'shipped-readme-example', 'command': ' '.join(command),
                              'exit_code': result.returncode, 'output': result.stderr.strip(),
                              'fixture': 'disposable copy of the required distributed files'}))


if __name__ == '__main__':
    unittest.main()
