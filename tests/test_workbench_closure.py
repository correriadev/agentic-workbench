"""Exercise planned QA closure through the real scope and QA CLIs."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
NEW = ROOT / 'skills/new-scope/contract.py'
EXEC = ROOT / 'skills/execute-scope/contract.py'
QA = ROOT / 'skills/qa-scope/contract.py'


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=True,
                                     separators=(',', ':')).encode()).hexdigest()


def node(key, kind, content, state='planned', origin='inference', **details):
    return dict(id=key, kind=kind, title=key, content=content, state=state, origin=origin, details=details)


class PlannedClosure(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='closure-fixture-')
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.folder = self.root / 'docs/specs/closure'
        files = {'README.md': 'Quick start.\n',
                 'docs/adr/guides/nested.md': 'Run: python app.py --new-flag\n',
                 'feature/CLAUDE.md': 'Keep provider instructions.\n',
                 'tests/runner.py': 'pass\n',
                 'app.py': 'import sys\nprint("accepted" if "--new-flag" in sys.argv else "missing")\n'}
        for relative, content in files.items():
            file = self.root / relative
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(content, encoding='utf-8')
        self.surface_paths = ['README.md', 'docs/adr/guides/nested.md', 'feature/CLAUDE.md']
        self.call(NEW, 'init')
        self.check = dict(id='command', command='python app.py --new-flag', files=['app.py'], qa_ids=['QA-1'])
        graph = dict(request_id='initial', reason='Model a planned implementation and its command.',
            nodes=[node('I1', 'intent', 'Run the documented command.', 'confirmed', 'human'),
                   node('A1', 'acceptance', 'The command succeeds.'),
                   node('B1', 'behavior', 'Return the result.'),
                   node('R1', 'risk', 'The command fails.', 'applicable', 'catalog'),
                   node('O1', 'verification_obligation', 'Verify result.', observables=['result'], artifacts=['output']),
                   node('T1', 'task', 'Implement the command.', qa_ids=['QA-1'], evidence_checks=[self.check]),
                   node('S1', 'test_scenario', 'Verify the result.'),
                   node('AS1', 'assertion', 'The result is accepted.', observables=['result'])],
            sources=[dict(id='SRC1', project_root=str(self.root), path='tests/runner.py',
                          sha256=hashlib.sha256((self.root / 'tests/runner.py').read_bytes()).hexdigest())],
            edges=[dict(src=a, relation=b, dst=c, rationale='Verify behavior.') for a, b, c in [
                ('A1', 'requires', 'B1'), ('B1', 'verified_by', 'S1'), ('T1', 'implements', 'A1'), ('T1', 'requires', 'O1'),
                ('T1', 'verified_by', 'S1'), ('R1', 'requires', 'O1'), ('O1', 'verified_by', 'S1'),
                ('S1', 'has_assertion', 'AS1')]],
            task_details=[dict(task_id='T1', project_root=str(self.root), kind='implementation',
                               unit_command='python tests/runner.py', runner_source='SRC1',
                               red='The result is missing.', green='The result is accepted.')],
            task_files=[dict(task_id='T1', path='tests/runner.py', origin='existing', role='unit'),
                        dict(task_id='T1', path='app.py', origin='existing', role='production')],
            verification_cases=[dict(scenario_id='S1', level='unit', conditions='The input exists.',
                                     steps='Run the command.', expected='The result is accepted.',
                                     command='python tests/runner.py')])
        self.call(NEW, 'apply', '--expect', '0', payload=graph)
        self.call(NEW, 'render-scope')
        self.scope = hashlib.sha256((self.folder / 'SCOPE.md').read_bytes()).hexdigest()
        obligation = dict(id='QA-1', acceptance_ids=['A1'], risk_ids=['R1'], blocking=True,
                          status='ready', pending_reason=None, failure_to_detect='Wrong command output.',
                          preconditions=['An isolated fixture.'], stimulus='Run the command.', observables=['result'],
                          assertions=['Output is accepted.'], environment='fixture', artifacts=['stdout'],
                          source_refs=['app.py'])
        contract = dict(change_id='closure', scope_revision=self.scope,
                        risk_coverage=[dict(risk_id='R1', obligation_ids=['QA-1'])], obligations=[obligation])
        self.write(QA, 'qa-plan', contract, 'qa.json')
        self.plan = self.call(NEW, 'export-execute-scope')
        self.assertFalse(self.plan['blocked_tasks'], self.plan['blocked_tasks'])
        self.revision = self.plan['qa_revision']
        self.write(EXEC, 'plan', self.plan, 'tasks.json')
        self.plan['tasks'][0]['status'] = 'in_progress'
        self.write(EXEC, 'build', self.plan, 'tasks.json')
        self.plan['tasks'][0]['phase'] = 'green_pending'
        self.write(EXEC, 'build', self.plan, 'tasks.json')
        self.plan['tasks'][0].update(status='completed', phase='completed')
        self.write(EXEC, 'build', self.plan, 'tasks.json')
        self.assessment_number = 0
        self.record_example()

    def call(self, cli, operation, *args, payload=None, expected=0):
        result = subprocess.run([sys.executable, '-B', str(cli), str(self.folder), operation, *args],
                                input=json.dumps(payload) if payload is not None else None,
                                text=True, capture_output=True)
        self.assertEqual(result.returncode, expected, result.stderr or result.stdout)
        return json.loads(result.stdout) if result.stdout else result.stderr

    def write(self, cli, operation, payload, filename):
        dest = self.folder / filename
        before = hashlib.sha256(dest.read_bytes()).hexdigest() if dest.exists() else 'absent'
        return self.call(cli, operation, '--expect', before, payload=payload)

    def record_example(self):
        self.candidate = self.call(QA, 'candidate', '--project-root', str(self.root))['candidate']
        sequence = len(self.plan['evidence']) // 2 + 1
        self.result_id = f'result-{sequence}'
        definition = dict(cwd=str(self.root), check=self.check)
        start = dict(event='started', id=f'start-{sequence}', task_id='T1', check_id='command',
                     definition=definition, definition_digest=digest(definition), qa_revision=self.revision,
                     candidate=self.candidate, environment='fixture')
        self.plan['evidence'].append(start)
        self.write(EXEC, 'build', self.plan, 'tasks.json')
        output = subprocess.run([sys.executable, 'app.py', '--new-flag'], cwd=self.root, text=True, capture_output=True)
        self.assertEqual(output.returncode, 0, output.stderr)
        artifact = self.folder / f'observation-{sequence}.json'
        artifact.write_text(json.dumps({'output': output.stdout}), encoding='utf-8')
        self.plan['evidence'].append(dict(event='result', id=self.result_id, attempt_id=start['id'], status='observed',
            candidate_after=self.candidate, environment_after='fixture', artifact_ref=artifact.relative_to(self.root).as_posix(),
            observed_values={'result': output.stdout.strip()}, exit_code=output.returncode,
            assertions=['Output is accepted.'], test_refs=['app.py']))
        self.write(EXEC, 'build', self.plan, 'tasks.json')

    def review(self):
        surfaces = []
        for path in self.surface_paths:
            owner = 'orchestrator' if path.endswith(('AGENTS.md', 'CLAUDE.md')) else 'project-memory'
            surfaces.append(dict(path=path, owner=owner, status='already_accurate', reason='Checked against the command.',
                                 evidence=['app.py:2'], content_sha256=hashlib.sha256((self.root / path).read_bytes()).hexdigest()))
        return dict(candidate=self.candidate, scope_revision=self.scope, qa_revision=self.revision,
                    surfaces=surfaces, example_checks=dict(applicable=True, examples=[
                        dict(path='docs/adr/guides/nested.md', command=self.check['command'], evidence_id=self.result_id)]))

    def assess(self, review=None):
        self.assessment_number += 1
        assessment = dict(id=f'assessment-{self.assessment_number}', candidate=self.candidate,
                          scope_revision=self.scope, qa_revision=self.revision, status='PASS',
                          findings=[dict(id='QA-1', status='PASS', rationale='The command ran.', evidence_ids=[self.result_id])])
        if review is not None:
            assessment['documentation_review'] = review
        self.write(QA, 'qa-check', assessment, 'qa.json')

    def summary(self):
        return self.call(QA, 'summary', '--project-root', str(self.root), '--environment-json',
                         json.dumps({'T1/command': 'fixture'}))

    def test_missing_or_unresolved_documentation_blocks_closure(self):
        self.assess()
        self.assertEqual(self.summary()['status'], 'INCONCLUSIVE')
        review = self.review()
        review['surfaces'][1]['status'] = 'unresolved'
        self.assess(review)
        self.assertEqual(self.summary()['status'], 'INCONCLUSIVE')
        review = self.review()
        review['surfaces'] = review['surfaces'][:1]
        self.assess(review)
        self.assertEqual(self.summary()['status'], 'INCONCLUSIVE')

    def test_only_current_candidate_with_observed_example_closes(self):
        review = self.review()
        review['example_checks']['examples'][0]['command'] = 'python app.py --old-flag'
        self.assess(review)
        self.assertEqual(self.summary()['status'], 'INCONCLUSIVE')
        self.assess(self.review())
        self.assertEqual(self.summary()['status'], 'PASS')
        guide = self.root / 'docs/adr/guides/nested.md'
        guide.write_text(guide.read_text(encoding='utf-8') + 'Additional guidance.\n', encoding='utf-8')
        self.assertEqual(self.summary()['status'], 'INCONCLUSIVE')
        self.record_example()
        self.assess(self.review())
        self.assertEqual(self.summary()['status'], 'PASS')


if __name__ == '__main__':
    unittest.main()
