#!/usr/bin/env python3
"""Run one planned, target-bound write using an explicitly trusted adapter."""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import subprocess
import sys
import types

import contract


def adapter_file(root, check, name):
    path = PurePosixPath(name)
    if (not isinstance(name, str) or not name or path.is_absolute() or '..' in path.parts
            or path.as_posix() != name or name not in check.get('files', [])):
        raise ValueError('Adapter must be a declared project-relative check file')
    current = root
    for part in path.parts:
        current = current / part
        if current.is_symlink():
            raise ValueError('Adapter path cannot traverse a symlink')
    if not current.is_file() or not current.resolve().is_relative_to(root):
        raise ValueError('Adapter file is unavailable or outside the project')
    return current


def claim_attempt(root, folder, task_id, check_id, attempt_id):
    directory = root / '.workbench'
    for path in (directory, directory / 'guarded-writes'):
        if path.is_symlink():
            raise ValueError('Guard marker path cannot traverse a symlink')
        path.mkdir(exist_ok=True)
        if path.is_symlink() or not path.resolve().is_relative_to(root):
            raise ValueError('Unsafe guard marker directory')
    key = json.dumps([str(folder.resolve()), task_id, check_id, attempt_id], separators=(',', ':'))
    marker = directory / 'guarded-writes' / (hashlib.sha256(key.encode()).hexdigest() + '.json')
    try:
        descriptor = os.open(marker, os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, 'O_NOFOLLOW', 0), 0o600)
    except FileExistsError:
        raise ValueError('Attempt already used; reconcile its outcome before any retry') from None
    with os.fdopen(descriptor, 'w') as stream:
        json.dump(dict(task_id=task_id, check_id=check_id, attempt_id=attempt_id), stream)


def runtime_artifacts(qa_cli, folder, project_root, task_id, check_id):
    result = subprocess.run([sys.executable, '-B', str(qa_cli), str(folder), 'runtime-artifacts',
                             '--project-root', str(project_root), '--task-id', task_id, '--check-id', check_id,
                             '--storage', contract.STORAGE_MODE],
                            capture_output=True, text=True)
    try:
        actual = json.loads(result.stdout)['artifacts']
    except (ValueError, KeyError, TypeError):
        raise ValueError('Runtime artifact verification failed') from None
    if result.returncode or not isinstance(actual, dict):
        raise ValueError('Runtime artifact verification failed')
    return actual


def run(folder, task_id, check_id, qa_cli, project_root):
    with contract.lock_context(folder), contract.lock(folder):
        if contract.STORAGE_MODE == 'sqlite':
            contract.storage_adapter().require_authority(folder, write=True)
        else:
            contract.ensure_legacy_authority(folder)
        return _run_locked(folder, task_id, check_id, qa_cli, project_root)


