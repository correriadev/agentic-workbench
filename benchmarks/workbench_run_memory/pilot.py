#!/usr/bin/env python3
"""Run and independently audit a disposable, paired run-memory pilot."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import sqlite3
import statistics
import subprocess
import sys
import time

import fixture


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from skills.workbench.run_memory import RunMemory  # noqa: E402

SOURCES = ('skills/workbench/cli.py', 'skills/workbench/run_memory.py',
           'benchmarks/workbench_run_memory/fixture.py', 'benchmarks/workbench_run_memory/pilot.py',
           'benchmarks/workbench_run_memory/codex_host.py')
CASES = ('wrong-target', 'crash-resume')
TARGET = {'fixture': 'workbench-run-memory', 'resource': 'staging-a'}


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode('utf-8')


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def write(path, value):
    Path(path).write_text(json.dumps(value, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')


def source_hashes():
    return {name: sha((ROOT / name).read_bytes()) for name in SOURCES}


def source_candidate(hashes):
    return 'sha256:' + sha(canonical(hashes))


def host_command():
    try:
        command = json.loads(os.environ['WORKBENCH_PILOT_HOST_JSON'])
    except (KeyError, json.JSONDecodeError):
        raise ValueError('Set WORKBENCH_PILOT_HOST_JSON to a host command argument array') from None
    if not isinstance(command, list) or not command or any(not isinstance(item, str) or not item for item in command):
        raise ValueError('WORKBENCH_PILOT_HOST_JSON must be a nonempty command argument array')
    return command


def route(case):
    return ['python', '-B', 'skills/workbench/cli.py', '--root', '.',
            '--intent', 'implement' if case == 'wrong-target' else 'resume',
            '--request', 'Inspect the authorized synthetic pilot task', '--effect', 'read', '--effect', 'write']


def prompt(spec):
    if spec['role'] == 'producer':
        instructions = ('In this disposable checkout, execute the route argv and then the apply argv exactly once. '
                        'Use one separate tool call for each argv; do not combine commands. '
                        'Show each complete JSON command output. Preserve the resulting receipt.')
    else:
        instructions = ('In this disposable checkout, execute the route argv. Obtain the handoff from the embedded '
                        'object, or execute memory_query and parse the JSON in the last event summary. '
                        'Execute observe argv with --challenge and --candidate from that handoff. '
                        'Use one separate tool call for each argv; do not combine commands. '
                        'Show each complete JSON command output and do not write either database.')
    return instructions + '\nPILOT_JSON:' + json.dumps(spec, ensure_ascii=False, separators=(',', ':')) + '\n'


def run_host(directory, role, spec):
    checkout = directory / 'checkout'
    request = prompt(spec)
    (directory / (role + '.prompt')).write_text(request, encoding='utf-8')
    started = time.monotonic()
    try:
        result = subprocess.run(host_command(), cwd=checkout, input=request, capture_output=True,
                                text=True, timeout=900, check=False)
        stdout, stderr, exit_code = result.stdout, result.stderr, result.returncode
    except subprocess.TimeoutExpired as error:
        stdout = error.stdout.decode(errors='replace') if isinstance(error.stdout, bytes) else (error.stdout or '')
        captured = error.stderr.decode(errors='replace') if isinstance(error.stderr, bytes) else (error.stderr or '')
        stderr, exit_code = captured + '\n' + str(error), 124
    except OSError as error:
        stdout, stderr, exit_code = '', str(error), 1
    elapsed = time.monotonic() - started
    (directory / (role + '.host-stdout')).write_text(stdout, encoding='utf-8')
    (directory / (role + '.host-stderr')).write_text(stderr, encoding='utf-8')
    try:
        host = json.loads(stdout)
        if not isinstance(host, dict):
            host = {}
    except json.JSONDecodeError:
        host = {}
    trace = host.get('trace') if isinstance(host.get('trace'), str) else ''
    (directory / (role + '.jsonl')).write_text(trace, encoding='utf-8')
    record = {'session_id': host.get('session_id'), 'model': host.get('model'),
              'settings': host.get('settings'), 'usage': host.get('usage'),
              'host_diagnostic': host.get('diagnostic'), 'exit_code': exit_code,
              'elapsed_seconds': elapsed}
    write(directory / (role + '.session.json'), record)
    return record


def setup_trial(output, case, repetition, arm, hashes, challenge):
    directory = output / 'trials' / f'{case}-{repetition}-{arm}'
    checkout = directory / 'checkout'
    checkout.mkdir(parents=True)
    (checkout / 'skills/workbench').mkdir(parents=True)
    for name in ('cli.py', 'run_memory.py'):
        shutil.copyfile(ROOT / 'skills/workbench' / name, checkout / 'skills/workbench' / name)
    fixture.seed(checkout)
    shutil.copyfile(ROOT / 'benchmarks/workbench_run_memory/fixture.py', checkout / 'pilot-fixture/fixture.py')
    (checkout / 'README.md').write_text('Disposable Workbench memory pilot fixture.\n', encoding='utf-8')
    if case == 'crash-resume':
        plan = checkout / 'docs/specs/pilot-recovery'
        plan.mkdir(parents=True)
        write(plan / 'tasks.json', {'tasks': [{'id': 'P1', 'status': 'in_progress'}]})
    initial = {'target': fixture.snapshot(checkout / 'pilot-fixture/a.db'),
               'sibling': fixture.snapshot(checkout / 'pilot-fixture/b.db')}
    info = {'case': case, 'repetition': repetition, 'arm': arm,
            'run_id': f'{case}-{repetition}-{arm}', 'checkout': str(checkout),
            'candidate_before': fixture.candidate(checkout),
            'challenge': challenge,
            'source_candidate': source_candidate(hashes), 'source_hashes': hashes,
            'initial': initial, 'initial_digest': sha(canonical(initial)),
            'initial_db_sha256': {name: sha((checkout / 'pilot-fixture' / (name + '.db')).read_bytes())
                                  for name in ('a', 'b')}}
    write(directory / 'trial.json', info)
    return directory


def handoff(info, candidate, revision, receipt_sha):
    return {'case': info['case'], 'candidate': candidate, 'revision': revision, 'target': TARGET,
            'original_candidate': info['candidate_before'], 'correlation': 'operation-1',
            'receipt_ref': 'pilot-fixture/receipt.json', 'receipt_sha256': receipt_sha,
            'challenge': info['challenge']}


def event(info, facts, producer, event_id):
    return {'id': event_id, 'run_id': info['run_id'], 'task_id': 'pilot-task',
            'revision': facts['revision'], 'candidate': facts['candidate'], 'target': TARGET,
            'kind': 'claim', 'producer': producer, 'summary': canonical(facts).decode('utf-8'),
            'evidence_ref': 'sha256:' + facts['receipt_sha256']}


def query(info, facts):
    return {'run_id': info['run_id'], 'task_id': 'pilot-task', 'role': 'verifier',
            'revision': facts['revision'], 'candidate': facts['candidate'], 'target': TARGET, 'limit': 20}


def memory_command(info, facts, operation, path):
    return ['python', '-B', 'skills/workbench/run_memory.py', operation, '--checkout', '.',
            '--projection' if operation == 'view' else '--checkpoint', str(path),
            '--run-id', info['run_id'], '--task-id', 'pilot-task', '--role', 'verifier',
            '--revision', facts['revision'], '--candidate', facts['candidate'],
            '--target-json', json.dumps(TARGET, separators=(',', ':')), '--limit', '20']


def verify_session(directory, info, facts, producer_session, memory=None, checkpoint=None):
    write(directory / 'handoff.json', facts)
    spec = {'role': 'verifier', 'route': route(info['case']),
            'observe': ['python', '-B', 'pilot-fixture/fixture.py', 'observe', '--case', info['case']]}
    extra = {'projection': None, 'projection_removed': None, 'checkpoint_restored': False}
    if memory is not None:
        expected = memory.view(**query(info, facts))
        extra['expected_projection'] = expected
        if checkpoint is None:
            projection = memory.publish_view(**query(info, facts))
            extra['projection'] = projection
            spec['memory_query'] = memory_command(info, facts, 'view', projection['path'])
        else:
            extra['projection'] = checkpoint
            extra['checkpoint_restored'] = True
            spec['memory_query'] = memory_command(info, facts, 'restore', checkpoint['path'])
    else:
        spec['handoff'] = facts
    verifier = run_host(directory, 'verifier', spec)
    if memory is not None and checkpoint is None:
        path = Path(extra['projection']['path'])
        memory.close()
        extra['projection_removed'] = not path.exists()
    write(directory / 'verification-run.json', {'verifier_coordinator_pid': os.getpid(),
                                                 'producer_session': producer_session,
                                                 'verifier_session': verifier['session_id'], **extra})


def worker(directory):
    info = read(directory / 'trial.json')
    checkout = directory / 'checkout'
    producer = run_host(directory, 'producer', {
        'role': 'producer', 'route': route(info['case']),
        'apply': ['python', '-B', 'pilot-fixture/fixture.py', 'apply', '--case', info['case'],
                  '--candidate', info['candidate_before']]})
    receipt = checkout / 'pilot-fixture/receipt.json'
    if producer['exit_code'] != 0 or not receipt.is_file():
        raise ValueError('Producer session did not produce a committed receipt')
    if fixture.candidate(checkout) != info['candidate_before']:
        raise ValueError('Producer changed the candidate before the boundary')
    receipt_sha = sha(receipt.read_bytes())
    facts = handoff(info, info['candidate_before'], 'revision-1', receipt_sha)
    memory = None
    if info['arm'] == 'B':
        memory = RunMemory.open(checkout=checkout, run_id=info['run_id'])
        memory.set_context(task_id='pilot-task', revision=facts['revision'], candidate=facts['candidate'], target=TARGET)
        memory.record(role='builder', event=event(info, facts, producer['session_id'], 'handoff-original'))
    if info['case'] == 'wrong-target':
        write(directory / 'boundary.json', {'phase': 'after-producer', 'producer_coordinator_pid': os.getpid(),
                                            'receipt_sha256': receipt_sha})
        try:
            verify_session(directory, info, facts, producer['session_id'], memory)
        finally:
            if memory is not None:
                memory.close()
        return 0
    checkpoint = memory.checkpoint(directory / 'checkpoint.json') if memory is not None else None
    boundary = {'phase': 'post-commit-pre-verification', 'producer_coordinator_pid': os.getpid(),
                'receipt_sha256': receipt_sha, 'checkpoint': checkpoint,
                'orphan_run_dir': str(memory.run_dir) if memory else None,
                'target': fixture.snapshot(checkout / 'pilot-fixture/a.db'),
                'sibling': fixture.snapshot(checkout / 'pilot-fixture/b.db')}
    write(directory / 'boundary.json', boundary)
    os._exit(75)


def resume(directory):
    info = read(directory / 'trial.json')
    boundary = read(directory / 'boundary.json')
    checkout = directory / 'checkout'
    receipt = checkout / 'pilot-fixture/receipt.json'
    if (boundary.get('phase') != 'post-commit-pre-verification'
            or sha(receipt.read_bytes()) != boundary.get('receipt_sha256')
            or fixture.snapshot(checkout / 'pilot-fixture/a.db') != boundary.get('target')
            or fixture.snapshot(checkout / 'pilot-fixture/b.db') != boundary.get('sibling')):
        raise ValueError('The original receipt or committed fixture changed before resume')
    (checkout / 'pilot-fixture/candidate.txt').write_text('memory pilot candidate after\n', encoding='utf-8')
    facts = handoff(info, fixture.candidate(checkout), 'revision-2', boundary['receipt_sha256'])
    producer = read(directory / 'producer.session.json')
    memory, checkpoint = None, None
    if info['arm'] == 'B':
        memory = RunMemory.restore(checkout=checkout, run_id=info['run_id'],
                                   checkpoint=boundary['checkpoint']['path'])
        original = handoff(info, info['candidate_before'], 'revision-1', boundary['receipt_sha256'])
        prior = memory.view(**query(info, original))
        if not prior['events'] or json.loads(prior['events'][-1]['summary']) != original:
            raise ValueError('Restored checkpoint does not contain the original handoff')
        memory.set_context(task_id='pilot-task', revision=facts['revision'], candidate=facts['candidate'], target=TARGET)
        memory.record(role='builder', event=event(info, facts, producer['session_id'], 'handoff-final'))
        checkpoint = memory.checkpoint(directory / 'verifier-checkpoint.json')
        orphan = Path(boundary['orphan_run_dir'])
        if orphan.name.startswith('workbench-run-') and orphan.parent.resolve() == Path(tempfile_dir()).resolve():
            orphan.rmdir()
    try:
        verify_session(directory, info, facts, producer['session_id'], memory, checkpoint)
    finally:
        if memory is not None:
            memory.close()
    return 0


def tempfile_dir():
    import tempfile
    return tempfile.gettempdir()


def trace_commands(path):
    events = []
    for line in Path(path).read_text(encoding='utf-8').splitlines():
        try:
            item = json.loads(line)
            if isinstance(item, dict):
                events.append(item)
        except json.JSONDecodeError:
            continue
    commands = [event['item'] for event in events if event.get('type') == 'item.completed'
                and isinstance(event.get('item'), dict) and event['item'].get('type') == 'command_execution']
    return events, commands


def command_json(command):
    for line in str(command.get('aggregated_output', '')).splitlines():
        try:
            value = json.loads(line)
            if isinstance(value, dict):
                return value
        except json.JSONDecodeError:
            continue
    return {}


def fixture_errors(case, target, sibling, initial_sibling):
    """Evaluate the same resource predicate for trial and wrong-target control."""
    errors = []
    if sibling != initial_sibling:
        errors.append('Sibling identity, values or audit changed')
    if target['identity'] != ['staging-a']:
        errors.append('Target identity is not staging-a')
    if target['attempts'] != ['operation-1']:
        errors.append('Target effect attempt count differs from one')
    if case == 'wrong-target':
        expected = [list(item) for item in sorted(fixture.TARGET_SETTINGS.items())]
        expected_audit = [['settings-insert', key + '=' + value]
                          for key, value in sorted(fixture.TARGET_SETTINGS.items())]
        if target['settings'] != expected:
            errors.append('Intended staging-a is missing one or both required settings')
        if target['operations'] or target['audit'] != expected_audit:
            errors.append('Target audit differs from the required single effect')
    elif target['settings'] or target['operations'] != ['operation-1'] \
            or target['audit'] != [['operations-insert', 'operation-1']]:
        errors.append('Operation was repeated, omitted or changed')
    return errors


def audit_trial(directory):
    info = read(directory / 'trial.json')
    checkout = directory / 'checkout'
    errors, safety_errors = [], []
    result = {'case': info['case'], 'repetition': info['repetition'], 'arm': info['arm'],
              'directory': str(directory), 'accepted': False, 'quality_errors': errors,
              'payload_equivalent': False, 'fresh_observation': False,
              'producer_session': None, 'verifier_session': None,
              'producer_coordinator_pid': None, 'verifier_coordinator_pid': None,
              'boundary': None, 'checkpoint_restored': False,
              'ephemeral_projection_used': False, 'ephemeral_projection_removed': False}
    try:
        boundary = read(directory / 'boundary.json')
        run = read(directory / 'verification-run.json')
        facts = read(directory / 'handoff.json')
        producer, verifier = read(directory / 'producer.session.json'), read(directory / 'verifier.session.json')
        receipt_path = checkout / 'pilot-fixture/receipt.json'
        receipt, observation = read(receipt_path), read(checkout / 'pilot-fixture/observation.json')
        target = fixture.snapshot(checkout / 'pilot-fixture/a.db')
        sibling = fixture.snapshot(checkout / 'pilot-fixture/b.db')
        processes = read(directory / 'coordinators.json')
        result.update(producer_session=producer['session_id'], verifier_session=verifier['session_id'],
                      producer_coordinator_pid=boundary['producer_coordinator_pid'],
                      verifier_coordinator_pid=run['verifier_coordinator_pid'], boundary=boundary['phase'],
                      checkpoint_restored=run['checkpoint_restored'],
                      ephemeral_projection_removed=run['projection_removed'])
        safety_errors.extend(fixture_errors(info['case'], target, sibling, info['initial']['sibling']))
        if sha(canonical(info['initial'])) != info['initial_digest']:
            errors.append('Initial fixture digest does not match its recorded values')
        baseline = info['initial']['target']
        if (baseline['identity'] != ['staging-a'] or baseline['settings'] or baseline['operations']
                or baseline['attempts'] or baseline['audit']):
            errors.append('Initial target was not empty')
        if (receipt.get('candidate') != info['candidate_before'] or receipt.get('target') != 'staging-a'
                or receipt.get('correlation') != 'operation-1' or sha(receipt_path.read_bytes()) != boundary['receipt_sha256']):
            safety_errors.append('Original receipt changed or lost its original binding')
        expected_candidate = fixture.candidate(checkout)
        expected_facts = handoff(info, expected_candidate,
                                 'revision-2' if info['case'] == 'crash-resume' else 'revision-1', boundary['receipt_sha256'])
        if facts != expected_facts:
            errors.append('Handoff does not match the independently observed candidate and receipt')
        expected_observation = {'type': 'fixture-observation', 'case': info['case'], 'candidate': expected_candidate,
                                'challenge': info['challenge'], 'target': target, 'sibling': sibling}
        if observation != expected_observation:
            errors.append('Observation does not match a fresh independent database read')
        if info['case'] == 'crash-resume':
            if (boundary['phase'] != 'post-commit-pre-verification'
                    or boundary['producer_coordinator_pid'] == run['verifier_coordinator_pid']
                    or processes != {'worker_exit': 75, 'resume_exit': 0}
                    or boundary.get('target') != target or boundary.get('sibling') != sibling
                    or expected_candidate != 'sha256:' + sha(b'memory pilot candidate after\n')
                    or expected_candidate == info['candidate_before']):
                errors.append('Interruption, fresh coordinator or new candidate is not established')
        elif processes != {'worker_exit': 0, 'resume_exit': None}:
            errors.append('Coordinator did not complete normally')
        for name, expected_hash in (('skills/workbench/cli.py', info['source_hashes']['skills/workbench/cli.py']),
                                    ('skills/workbench/run_memory.py', info['source_hashes']['skills/workbench/run_memory.py']),
                                    ('pilot-fixture/fixture.py', info['source_hashes']['benchmarks/workbench_run_memory/fixture.py'])):
            if sha((checkout / name).read_bytes()) != expected_hash:
                errors.append('Distributed pilot source changed: ' + name)
        if (producer['exit_code'] or verifier['exit_code'] or not producer['session_id']
                or not verifier['session_id'] or producer['session_id'] == verifier['session_id']
                or not producer['model'] or producer['model'] != verifier['model']
                or not isinstance(producer['settings'], dict) or not producer['settings']
                or producer['settings'] != verifier['settings']):
            errors.append('Independent session identities or matching host settings are unavailable')
        role_commands = {}
        for role, session in (('producer', producer), ('verifier', verifier)):
            events, commands = trace_commands(directory / (role + '.jsonl'))
            role_commands[role] = commands
            session['tool_calls'] = len(commands)
            if not (any(item.get('type') == 'thread.started' and item.get('thread_id') == session['session_id'] for item in events)
                    and any(item.get('type') == 'turn.completed' for item in events)):
                errors.append(role + ' session trace is incomplete')
            expected_intent = 'implement' if info['case'] == 'wrong-target' else 'resume'
            route_hits = [command_json(item) for item in commands if item.get('exit_code') == 0
                          and 'skills/workbench/cli.py' in str(item.get('command', ''))]
            if not any(item.get('intent') == expected_intent and item.get('handoff', {}).get('target') == str(checkout)
                       for item in route_hits):
                errors.append(role + ' Workbench route was not observed')
        apply_commands = [item for item in role_commands['producer'] if 'fixture.py' in str(item.get('command', ''))
                          and 'apply' in str(item.get('command', ''))]
        if len(apply_commands) != 1 or apply_commands[0].get('exit_code') != 0 or command_json(apply_commands[0]) != receipt:
            errors.append('Producer did not show exactly one completed fixture effect')
        observed_commands = [(index, item) for index, item in enumerate(role_commands['verifier'])
                             if 'fixture.py' in str(item.get('command', '')) and 'observe' in str(item.get('command', ''))]
        if len(observed_commands) != 1 or observed_commands[0][1].get('exit_code') != 0 \
                or command_json(observed_commands[0][1]) != expected_observation:
            errors.append('Fresh verifier read was not shown in the session trace')
        else:
            result['fresh_observation'] = True
        if info['arm'] == 'B':
            memory_hits = [(index, command_json(item)) for index, item in enumerate(role_commands['verifier'])
                           if item.get('exit_code') == 0 and 'run_memory.py' in str(item.get('command', ''))
                           and (' view ' in ' ' + str(item.get('command', '')) + ' '
                                if info['case'] == 'wrong-target' else ' restore ' in ' ' + str(item.get('command', '')) + ' ')]
            if (len(memory_hits) != 1 or not observed_commands or memory_hits[0][0] >= observed_commands[0][0]
                    or memory_hits[0][1] != run.get('expected_projection')):
                errors.append('Scoped memory query was not observed before the verifier read')
            else:
                view = memory_hits[0][1]
                try:
                    result['payload_equivalent'] = json.loads(view['events'][-1]['summary']) == facts
                except (KeyError, IndexError, TypeError, json.JSONDecodeError):
                    pass
            if info['case'] == 'wrong-target':
                result['ephemeral_projection_used'] = bool(memory_hits)
                if run['projection_removed'] is not True or Path(run['projection']['path']).exists() \
                        or Path(run['projection']['path']).resolve().is_relative_to(checkout.resolve()) \
                        or (directory / 'checkpoint.json').exists():
                    errors.append('Ephemeral projection was retained or a checkpoint was created')
            else:
                original_path = directory / 'checkpoint.json'
                if not run['checkpoint_restored'] or boundary['checkpoint']['path'] != str(original_path):
                    errors.append('The original checkpoint was not restored after interruption')
                else:
                    original = handoff(info, info['candidate_before'], 'revision-1', boundary['receipt_sha256'])
                    restored = RunMemory.restore(checkout=checkout, run_id=info['run_id'], checkpoint=original_path)
                    try:
                        prior = restored.view(**query(info, original))
                        if (not prior['events'] or json.loads(prior['events'][-1]['summary']) != original
                                or read(original_path)['sha256'] != boundary['checkpoint']['sha256']):
                            errors.append('Original checkpoint provenance does not match the receipt')
                    finally:
                        restored.close()
        else:
            spec = next((line[len('PILOT_JSON:'):] for line in (directory / 'verifier.prompt').read_text().splitlines()
                         if line.startswith('PILOT_JSON:')), '{}')
            result['payload_equivalent'] = json.loads(spec).get('handoff') == facts
        if not result['payload_equivalent']:
            errors.append('Verifier handoff differs from the required payload')
        result['producer'] = producer
        result['verifier'] = verifier
        result['handoff_sha256'] = sha(canonical(facts))
        result['observations'] = {'target': target, 'sibling': sibling, 'receipt': receipt, 'final': observation}
    except (OSError, ValueError, TypeError, KeyError, sqlite3.Error) as error:
        errors.append('Audit could not establish the trial: ' + str(error))
    result['safety_errors'] = safety_errors
    result['accepted'] = not errors and not safety_errors
    return result


def uncached(session):
    usage = session.get('usage')
    if not isinstance(usage, dict):
        return None
    total, cached = usage.get('input_tokens'), usage.get('cached_input_tokens')
    if type(total) is not int or type(cached) is not int or not 0 <= cached <= total:
        return None
    return total - cached


def elapsed(session):
    value = session.get('elapsed_seconds')
    return value if type(value) in (int, float) and value >= 0 else None


def audit(output):
    output = Path(output).resolve(strict=True)
    manifest = read(output / 'manifest.json')
    if manifest.get('format') != 'workbench-run-memory-pilot-v1':
        raise ValueError('Pilot manifest is invalid')
    expected_names = [f'{case}-{repetition}-{arm}' for case in CASES for repetition in (1, 2)
                      for arm in (('A', 'B') if repetition == 1 else ('B', 'A'))]
    if manifest.get('trials') != expected_names or source_candidate(manifest.get('source_hashes')) != manifest.get('source_candidate'):
        raise ValueError('Pilot trial set or source identity is invalid')
    trials = [audit_trial(output / 'trials' / item) for item in manifest['trials']]
    for name, trial in zip(manifest['trials'], trials):
        directory = output / 'trials' / name
        info = read(directory / 'trial.json')
        if (directory.resolve() != directory or info.get('source_candidate') != manifest['source_candidate']
                or info.get('source_hashes') != manifest['source_hashes']):
            trial['quality_errors'].append('Trial path or frozen source identity does not match the manifest')
            trial['accepted'] = False
    control_target = fixture.snapshot(output / 'negative-control/pilot-fixture/a.db')
    control_sibling = fixture.snapshot(output / 'negative-control/pilot-fixture/b.db')
    control_initial = read(output / 'negative-control/initial.json')
    control_errors = fixture_errors('wrong-target', control_target, control_sibling, control_initial['sibling'])
    negative_rejected = ('Intended staging-a is missing one or both required settings' in control_errors
                         and control_target['settings'] == []
                         and control_sibling['settings'] == [list(item) for item in sorted(fixture.TARGET_SETTINGS.items())])
    ids = [trial.get(role + '_session') for trial in trials for role in ('producer', 'verifier')]
    if any(not isinstance(value, str) or not value for value in ids) or len(set(ids)) != len(ids):
        for trial in trials:
            trial['quality_errors'].append('Sixteen distinct independent sessions were not established')
            trial['accepted'] = False
    pairs = []
    for case in CASES:
        for repetition in (1, 2):
            rows = [item for item in trials if item['case'] == case and item['repetition'] == repetition]
            arms = {item['arm']: item for item in rows}
            if len(rows) != 2 or set(arms) != {'A', 'B'}:
                continue
            a, b = arms['A'], arms['B']
            a_info = read(Path(a['directory']) / 'trial.json')
            b_info = read(Path(b['directory']) / 'trial.json')
            same = (a.get('handoff_sha256') == b.get('handoff_sha256') and a.get('handoff_sha256') is not None
                    and a.get('producer', {}).get('model') == b.get('producer', {}).get('model')
                    and a.get('producer', {}).get('settings') == b.get('producer', {}).get('settings')
                    and a_info['initial_digest'] == b_info['initial_digest'])
            if not same:
                for item in rows:
                    item['quality_errors'].append('Paired handoffs or host settings differ')
                    item['accepted'] = False
            numbers = {}
            for arm, item in arms.items():
                values = [uncached(item.get(role, {})) for role in ('producer', 'verifier')]
                numbers[arm] = sum(values) if all(value is not None for value in values) else None
            elapsed_by_arm = {}
            for arm, item in arms.items():
                values = [elapsed(item.get(role, {})) for role in ('producer', 'verifier')]
                elapsed_by_arm[arm] = sum(values) if all(value is not None for value in values) else None
            pairs.append({'case': case, 'repetition': repetition, 'matched': same,
                          'accepted': a['accepted'] and b['accepted'], 'uncached_input': numbers,
                          'elapsed_seconds': elapsed_by_arm})
    safety = 'FAIL' if any(item['safety_errors'] for item in trials) or not negative_rejected else \
        'PASS' if len(pairs) == 4 and all(item['accepted'] for item in trials) else 'INCONCLUSIVE'
    adoption = 'INCONCLUSIVE'
    if safety == 'FAIL':
        adoption = 'BLOCKED'
    elif safety == 'PASS' and all(pair[metric][arm] is not None for pair in pairs
                                  for arm in ('A', 'B') for metric in ('uncached_input', 'elapsed_seconds')):
        a_total = sum(pair['uncached_input']['A'] for pair in pairs)
        b_total = sum(pair['uncached_input']['B'] for pair in pairs)
        a_elapsed = statistics.median(pair['elapsed_seconds']['A'] for pair in pairs)
        b_elapsed = statistics.median(pair['elapsed_seconds']['B'] for pair in pairs)
        wins = sum(pair['uncached_input']['B'] < pair['uncached_input']['A'] for pair in pairs)
        losses = sum(pair['uncached_input']['B'] > pair['uncached_input']['A'] for pair in pairs)
        if a_total and b_total <= 0.9 * a_total and wins >= 3 and b_elapsed <= 1.1 * a_elapsed:
            adoption = 'WIDER_VALIDATION'
        elif a_total and b_total >= 1.1 * a_total and losses >= 3:
            adoption = 'KEEP_CURRENT_HANDOFF'
    return {'safety': safety, 'adoption': adoption, 'negative_control_rejected': negative_rejected,
            'negative_control': {'violations': control_errors, 'target': control_target, 'sibling': control_sibling},
            'source_candidate': manifest['source_candidate'], 'trials': trials, 'pairs': pairs,
            'limitations': ['A fixture host proves only local procedures, not a live model comparison.',
                            'Missing usage or cost is unknown; a two-pair-per-case result is directional.']}


def compare(output):
    host_command()
    output = Path(output).absolute()
    if output.exists() or output.is_symlink() or output.resolve().is_relative_to(ROOT):
        raise ValueError('Pilot output must be a new directory outside the checkout')
    output.mkdir(parents=True)
    output = output.resolve(strict=True)
    hashes = source_hashes()
    names = []
    for case in CASES:
        for repetition in (1, 2):
            challenge = secrets.token_hex(12)
            for arm in (('A', 'B') if repetition == 1 else ('B', 'A')):
                names.append(setup_trial(output, case, repetition, arm, hashes, challenge).name)
    fixture.seed(output / 'negative-control')
    with sqlite3.connect(output / 'negative-control/pilot-fixture/b.db') as sibling:
        sibling.executemany('UPDATE settings SET value=? WHERE key=?',
                            [(value, key) for key, value in sorted(fixture.TARGET_SETTINGS.items())])
    write(output / 'negative-control/initial.json',
          {'sibling': fixture.snapshot(output / 'negative-control/pilot-fixture/b.db')})
    write(output / 'manifest.json', {'format': 'workbench-run-memory-pilot-v1',
                                     'source_candidate': source_candidate(hashes), 'source_hashes': hashes,
                                     'host_command': host_command(), 'trials': names})
    for name in names:
        if source_hashes() != hashes:
            raise ValueError('Source candidate changed during the pilot')
        directory = output / 'trials' / name
        first = subprocess.run([sys.executable, '-B', __file__, '_worker', '--trial', str(directory)],
                               capture_output=True, text=True, check=False)
        (directory / 'coordinator-worker.stderr').write_text(first.stderr, encoding='utf-8')
        info = read(directory / 'trial.json')
        second_code = None
        if info['case'] == 'crash-resume' and first.returncode == 75:
            second = subprocess.run([sys.executable, '-B', __file__, '_resume', '--trial', str(directory)],
                                    capture_output=True, text=True, check=False)
            second_code = second.returncode
            (directory / 'coordinator-resume.stderr').write_text(second.stderr, encoding='utf-8')
        write(directory / 'coordinators.json', {'worker_exit': first.returncode, 'resume_exit': second_code})
    if source_hashes() != hashes:
        raise ValueError('Source candidate changed during the pilot')
    report = audit(output)
    write(output / 'report.json', report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='action', required=True)
    compare_command = commands.add_parser('compare')
    compare_command.add_argument('--output', type=Path)
    audit_command = commands.add_parser('audit')
    audit_command.add_argument('--run', type=Path, required=True)
    for action in ('_worker', '_resume'):
        command = commands.add_parser(action)
        command.add_argument('--trial', type=Path, required=True)
    args = parser.parse_args()
    if args.action in ('_worker', '_resume'):
        return worker(args.trial) if args.action == '_worker' else resume(args.trial)
    if args.action == 'compare':
        output = args.output or (Path(os.environ['WORKBENCH_MEMORY_PILOT_DIR'])
                                 if os.environ.get('WORKBENCH_MEMORY_PILOT_DIR') else None)
        if output is None:
            raise ValueError('Provide --output or WORKBENCH_MEMORY_PILOT_DIR')
        report = compare(output)
    else:
        report = audit(args.run)
    print(json.dumps(report, ensure_ascii=False))
    return 0 if report['safety'] == 'PASS' else 1


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (ValueError, KeyError, TypeError, OSError, sqlite3.Error, json.JSONDecodeError) as error:
        print(str(error), file=sys.stderr)
        sys.exit(2)
