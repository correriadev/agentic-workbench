#!/usr/bin/env python3
"""Route a bounded workbench request without performing external effects."""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
import uuid


IGNORED = {'.git', '.workbench', '.project-mapper', '.project-agent', 'node_modules',
           '__pycache__', '.pytest_cache', '.venv', 'venv'}
READ_EFFECTS = {'read', 'inspect'}
ACTIVE_RUN = None


def _texts(value, label):
    if (not isinstance(value, (list, tuple)) or len(value) > 25
            or any(not isinstance(item, str) or not item.strip() or len(item) > 300 for item in value)):
        raise ValueError(f'{label} must contain at most 25 nonempty short strings')
    return list(value)


def _files(root):
    for current, dirs, files in os.walk(root, followlinks=False):
        current = Path(current)
        dirs[:] = sorted(name for name in dirs if name not in IGNORED and not name.startswith('.')
                         and not (current / name).is_symlink() and current / name != root / 'docs/specs')
        for name in sorted(files):
            path = current / name
            if path.is_file() and not path.is_symlink():
                yield path, path.relative_to(root).as_posix()


def _guidance(root):
    documents, code, tests = [], [], []
    for file, relative in _files(root):
        parts = Path(relative).parts
        if relative in ('README.md', 'docs/README.md', 'AGENTS.md', 'CLAUDE.md'):
            documents.append(relative)
        elif file.suffix in {'.py', '.js', '.ts', '.go', '.rs', '.java', '.c', '.cpp'}:
            if parts[0] in {'tests', 'test'} or file.name.startswith('test_'):
                tests.append(relative)
            elif parts[0] in {'src', 'lib', 'app', 'skills', 'scripts'} or len(parts) == 1:
                code.append(relative)
    code.sort(key=lambda path: (0 if path.startswith('skills/workbench/') else
                                1 if path.startswith(('src/', 'lib/', 'app/')) else
                                2 if path.startswith('scripts/') else 3, path))
    tests.sort(key=lambda path: (0 if path.startswith('tests/') else 1, path))
    commands = ([{'command': 'python -m unittest discover -s tests', 'status': 'suggested'}]
                if any(path.startswith('tests/') and path.endswith('.py') for path in tests) else [])
    return {'documents': documents[:20], 'code': code[:20], 'tests': tests[:20], 'commands': commands}


def _find(root, query):
    if not isinstance(query, str) or not query.strip() or len(query) > 300:
        raise ValueError('A short search query is required for a source investigation')
    matches = []
    for file, relative in _files(root):
        if file.suffix.lower() not in {'.py', '.md', '.js', '.ts', '.json', '.go', '.rs', '.java', '.c', '.h', '.cpp'}:
            continue
        try:
            if file.stat().st_size > 1_000_000:
                continue
            for number, line in enumerate(file.read_text(encoding='utf-8').splitlines(), 1):
                if query in line:
                    matches.append({'path': relative, 'line': number, 'excerpt': line.strip()[:250]})
                    if len(matches) == 20:
                        return matches
        except (OSError, UnicodeError):
            continue
    return matches


def _ready(tasks, priorities):
    if not isinstance(tasks, list) or any(not isinstance(task, dict) for task in tasks):
        raise ValueError('Tasks must be a list of task objects')
    by_id = {task.get('id'): task for task in tasks}
    if len(by_id) != len(tasks) or any(not isinstance(key, str) or not key for key in by_id):
        raise ValueError('Tasks need unique nonempty IDs')
    priorities = _texts(priorities or [], 'Priorities')
    if len(set(priorities)) != len(priorities) or set(priorities) - set(by_id):
        raise ValueError('Priorities must identify unique planned tasks')
    ready = []
    for task in tasks:
        deps = task.get('depends_on', [])
        if not isinstance(deps, list):
            raise ValueError('Task dependencies must be a list')
        ids = [item.get('task') if isinstance(item, dict) else item for item in deps]
        if any(not isinstance(key, str) for key in ids):
            raise ValueError('Task dependency IDs must be strings')
        if task.get('status') == 'pending' and all(
                key in by_id and by_id[key].get('status') == 'completed'
                and by_id[key].get('phase', 'completed') == 'completed' for key in ids):
            ready.append(task['id'])
    return next((key for key in priorities if key in ready), ready[0] if ready else None)