def _run_locked(folder, task_id, check_id, qa_cli, project_root):
    selected = contract.preflight(folder, task_id)
    task = selected['task']
    if task['status'] != 'in_progress':
        raise ValueError('The planned task must be in progress')
    checks = [item for item in task.get('evidence_checks', []) if item.get('id') == check_id]
    if len(checks) != 1:
        raise ValueError('Unknown or duplicate planned check')
    check = checks[0]
    write = check.get('guarded_write')
    if not isinstance(write, dict):
        raise ValueError('The check does not declare a guarded write')
    links = set(check['qa_ids'])
    obligations = {item['id']: item for item in selected['qa_obligations']}
    targets = [obligations[key].get('target') for key in links]
    if (not targets or any(not isinstance(target, dict) or not target.get('identity')
                           or not contract.nonempty_text(target.get('provenance')) for target in targets)
            or any(target['identity'] != targets[0]['identity'] for target in targets)):
        raise ValueError('Every linked obligation must identify the same planned target and provenance')
    if any(obligations[key]['status'] != 'ready' for key in links):
        raise ValueError('A linked QA obligation is pending')
    starts = [item for item in selected['unfinished_attempts'] if item.get('check_id') == check_id]
    if len(starts) != 1:
        raise ValueError('Persist exactly one unfinished check attempt before the write')
    plan, _ = contract.read(folder / 'tasks.json')
    contract.validate_start(starts[0], contract.indexed(plan['tasks']), selected['qa_revision'], obligations)
    root = Path(selected['effective_project_path']).resolve(strict=True)
    source = adapter_file(root, check, write.get('adapter'))
    for field in ('config', 'preconditions', 'operation', 'read'):
        if not isinstance(write.get(field), dict):
            raise ValueError('Guarded write requires object fields: config, preconditions, operation and read')
    source_bytes = source.read_bytes()
    result = subprocess.run([sys.executable, '-B', str(qa_cli), str(folder), 'candidate',
                             '--project-root', str(project_root), '--storage', contract.STORAGE_MODE], capture_output=True, text=True)
    try:
        current_candidate = json.loads(result.stdout)['candidate']
    except (ValueError, KeyError, TypeError):
        raise ValueError('Candidate verification failed before the write') from None
    if result.returncode or current_candidate != starts[0]['candidate']:
        raise ValueError('Candidate changed or could not be verified before the write')
    runtime_before = starts[0].get('runtime_artifacts', {})
    if runtime_before and runtime_artifacts(qa_cli, folder, project_root, task_id, check_id) != runtime_before:
        raise ValueError('Runtime artifact changed before the write')
    if source.read_bytes() != source_bytes:
        raise ValueError('Candidate adapter changed during verification')
    latest = contract.preflight(folder, task_id)
    if (latest['tasks_digest'] != selected['tasks_digest'] or latest['qa_revision'] != selected['qa_revision']
            or latest['scope_revision'] != selected['scope_revision']):
        raise ValueError('Plan or contract changed during candidate verification')
    claim_attempt(root, folder, task_id, check_id, starts[0]['id'])
    module = types.ModuleType('guarded_write_adapter')
    module.__file__ = str(source)
    exec(compile(source_bytes, str(source), 'exec'), module.__dict__)
    expected = targets[0]['identity']
    attempted = False
    try:
        with module.bind(write['config']) as resource:
            try:
                before = resource.identity()
            except Exception as error:
                raise ValueError('Target identity query failed; no write was attempted') from error
            if before != expected:
                raise ValueError('Target identity does not match the planned target; no write was attempted')
            try:
                allowed = resource.check(write['preconditions'])
            except Exception as error:
                raise ValueError('Precondition query failed; no write was attempted') from error
            if allowed is False:
                raise ValueError('Precondition not met; no write was attempted')
            if allowed is not True:
                raise ValueError('Precondition query failed or returned an unknown result; no write was attempted')
            attempted = True
            resource.write(write['operation'])
    except Exception as error:
        if attempted:
            raise ValueError('Write or acknowledgment failed; reconcile the target before retrying') from error
        raise
    try:
        # The adapter acknowledges the mutation when its first context closes.
        # A fresh binding observes the committed resource, not pending state.
        with module.bind(write['config']) as observed:
            after = observed.identity()
            values = observed.read(write['read'])
            if after != expected or values is None:
                raise ValueError('Target identity changed or the post-write read was unavailable')
    except Exception as error:
        raise ValueError('Post-write observation failed; reconcile the target before retrying') from error
    if runtime_before:
        try:
            current_runtime = runtime_artifacts(qa_cli, folder, project_root, task_id, check_id)
        except ValueError as error:
            raise ValueError('Runtime artifact unavailable after the write; reconcile before retrying') from error
        if current_runtime != runtime_before:
            raise ValueError('Runtime artifact changed after the write; reconcile the target before retrying')
    result = dict(target_observation=dict(identity=after, source='Trusted adapter resource identity read'),
                  observed_values=values, attempt_id=starts[0]['id'])
    if runtime_before:
        result['runtime_artifacts_after'] = runtime_before
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('task_id')
    parser.add_argument('check_id')
    parser.add_argument('--qa-cli', type=Path, required=True, help='Trusted QA Scope contract.py')
    parser.add_argument('--project-root', type=Path, required=True, help='Primary candidate project root')
    parser.add_argument('--storage', choices=['legacy', 'sqlite'], default='legacy')
    args = parser.parse_args()
    contract.STORAGE_MODE = args.storage
    print(json.dumps(run(args.folder, args.task_id, args.check_id, args.qa_cli, args.project_root), ensure_ascii=False))


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        sys.exit(str(error))