def _guard_legacy_plan(root, change_id):
    if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', change_id):
        return
    local = root / '.project-agent'
    if not local.exists() and not local.is_symlink():
        return
    import importlib.util
    spec = importlib.util.spec_from_file_location('workbench_local_state', Path(__file__).with_name('state.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    change = module.get_change(root, change_id)
    if change and change['owner'] == 'sqlite':
        raise ValueError('SQLite is authoritative for this change; legacy plan access is disabled')


def _changes(root, *, storage='legacy'):
    folder = root / 'docs/specs'
    if (root / 'docs').is_symlink() or folder.is_symlink():
        raise ValueError('Change plans cannot be reached through a symlink')
    if not folder.is_dir():
        return []
    active, pending = [], []
    for directory in sorted(folder.iterdir()):
        file = directory / 'tasks.json'
        if not directory.is_dir() or directory.is_symlink() or file.is_symlink():
            continue
        if storage == 'sqlite':
            if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', directory.name):
                continue
            import importlib.util
            spec = importlib.util.spec_from_file_location('workbench_local_state', Path(__file__).with_name('state.py'))
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            change = module.get_change(root, directory.name)
            if not change or change['owner'] != 'sqlite':
                continue
            data, _ = module.read_canonical(root, directory.name, 'tasks.json')
        else:
            if not file.is_file():
                continue
            _guard_legacy_plan(root, directory.name)
            data = json.loads(file.read_text(encoding='utf-8'))
        tasks = data.get('tasks', [])
        if not isinstance(tasks, list) or any(not isinstance(task, dict) for task in tasks):
            raise ValueError('Invalid task plan: ' + directory.name)
        if any(task.get('status') == 'in_progress' for task in tasks):
            active.append(directory.name)
        elif any(task.get('status') in {'pending', 'failed'} for task in tasks):
            pending.append(directory.name)
    return active or pending


def route(*, intent, root, request, effects, obligations, evidence_refs, query=None,
          target_kind='source', target=None, tasks=None, priorities=None, storage='legacy'):
    root = Path(root)
    if root.is_symlink() or not root.is_dir():
        raise ValueError('The project root must be an existing directory')
    root = root.resolve(strict=True)
    if not isinstance(request, str) or not request.strip():
        raise ValueError('The original request excerpt is required')
    effects = _texts(effects, 'Authorized effects')
    obligations = _texts(obligations, 'Obligations')
    evidence_refs = _texts(evidence_refs, 'Evidence references')
    if intent not in {'prepare', 'investigate', 'implement', 'resume'}:
        raise ValueError('Unknown workbench intent')
    if storage not in {'legacy', 'sqlite'}:
        raise ValueError('Unknown contract storage')
    if intent == 'investigate' and set(effects) - READ_EFFECTS:
        raise ValueError('This intent permits read-only effects')
    handoff = {'request_excerpt': request[:4000], 'request_truncated': len(request) > 4000,
               'target': str(root), 'authorized_effects': effects,
               'obligations': obligations, 'evidence_refs': evidence_refs}
    result = {'intent': intent, 'handoff': handoff, 'steps': []}
    if intent == 'prepare':
        result.update(status='guidance', guidance=_guidance(root),
                      steps=['inspect-project'] + (['project-mapper'] if 'write' in effects else []))
    elif intent == 'investigate':
        if target_kind == 'artifact':
            if not isinstance(target, str) or not Path(target).is_absolute():
                raise ValueError('Artifact investigation needs an exact absolute target')
            file = Path(target)
            if file.is_symlink() or not file.is_file():
                raise ValueError('Artifact target must be an existing regular file')
            handoff['target'] = str(file.resolve(strict=True))
            result.update(status='needs_more_evidence', steps=['inspect-artifact'], findings=[],
                          artifact_sha256=hashlib.sha256(file.read_bytes()).hexdigest())
        elif target_kind == 'source':
            findings = _find(root, query)
            result.update(status='findings' if findings else 'needs_more_evidence', findings=findings,
                          steps=['inspect-project'],
                          suggested_tool='project-mapper' if (root / '.project-mapper/graph.sqlite').is_file() else None)
        else:
            raise ValueError('Target kind must be source or artifact')
    elif intent == 'implement':
        selected = _ready(tasks, priorities) if tasks is not None else None
        result['selected_task'] = selected
        result['validation'] = ['qa-scope:check', 'review-scope']
        result['eligible_actions'] = [
            {'action': 'inspect', 'preconditions': ['Authorized read or inspection']},
            {'action': 'focused-tool-or-skill', 'preconditions': ['Effects match authorization']},
        ]
        if tasks is not None and selected is None:
            result.update(status='blocked', steps=[])
        elif 'write' not in effects:
            result.update(status='authorization_required', steps=[])
        else:
            result['eligible_actions'].append({'action': 'direct-work-or-delegation',
                                               'preconditions': ['Authorized write', 'Satisfied prerequisites']})
            result.update(status='handoff', steps=[])
    else:
        changes = _changes(root, storage=storage)
        if len(changes) == 1:
            result.update(status='resume', change_id=changes[0], steps=['inspect-plan'])
        elif changes:
            result.update(status='ambiguous', changes=changes)
        else:
            result.update(status='no_active_change', changes=[])
    return result


def state_action(root, action, payload):
    """Use this skill's local state adapter for explicitly requested checkpoints."""
    import importlib.util
    if not isinstance(payload, dict):
        raise ValueError('State action payload must be an object')
    values = dict(payload)
    change_id = values.pop('change_id', None)
    spec = importlib.util.spec_from_file_location('workbench_local_state', Path(__file__).with_name('state.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    if action == 'prepare-state':
        if change_id is not None or values:
            raise ValueError('Preparing local state takes no payload fields')
        return {key: str(value) for key, value in module.prepare(root, authorized=True).items()}
    if action == 'import-legacy':
        return module.import_legacy(root, change_id, **values)
    if action == 'inspect-change':
        if values:
            raise ValueError('Unknown inspection fields')
        return module.get_change(root, change_id)
    if action == 'activate-sqlite':
        return module.activate_sqlite(root, change_id, authorized=True, **values)
    if action == 'claim':
        task_id = values.pop('task_id', None)
        return module.claim_dispatch(root, change_id, task_id, **values)
    if action == 'inspect':
        attempt_key = values.pop('attempt_key', None)
        if values:
            raise ValueError('Unknown inspection fields')
        return module.get_dispatch(root, change_id, attempt_key)
    if action in {'record-effect', 'mark-uncertain', 'reconcile'}:
        attempt_key = values.pop('attempt_key', None)
        method = {'record-effect': module.record_effect, 'mark-uncertain': module.mark_uncertain,
                  'reconcile': module.reconcile_effect}[action]
        return method(root, change_id, attempt_key, **values)
    raise ValueError('Unknown state action')


def trusted_qa(value):
    path = Path(value)
    official = Path(__file__).resolve().parent.parent / 'qa-scope/contract.py'
    if not path.is_absolute() or path.is_symlink() or not path.is_file() or path.resolve() != official.resolve():
        raise ValueError('The official trusted QA Scope CLI is required')
    return str(path.resolve())


def attempt_reference(attempt):
    return {key: attempt[key] for key in ('change_id', 'attempt_key', 'phase', 'correlation', 'candidate',
                                         'target_identity')}


def bind_contract(root, current, payload):
    import importlib.util
    if set(payload) - {'change_id', 'candidate', 'qa_cli', 'bindings'}:
        raise ValueError('Unknown contract binding fields')
    qa_cli = trusted_qa(payload['qa_cli'])
    spec = importlib.util.spec_from_file_location('workbench_local_state', Path(__file__).with_name('state.py'))
    state = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(state)
    root = state._root(root)
    change_id = state._change_id(payload['change_id'])
    folder = state._safe_file(root, 'docs/specs/' + change_id)
    has_state = (root / '.project-agent').exists() or (root / '.project-agent').is_symlink()
    change = state.get_change(root, change_id) if has_state else None
    if change and change['owner'] == 'sqlite':
        raise ValueError('SQLite-owned contracts cannot yet provide durable dispatch recovery')
    candidate = payload['candidate']
    state._qa_verification(qa_cli, folder, root, candidate=candidate)
    if current['candidate'] and current['candidate'] != candidate:
        raise ValueError('Contract candidate does not match the current run')
    attempts = state.get_run_dispatches(root, current['run_id']) if has_state else []
    if any(item['change_id'] != change_id for item in attempts):
        raise ValueError('Contract change differs from this run\'s durable attempts')
    existing = current.get('contract_binding')
    if existing and (existing['change_id'] != change_id or existing['qa_cli'] != qa_cli):
        raise ValueError('A different contract is already bound to this run')
    document = json.loads(state._read_stable(folder / 'qa.json'))
    contract = document['contract']
    if contract.get('change_id') != change_id or not current['obligations']:
        raise ValueError('Validated closure requires explicit run and contract obligations')
    available = {item['id']: item for item in contract.get('obligations', [])}
    bindings = payload.get('bindings', {item: [item] for item in current['obligations']})
    if (not isinstance(bindings, dict) or set(bindings) != set(current['obligations'])
            or any(not isinstance(ids, list) or not ids or any(
                not isinstance(key, str) or key not in available or available[key].get('blocking') is not True
                for key in ids)
                   for ids in bindings.values())):
        raise ValueError('Every run obligation needs a blocking QA obligation binding')
    owners = Counter(key for ids in bindings.values() for key in set(ids))
    if any(all(owners[key] > 1 for key in ids) for ids in bindings.values()):
        raise ValueError('Every run obligation needs a distinct blocking QA obligation')
    declarations = current.get('obligation_targets', {})
    target_bindings = {}
    for run_id, ids in bindings.items():
        declared = declarations.get(run_id)
        targets = [(key, available[key].get('target')) for key in ids if available[key].get('target') is not None]
        if declared is None:
            if targets:
                raise ValueError('Target-sensitive QA requires an original obligation target')
            continue
        expected = state._canonical(declared['expected_values'])
        matches = [key for key, target in targets
                   if owners[key] == 1 and isinstance(target, dict) and target.get('identity') == declared['identity']
                   and state._canonical(target.get('expected_values')) == expected]
        if not matches:
            raise ValueError('QA target does not match the original obligation target')
        target_bindings[run_id] = matches[0]
    return {'change_id': change_id, 'candidate': candidate, 'qa_cli': qa_cli, 'bindings': bindings,
            'target_bindings': target_bindings,
            'qa_revision': state._sha(state._canonical(contract).encode())}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', required=True, help='Exact project directory')
    parser.add_argument('--intent', required=True, choices=['prepare', 'investigate', 'implement', 'resume'])
    parser.add_argument('--request', required=True, help='Original request or a bounded excerpt')
    parser.add_argument('--effect', action='append', default=[], help='Explicitly authorized effect; repeat as needed')
    parser.add_argument('--obligation', action='append', default=[])
    parser.add_argument('--obligation-targets-json', help='Original target declarations keyed by obligation ID')
    parser.add_argument('--evidence-ref', action='append', default=[])
    parser.add_argument('--query')
    parser.add_argument('--target-kind', choices=['source', 'artifact'], default='source')
    parser.add_argument('--target', help='Exact artifact path, when applicable')
    parser.add_argument('--tasks-file', help='Task plan inside the project, for implementation routing')
    parser.add_argument('--priority', action='append', default=[])
    parser.add_argument('--storage', choices=['legacy', 'sqlite'], default='legacy')
    parser.add_argument('--state-action', choices=['prepare-state', 'import-legacy', 'inspect-change', 'activate-sqlite',
                                                   'claim', 'inspect', 'record-effect', 'mark-uncertain', 'reconcile'])
    parser.add_argument('--payload-json', help='Nonsecret JSON object for a state action')
    parser.add_argument('--run-id', help='Resume an existing shared run')
    parser.add_argument('--run-action', choices=['view', 'dispatch', 'record', 'project', 'event', 'bind-contract',
                                                 'checkpoint', 'restore', 'recover', 'close'])
    parser.add_argument('--run-payload-json', default='{}', help='Nonsecret JSON object for the run transition')
    parser.add_argument('--expect-sequence', type=int, help='Expected sequence for a run mutation')
    args = parser.parse_args()
    if args.run_id and args.obligation_targets_json is not None:
        raise ValueError('Obligation targets can only be declared when opening the original run')
    obligation_targets = json.loads(args.obligation_targets_json) if args.obligation_targets_json is not None else None
    if args.obligation_targets_json is not None and not isinstance(obligation_targets, dict):
        raise ValueError('Original obligation targets must be a JSON object')
    import importlib.util
    spec = importlib.util.spec_from_file_location('workbench_run_journal', Path(__file__).with_name('run_memory.py'))
    journal = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(journal)
    payload = json.loads(args.run_payload_json)
    if not isinstance(payload, dict):
        raise ValueError('Run action payload must be an object')
    if args.run_action and args.state_action:
        raise ValueError('Choose one run or state action')
    if args.run_action and not args.run_id:
        raise ValueError('Run actions require a run ID')
    requested_target = None
    if args.target_kind == 'artifact' and args.target:
        artifact = Path(args.target)
        if not artifact.is_absolute() or artifact.is_symlink() or not artifact.is_file():
            raise ValueError('Artifact target must be an existing absolute regular file')
        requested_target = str(artifact.resolve(strict=True))
    elif args.target_kind == 'artifact' and not args.run_id:
        raise ValueError('Artifact investigation needs an exact absolute target')
    if args.run_id and args.run_action == 'restore':
        current = journal.restore(args.root, args.run_id, payload['path'],
                                  request=args.request[:4000], effects=args.effect, target=requested_target)
        print(json.dumps({'run': current}, ensure_ascii=False))
        return
    if args.run_id and args.run_action == 'recover':
        spec = importlib.util.spec_from_file_location('workbench_local_state', Path(__file__).with_name('state.py'))
        state = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(state)
        attempts = state.get_run_dispatches(args.root, args.run_id)
        if not attempts:
            raise ValueError('No durable attempt exists for this run')
        context = attempts[0].get('run_context')
        identity_fields = ('run_id', 'checkout', 'target', 'request_excerpt', 'intent', 'authorized_effects',
                           'obligations', 'evidence_refs')
        if (not isinstance(context, dict) or any(not isinstance(item.get('run_context'), dict)
                or any(item['run_context'].get(key) != context.get(key) for key in identity_fields)
                or item['run_context'].get('obligation_targets', {}) != context.get('obligation_targets', {})
                for item in attempts) or context.get('request_excerpt') != args.request[:4000]):
            raise ValueError('Durable run context does not match')
        if not set(args.effect).issubset(context.get('authorized_effects', [])):
            raise ValueError('Requested effects exceed the durable run authorization')
        if requested_target is not None and requested_target != context.get('target'):
            raise ValueError('Requested target differs from the durable run')
        refs = [attempt_reference(item) for item in attempts]
        bindings = [item['run_context'].get('contract_binding') for item in attempts]
        binding = bindings[0] if all(item == bindings[0] for item in bindings) else None
        current = journal.create(root=args.root, request=context['request_excerpt'], intent=context['intent'],
                                 effects=context['authorized_effects'], obligations=context['obligations'],
                                 evidence_refs=context['evidence_refs'], run_id=args.run_id, recovered=refs,
                                 binding=binding, target=context.get('target'),
                                 obligation_targets=context.get('obligation_targets', {}))
        print(json.dumps({'run': current}, ensure_ascii=False))
        return
    if args.run_id:
        current = journal.check_request(args.root, args.run_id, args.request[:4000], args.effect, target=requested_target)
    else:
        current = journal.create(root=args.root, request=args.request[:4000], intent=args.intent,
                                 effects=args.effect, obligations=args.obligation, evidence_refs=args.evidence_ref,
                                 target=requested_target, obligation_targets=obligation_targets)
    run_id = current['run_id']
    global ACTIVE_RUN
    ACTIVE_RUN = (journal, args.root, run_id)
    if args.run_action:
        external_dispatch = None
        handoff = None
        if args.run_action == 'project':
            current = journal.project(args.root, run_id, payload.get('limit', 20))
        elif args.run_action == 'event':
            print(json.dumps({'event': journal.event(args.root, run_id, payload['id'])}, ensure_ascii=False))
            return
        elif args.run_action == 'bind-contract':
            if args.expect_sequence is None:
                raise ValueError('Expected run sequence is required')
            binding = bind_contract(args.root, current, payload)
            current = journal.append(args.root, run_id, 'context',
                                     {'id': uuid.uuid4().hex, 'candidate': binding['candidate'],
                                      'binding': binding, 'producer': 'workbench', 'outcome': 'bound'},
                                     args.expect_sequence, internal=True)
        elif args.run_action in {'dispatch', 'record'}:
            authorize_external = None
            readback_attempt = None
            if args.run_action == 'dispatch' and payload.get('external'):
                ref = payload.get('attempt_ref')
                if not isinstance(ref, dict):
                    raise ValueError('External dispatch requires a durable attempt')
                attempt = state_action(args.root, 'inspect', ref)
                if not attempt or attempt.get('run_id') != run_id:
                    raise ValueError('External dispatch requires this run\'s active durable claim')
                if attempt.get('phase') != 'claimed':
                    raise ValueError('Attempt already authorized; reconcile before retrying')
                if (payload.get('target') != attempt['target_identity']
                        or payload.get('candidate') != attempt['candidate']):
                    raise ValueError('External dispatch target or candidate differs from the durable claim')
                spec = importlib.util.spec_from_file_location('workbench_local_state', Path(__file__).with_name('state.py'))
                state = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(state)
                qa_cli = trusted_qa(str(Path(__file__).resolve().parent.parent / 'qa-scope/contract.py'))
                external_dispatch = {}
                def authorize_external(run_context):
                    external_dispatch.update(state.authorize_dispatch(
                        args.root, ref['change_id'], ref['attempt_key'], run_id=run_id,
                        target_identity=payload['target'], candidate=payload['candidate'],
                        effects=payload.get('effects', []), qa_cli=qa_cli, run_context=run_context))
            elif args.run_action == 'dispatch' and payload.get('attempt_ref') is not None:
                ref = payload['attempt_ref']
                if not isinstance(ref, dict) or set(ref) != {'change_id', 'attempt_key'}:
                    raise ValueError('Attempt reference must identify one durable attempt')
                attempt = state_action(args.root, 'inspect', ref)
                if not attempt or attempt.get('run_id') != run_id:
                    raise ValueError('Read dispatch requires this run\'s durable attempt')
                if payload.get('target') != attempt['target_identity']:
                    raise ValueError('Read dispatch target differs from the durable attempt')
                if not set(payload.get('effects', [])).issubset(READ_EFFECTS):
                    raise ValueError('A referenced attempt requires a read-only action unless externally authorized')
                readback_attempt = attempt_reference(attempt)
            if args.run_action == 'dispatch':
                current, handoff = journal.append(args.root, run_id, 'dispatch', payload, args.expect_sequence,
                                                  authorize_external=authorize_external, return_handoff=True,
                                                  attempt=readback_attempt)
            else:
                current = journal.append(args.root, run_id, 'result', payload, args.expect_sequence)
        elif args.run_action == 'checkpoint':
            current = journal.checkpoint(args.root, run_id, payload['path'], args.expect_sequence)
        elif args.run_action == 'close':
            mode = payload.get('mode')
            if mode in {'local', 'validated'}:
                spec = importlib.util.spec_from_file_location('workbench_local_state', Path(__file__).with_name('state.py'))
                state = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(state)
                root = state._root(args.root)
                has_state = (root / '.project-agent').exists() or (root / '.project-agent').is_symlink()
                attempts = state.get_run_dispatches(root, run_id) if has_state else []
                if mode == 'local' and attempts:
                    raise ValueError('A local close cannot abandon durable external attempts')
            if mode == 'validated':
                if args.expect_sequence != current['sequence']:
                    raise ValueError('Run sequence is stale')
                if current['pending_obligations'] or current['pending_actions']:
                    raise ValueError('Pending obligations or actions prevent closure')
                binding = current.get('contract_binding')
                if (not binding or any(binding.get(key) != payload.get(key)
                                       for key in ('change_id', 'candidate', 'qa_cli'))
                        or current['candidate'] != binding['candidate']):
                    raise ValueError('Validated closure requires the current bound contract and candidate')
                if not binding.get('qa_revision'):
                    raise ValueError('Bind the current QA contract revision before validated closure')
                trusted_qa(payload['qa_cli'])
                for item in attempts:
                    attempt = state.get_dispatch(root, item['change_id'], item['attempt_key'])
                    reads = [event for event in attempt['events'] if event.get('kind') == 'read_only_reconciliation']
                    latest = reads[-1] if reads else {}
                    if (attempt['phase'] != 'reconciled' or latest.get('status') != 'PASS'
                            or latest.get('candidate') != binding['candidate'] or not latest.get('causal')
                            or latest.get('correlation') != attempt['correlation']
                            or latest.get('target_identity') != attempt['target_identity']):
                        raise ValueError('Every durable attempt requires current correlated reconciliation')
                change_id = state._change_id(payload['change_id'])
                folder = state._safe_file(root, 'docs/specs/' + change_id)
                summary = state._qa_verification(payload['qa_cli'], folder, root, candidate=payload['candidate'],
                                                 environments=payload['environments'], require_pass=True,
                                                 qa_revision=binding['qa_revision'], return_summary=True)
                state._target_qa_freshness(root, current, binding, summary)
            current = journal.close(args.root, run_id, args.expect_sequence, mode)
        elif args.run_action != 'view':
            raise ValueError('Run recovery requires a durable attempt')
        response = {'run': current}
        if handoff is not None:
            response['handoff'] = handoff
        if external_dispatch is not None:
            response['external_dispatch'] = external_dispatch
        print(json.dumps(response, ensure_ascii=False, separators=(',', ':')))
        return
    if args.state_action:
        if args.intent not in {'implement', 'resume'}:
            raise ValueError('State actions require implementation or resume intent')
        if args.state_action not in {'inspect', 'inspect-change'} and 'write' not in args.effect:
            raise ValueError('Recording local state requires an explicitly authorized write')
        if not args.payload_json:
            raise ValueError('State actions need a nonsecret JSON payload')
        state_payload = json.loads(args.payload_json)
        if not isinstance(state_payload, dict):
            raise ValueError('State action payload must be an object')
        if args.expect_sequence is not None and args.expect_sequence != current['sequence']:
            raise ValueError('Run sequence is stale')
        if args.state_action == 'claim':
            context_keys = ('run_id', 'checkout', 'target', 'request_excerpt', 'intent', 'authorized_effects',
                            'obligations', 'evidence_refs')
            trusted_qa(state_payload['qa_cli'])
            if args.run_id and state_payload.get('request_excerpt') != current['request_excerpt']:
                raise ValueError('Claim request does not match the original run')
            state_payload = dict(state_payload, run_id=run_id,
                                 run_context={key: current[key] for key in context_keys})
            if current['obligation_targets']:
                state_payload['run_context']['obligation_targets'] = current['obligation_targets']
            if current.get('contract_binding'):
                state_payload['run_context']['contract_binding'] = current['contract_binding']
        elif args.run_id and args.state_action in {'record-effect', 'mark-uncertain', 'reconcile'}:
            ref = {key: state_payload[key] for key in ('change_id', 'attempt_key')}
            previous = state_action(args.root, 'inspect', ref)
            if not previous or previous.get('run_id') != run_id:
                raise ValueError('Durable attempt does not belong to this run')
        if args.state_action == 'reconcile':
            trusted_qa(state_payload['qa_cli'])
        state_action_id = uuid.uuid4().hex
        dispatch = {'id': state_action_id, 'action': 'state:' + args.state_action,
                    'cause': 'Workbench state transition', 'producer': 'workbench',
                    'effects': [] if args.state_action in {'inspect', 'inspect-change'} else ['write'],
                    'target': current['target']}
        # Concurrent claims share a journal. Retry only the pre-claim journal
        # append, never a state effect or an explicitly versioned request.
        for retries in range(4):
            try:
                current = journal.append(args.root, run_id, 'dispatch', dispatch, current['sequence'], internal=True)
                break
            except ValueError as error:
                if (args.state_action != 'claim' or args.expect_sequence is not None
                        or str(error) != 'Run sequence is stale' or retries == 3):
                    raise
                latest = journal.check_request(args.root, run_id, args.request[:4000], args.effect, target=requested_target)
                if any(latest.get(key) != current.get(key) for key in
                       (*context_keys, 'candidate', 'contract_binding', 'obligation_targets', 'pending_obligations')):
                    raise
                current = latest
        result = state_action(args.root, args.state_action, state_payload)
        reference = {}
        if args.state_action in {'claim', 'inspect', 'record-effect', 'mark-uncertain', 'reconcile'}:
            attempt_key = result.get('attempt_key') if args.state_action == 'claim' and isinstance(result, dict) else state_payload.get('attempt_key')
            if attempt_key and state_payload.get('change_id'):
                attempt = state_action(args.root, 'inspect', {'change_id': state_payload['change_id'],
                                                               'attempt_key': attempt_key})
                if attempt:
                    reference = {key: attempt.get(key) for key in ('change_id', 'attempt_key', 'correlation',
                                                                    'target_identity', 'candidate', 'phase')}
                    if isinstance(result, dict) and 'status' in result:
                        reference['status'] = result['status']
                    if args.state_action == 'claim':
                        reference['claimed'] = result.get('claimed') is True
        status = result.get('status') if isinstance(result, dict) else None
        current = journal.append(args.root, run_id, 'result',
                                 {'id': uuid.uuid4().hex, 'action_id': state_action_id, 'producer': 'workbench',
                                  'outcome': 'inconclusive' if status == 'INCONCLUSIVE' else 'observed',
                                  'summary': 'State action returned ' + (status or 'completed') + '.',
                                  'evidence_refs': []}, None, internal=True)
        current = journal.append(args.root, run_id, 'state',
                                 {'id': uuid.uuid4().hex, 'action': args.state_action,
                                  'producer': 'workbench', 'outcome': result.get('status', 'completed') if isinstance(result, dict) else 'completed',
                                  'reference': reference}, None, internal=True)
        current = journal.project(args.root, run_id)
        if isinstance(result, dict):
            result = dict(result, run=current)
        else:
            result = {'value': result, 'run': current}
        print(json.dumps(result, ensure_ascii=False))
        return
    route_action_id = uuid.uuid4().hex
    current = journal.append(args.root, run_id, 'dispatch',
                             {'id': route_action_id, 'action': 'workbench-route', 'cause': args.intent,
                              'producer': 'workbench', 'effects': [], 'target': current['target']},
                             current['sequence'], internal=True)
    tasks = None
    if args.tasks_file:
        root = Path(args.root).resolve(strict=True)
        relative = Path(args.tasks_file)
        if relative.is_absolute() or '..' in relative.parts:
            raise ValueError('Task plan must be project-relative')
        file = root
        for part in relative.parts:
            file /= part
            if file.is_symlink():
                raise ValueError('Task plan cannot traverse a symlink')
        canonical_path = len(relative.parts) == 4 and relative.parts[:2] == ('docs', 'specs') and relative.name == 'tasks.json'
        if args.storage == 'sqlite':
            if not canonical_path:
                raise ValueError('SQLite task plans must identify docs/specs/<change>/tasks.json')
            import importlib.util
            spec = importlib.util.spec_from_file_location('workbench_contract_store', Path(__file__).with_name('contract_store.py'))
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            tasks = module.read(file)[0]['tasks']
        else:
            if not file.is_file():
                raise ValueError('Task plan must be a file inside the project')
            if canonical_path:
                _guard_legacy_plan(root, relative.parts[2])
            tasks = json.loads(file.read_text(encoding='utf-8'))['tasks']
    result = route(intent=args.intent, root=args.root, request=args.request,
                   effects=args.effect, obligations=args.obligation, evidence_refs=args.evidence_ref,
                   query=args.query, target_kind=args.target_kind, target=args.target,
                   tasks=tasks, priorities=args.priority, storage=args.storage)
    current = journal.append(args.root, run_id, 'result',
                             {'id': uuid.uuid4().hex, 'action_id': route_action_id, 'producer': 'workbench',
                              'outcome': 'observed', 'summary': 'Route returned ' + result['status'] + '.',
                              'evidence_refs': []}, current['sequence'], internal=True)
    result['run'] = current
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    try:
        main()
    except (ValueError, KeyError, OSError, TypeError, sqlite3.Error) as error:
        report = {'error': str(error)}
        if ACTIVE_RUN is not None:
            journal, root, run_id = ACTIVE_RUN
            report['run_id'] = run_id
            try:
                current = journal.snapshot(root, run_id)
                report['last_confirmed_action'] = current['events'][-1]
                report['unresolved_obligations'] = current['pending_obligations']
                report['pending_actions'] = current['pending_actions']
            except (ValueError, OSError, sqlite3.Error):
                report['last_confirmed_action'] = None
        print(json.dumps(report, ensure_ascii=False), file=sys.stderr)
        sys.exit(2)
