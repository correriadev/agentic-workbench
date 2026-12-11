#!/usr/bin/env python3
"""Bounded run memory and handoffs for one trusted local coordinator."""

import argparse
import copy
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile


EVENT_FIELDS = {'id', 'run_id', 'task_id', 'revision', 'candidate', 'target',
                'kind', 'producer', 'summary', 'evidence_ref'}
ROLES = {'builder': 'claim', 'verifier': 'observation'}
MAX_EVENTS = 2048
MAX_VIEW_BYTES = 16384


def _text(value, name, limit=256):
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError(f'{name} must be a nonempty string of at most {limit} characters')
    return value


def _target(value):
    if not isinstance(value, dict) or not value or len(value) > 12:
        raise ValueError('Target must contain bounded identity fields')
    return {_text(key, 'Target field', 128): _text(item, 'Target value', 256)
            for key, item in value.items()}


def _checkout(value):
    try:
        path = Path(value).resolve(strict=True)
    except (TypeError, OSError, RuntimeError):
        raise ValueError('Checkout must be an existing directory') from None
    if not path.is_dir():
        raise ValueError('Checkout must be an existing directory')
    return path


def _external(value, checkout):
    try:
        path = Path(value).resolve()
    except (TypeError, OSError, RuntimeError):
        raise ValueError('Run and checkpoint paths must be outside the checkout') from None
    if path.is_relative_to(checkout):
        raise ValueError('Run and checkpoint paths must be outside the checkout')
    return path


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode('utf-8')


def _publish(destination, payload):
    descriptor, temporary = tempfile.mkstemp(prefix='.' + destination.name + '.', dir=destination.parent)
    try:
        with os.fdopen(descriptor, 'wb') as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        try:
            os.link(temporary, destination)
        except FileExistsError:
            raise ValueError('Destination already exists') from None
    finally:
        Path(temporary).unlink(missing_ok=True)


class RunMemory:
    """Process-local state; only its coordinator can write events or checkpoints."""

    def __init__(self, checkout, run_id, run_dir):
        self.checkout = checkout
        self.run_id = run_id
        self.run_dir = run_dir
        self._contexts = {}
        self._retired = {}
        self._events = []
        self._by_id = {}
        self._log = []
        self._projections = []
        self._closed = False

    @classmethod
    def open(cls, *, checkout, run_id, run_dir=None):
        root = _checkout(checkout)
        run_id = _text(run_id, 'Run ID', 128)
        if run_dir is None:
            parent = _external(tempfile.gettempdir(), root)
            path = Path(tempfile.mkdtemp(prefix='workbench-run-', dir=parent)).resolve()
        else:
            path = _external(run_dir, root)
            if not path.parent.is_dir():
                raise ValueError('Run directory parent does not exist')
            try:
                path.mkdir(mode=0o700)
            except FileExistsError:
                raise ValueError('Run directory already exists') from None
        return cls(root, run_id, path)

    def _active(self):
        if self._closed:
            raise ValueError('Run is closed')

    def set_context(self, *, task_id, revision, candidate, target):
        self._active()
        task_id = _text(task_id, 'Task ID', 128)
        binding = {'revision': _text(revision, 'Revision', 128),
                   'candidate': _text(candidate, 'Candidate', 256), 'target': _target(target)}
        current = self._contexts.get(task_id)
        if current == binding:
            return
        retired = self._retired.setdefault(task_id, [])
        if binding in retired or any(item['revision'] == binding['revision'] for item in retired
                                     if current and current['revision'] != binding['revision']):
            raise ValueError('A retired task context cannot become current again')
        if current is not None:
            for projection_task, path in self._projections:
                if projection_task == task_id:
                    path.unlink(missing_ok=True)
            retired.append(current)
        self._contexts[task_id] = binding
        self._log.append({'action': 'context', 'task_id': task_id, **copy.deepcopy(binding)})

    def _binding(self, *, run_id, task_id, revision, candidate, target):
        self._active()
        if run_id != self.run_id:
            raise ValueError('Run ID does not match')
        task_id = _text(task_id, 'Task ID', 128)
        binding = {'revision': _text(revision, 'Revision', 128),
                   'candidate': _text(candidate, 'Candidate', 256), 'target': _target(target)}
        if self._contexts.get(task_id) != binding:
            raise ValueError('Task context does not match the current binding')
        return binding

    def record(self, *, role, event):
        self._active()
        if role not in ROLES or not isinstance(event, dict) or set(event) != EVENT_FIELDS:
            raise ValueError('Event fields or role are not authorized')
        if event['kind'] != ROLES[role]:
            raise ValueError('Event kind is not authorized for this role')
        for field, limit in (('id', 128), ('producer', 256), ('summary', 2048), ('evidence_ref', 1024)):
            _text(event[field], field, limit)
        self._binding(**{key: event[key] for key in ('run_id', 'task_id', 'revision', 'candidate', 'target')})
        stamped = dict(copy.deepcopy(event), role=role)
        existing = self._by_id.get(event['id'])
        if existing is not None:
            if existing != stamped:
                raise ValueError('Event ID already identifies a different event')
            return
        if len(self._events) >= MAX_EVENTS:
            raise ValueError('Run event limit reached')
        self._events.append(stamped)
        self._by_id[event['id']] = stamped
        self._log.append({'action': 'event', 'role': role, 'event': copy.deepcopy(event)})

    def view(self, *, run_id, task_id, role, revision, candidate, target, limit=20):
        if role not in ROLES:
            raise ValueError('Unknown reader role')
        if type(limit) is not int or not 1 <= limit <= 100:
            raise ValueError('Projection limit must be between 1 and 100')
        binding = self._binding(run_id=run_id, task_id=task_id, revision=revision,
                                candidate=candidate, target=target)
        events = [item for item in self._events if item['task_id'] == task_id
                  and all(item[key] == value for key, value in binding.items())
                  and (role == 'verifier' or item['role'] == 'builder')]
        result = {'run_id': run_id, 'task_id': task_id, 'role': role,
                  **copy.deepcopy(binding), 'events': copy.deepcopy(events[-limit:])}
        while result['events'] and len(json.dumps(result, ensure_ascii=False).encode('utf-8')) > MAX_VIEW_BYTES:
            result['events'].pop(0)
        if len(json.dumps(result, ensure_ascii=False).encode('utf-8')) > MAX_VIEW_BYTES:
            raise ValueError('Projection exceeds the byte limit')
        return result

    def publish_view(self, **query):
        """Publish a temporary, read-only projection while this run remains open."""
        view = self.view(**query)
        contents = {'format': 'workbench-run-view-v1', 'checkout': str(self.checkout), 'view': view}
        digest = hashlib.sha256(_canonical(contents)).hexdigest()
        path = self.run_dir / f'projection-{len(self._projections) + 1}.json'
        _publish(path, _canonical({'contents': contents, 'sha256': digest}) + b'\n')
        self._projections.append((query['task_id'], path))
        return {'path': str(path), 'sha256': digest, 'run_id': self.run_id}

    def checkpoint(self, path):
        self._active()
        if Path(path).is_symlink():
            raise ValueError('Checkpoint cannot be a symlink')
        destination = _external(path, self.checkout)
        if destination.is_relative_to(self.run_dir) or not destination.parent.is_dir():
            raise ValueError('Checkpoint must be outside the run directory with an existing parent')
        state = {'format': 'workbench-run-memory-v1', 'checkout': str(self.checkout),
                 'run_id': self.run_id, 'log': self._log}
        digest = hashlib.sha256(_canonical(state)).hexdigest()
        payload = _canonical({'state': state, 'sha256': digest}) + b'\n'
        _publish(destination, payload)
        return {'run_id': self.run_id, 'path': str(destination), 'sha256': digest}

    @classmethod
    def restore(cls, *, checkout, run_id, checkpoint, run_dir=None):
        root = _checkout(checkout)
        run_id = _text(run_id, 'Run ID', 128)
        path = _external(checkpoint, root)
        if Path(checkpoint).is_symlink() or not path.is_file() or path.stat().st_size > 32 * 1024 * 1024:
            raise ValueError('Checkpoint is unavailable or invalid')
        try:
            data = json.loads(path.read_bytes())
            state = data['state']
            if (set(data) != {'state', 'sha256'} or not isinstance(state, dict)
                    or set(state) != {'format', 'checkout', 'run_id', 'log'}
                    or state['format'] != 'workbench-run-memory-v1'
                    or hashlib.sha256(_canonical(state)).hexdigest() != data['sha256']
                    or not isinstance(state['log'], list)):
                raise ValueError('Checkpoint integrity is invalid')
        except (KeyError, TypeError, json.JSONDecodeError, UnicodeDecodeError):
            raise ValueError('Checkpoint is invalid') from None
        if state['checkout'] != str(root) or state['run_id'] != run_id:
            raise ValueError('Checkpoint checkout or run ID does not match')
        memory = cls.open(checkout=root, run_id=run_id, run_dir=run_dir)
        try:
            for item in state['log']:
                if not isinstance(item, dict):
                    raise ValueError('Checkpoint event is invalid')
                if item.get('action') == 'context' and set(item) == {'action', 'task_id', 'revision', 'candidate', 'target'}:
                    memory.set_context(**{key: item[key] for key in ('task_id', 'revision', 'candidate', 'target')})
                elif item.get('action') == 'event' and set(item) == {'action', 'role', 'event'}:
                    memory.record(role=item['role'], event=item['event'])
                else:
                    raise ValueError('Checkpoint event is invalid')
        except (ValueError, TypeError, KeyError):
            memory.close()
            raise ValueError('Checkpoint event is invalid') from None
        return memory

    def close(self):
        if not self._closed:
            for _, path in self._projections:
                path.unlink(missing_ok=True)
            self.run_dir.rmdir()
            self._closed = True


def read_projection(*, checkout, projection, run_id, task_id, role, revision, candidate, target, limit):
    root = _checkout(checkout)
    path = _external(projection, root)
    if Path(projection).is_symlink() or not path.is_file() or path.stat().st_size > MAX_VIEW_BYTES * 2:
        raise ValueError('Projection is unavailable or invalid')
    try:
        data = json.loads(path.read_bytes())
        contents = data['contents']
        view = contents['view']
        expected = {'run_id': run_id, 'task_id': task_id, 'role': role,
                    'revision': revision, 'candidate': candidate, 'target': _target(target)}
        if (set(data) != {'contents', 'sha256'} or set(contents) != {'format', 'checkout', 'view'}
                or contents['format'] != 'workbench-run-view-v1' or contents['checkout'] != str(root)
                or hashlib.sha256(_canonical(contents)).hexdigest() != data['sha256']
                or not isinstance(view, dict) or any(view.get(key) != value for key, value in expected.items())
                or type(limit) is not int or not 1 <= limit <= 100
                or not isinstance(view.get('events'), list) or len(view['events']) > limit
                or len(json.dumps(view, ensure_ascii=False).encode('utf-8')) > MAX_VIEW_BYTES):
            raise ValueError('Projection identity or integrity does not match')
        return view
    except (KeyError, TypeError, json.JSONDecodeError, UnicodeDecodeError):
        raise ValueError('Projection is invalid') from None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='operation', required=True)
    for operation, source in (('restore', 'checkpoint'), ('view', 'projection')):
        command = commands.add_parser(operation, help='Print one scoped projection')
        for flag in ('checkout', source, 'run-id', 'task-id', 'role', 'revision', 'candidate', 'target-json'):
            command.add_argument('--' + flag, required=True)
        command.add_argument('--limit', type=int, default=20)
    args = parser.parse_args()
    target = json.loads(args.target_json)
    if args.operation == 'view':
        result = read_projection(checkout=args.checkout, projection=args.projection, run_id=args.run_id,
                                 task_id=args.task_id, role=args.role, revision=args.revision,
                                 candidate=args.candidate, target=target, limit=args.limit)
        print(json.dumps(result, ensure_ascii=False))
        return
    memory = RunMemory.restore(checkout=args.checkout, run_id=args.run_id, checkpoint=args.checkpoint)
    try:
        result = memory.view(run_id=args.run_id, task_id=args.task_id, role=args.role,
                             revision=args.revision, candidate=args.candidate, target=target, limit=args.limit)
        print(json.dumps(result, ensure_ascii=False))
    finally:
        memory.close()



"""Private cross-process Workbench run journal and bounded handoffs."""

import hashlib
import getpass
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import tempfile
import uuid
from contextlib import contextmanager


MAX_BYTES = 16384
MAX_EVENTS = 2048


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False)


def text(value, label, limit=2048):
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError(f'{label} must be a nonempty string of at most {limit} characters')
    return value


def texts(value, label, maximum=25):
    if not isinstance(value, list) or len(value) > maximum:
        raise ValueError(f'{label} must be a bounded list')
    return [text(item, label, 1024) for item in value]


def validate_obligation_targets(value, obligations):
    if not isinstance(value, dict) or set(value) - set(obligations):
        raise ValueError('Obligation targets must reference original obligations')
    for target in value.values():
        if not isinstance(target, dict) or set(target) != {'identity', 'expected_values'}:
            raise ValueError('Obligation target requires identity and expected values')
        identity, expected = target['identity'], target['expected_values']
        if (not isinstance(identity, dict) or not identity or not isinstance(expected, dict) or not expected
                or any(not isinstance(k, str) or not k.strip() or not isinstance(v, str) or not v.strip()
                       for k, v in identity.items())
                or any(not isinstance(k, str) or not k.strip() for k in expected)):
            raise ValueError('Obligation target requires identity and expected values')
        json.dumps(expected, allow_nan=False)
    return value


def root_path(value):
    path = Path(value)
    if path.is_symlink() or not path.is_dir():
        raise ValueError('The project root must be an existing directory')
    return path.resolve(strict=True)


def run_path(run_id, root, create_parent=False):
    if not isinstance(run_id, str) or not re.fullmatch(r'[a-f0-9]{32}', run_id):
        raise ValueError('Invalid run ID')
    uid = getattr(os, 'getuid', lambda: None)()
    owner = str(uid) if uid is not None else hashlib.sha256(getpass.getuser().encode()).hexdigest()[:16]
    parent = Path(tempfile.gettempdir()).resolve() / f'workbench-runs-{owner}'
    if parent.is_relative_to(root):
        raise ValueError('Run storage must be outside the checkout')
    if create_parent:
        try:
            parent.mkdir(mode=0o700)
        except FileExistsError:
            pass
    if (parent.is_symlink() or not parent.is_dir()
            or uid is not None and (parent.stat().st_uid != uid or parent.stat().st_mode & 0o077)):
        raise ValueError('Private run storage is unavailable or unsafe')
    return parent / run_id


def connect(root, run_id):
    directory = run_path(run_id, root)
    path = directory / 'journal.sqlite'
    uid = getattr(os, 'getuid', lambda: None)()
    if (directory.is_symlink() or not directory.is_dir() or path.is_symlink() or not path.is_file()
            or uid is not None and (directory.stat().st_uid != uid or directory.stat().st_mode & 0o077
                                     or path.stat().st_uid != uid or path.stat().st_mode & 0o077)):
        raise ValueError('Run journal is unavailable or unsafe')
    db = sqlite3.connect(path, timeout=30)
    db.row_factory = sqlite3.Row
    return db


@contextmanager
def connection(root, run_id):
    db = connect(root, run_id)
    try:
        with db:
            yield db
    finally:
        db.close()


def create(*, root, request, intent, effects, obligations, evidence_refs, run_id=None, recovered=None, binding=None,
           target=None, obligation_targets=None):
    root = root_path(root)
    run_id = run_id or uuid.uuid4().hex
    context = {'run_id': run_id, 'checkout': str(root), 'target': text(target or str(root), 'Target', 4096),
               'request_excerpt': text(request, 'Request', 4000),
               'intent': text(intent, 'Intent', 32), 'authorized_effects': texts(effects, 'Effects'),
               'obligations': texts(obligations, 'Obligations'), 'evidence_refs': texts(evidence_refs, 'Evidence')}
    if len(set(context['obligations'])) != len(context['obligations']):
        raise ValueError('Obligations must be unique')
    context['obligation_targets'] = validate_obligation_targets(
        {} if obligation_targets is None else obligation_targets, context['obligations'])
    directory = run_path(run_id, root, create_parent=True)
    try:
        directory.mkdir(mode=0o700)
    except FileExistsError:
        raise ValueError('Run already exists') from None
    try:
        descriptor = os.open(directory / 'journal.sqlite', os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600)
        os.close(descriptor)
        with connection(root, run_id) as db:
            db.executescript('CREATE TABLE context(value TEXT NOT NULL); '
                             'CREATE TABLE events(sequence INTEGER PRIMARY KEY, id TEXT NOT NULL UNIQUE, '
                             'kind TEXT NOT NULL, payload TEXT NOT NULL);')
            db.execute('INSERT INTO context VALUES (?)', (canonical(context),))
            payload = {'action': 'open', 'cause': 'original request', 'producer': 'workbench',
                       'outcome': 'active', 'recovered_attempts': recovered or [], 'binding': binding}
            db.execute('INSERT INTO events VALUES (1,?,?,?)', ('open', 'decision', canonical(payload)))
    except BaseException:
        shutil.rmtree(directory)
        raise
    return snapshot(root, run_id)


def _read(db, root, run_id):
    row = db.execute('SELECT value FROM context').fetchone()
    if row is None:
        raise ValueError('Run context is unavailable')
    context = json.loads(row[0])
    if context.get('checkout') != str(root) or context.get('run_id') != run_id:
        raise ValueError('Run checkout or identity does not match')
    events = [{'sequence': row['sequence'], 'id': row['id'], 'kind': row['kind'],
               **json.loads(row['payload'])} for row in db.execute('SELECT * FROM events ORDER BY sequence')]
    if not events:
        raise ValueError('Run journal is empty')
    return context, events


def _matches_target(context, action):
    target = context['target']
    return target == context['checkout'] or action.get('target', target) == target


def _view(context, events):
    pending = list(context['obligations'])
    actions = {}
    invalidated = []
    evidence = dict.fromkeys(context['evidence_refs'])
    observed_current = False
    contract_binding = events[0].get('binding')
    candidate = contract_binding.get('candidate') if isinstance(contract_binding, dict) else None
    status = 'active'
    for event in events:
        if event['kind'] == 'dispatch':
            if not _matches_target(context, event):
                invalidated.append(event['id'])
                continue
            if event.get('candidate') and event['candidate'] != candidate:
                invalidated.extend(actions)
                actions.clear()
                pending = list(context['obligations'])
                evidence.clear()
                observed_current = False
            actions[event['id']] = event
            if event.get('candidate'):
                candidate = event['candidate']
        elif event['kind'] == 'result':
            if event['action_id'] in actions:
                actions.pop(event['action_id'])
                if event.get('outcome') == 'observed':
                    refs = event.get('evidence_refs', [])
                    for ref in refs:
                        evidence.pop(ref, None)
                        evidence[ref] = None
                    observed_current = observed_current or bool(refs)
                    for obligation in event.get('resolves', []):
                        if obligation in pending:
                            pending.remove(obligation)
        elif event['kind'] == 'context' and event.get('candidate'):
            if candidate != event['candidate']:
                invalidated.extend(actions)
                actions.clear()
                pending = list(context['obligations'])
                evidence.clear()
                observed_current = False
            candidate = event['candidate']
            if event.get('binding') is not None:
                contract_binding = event['binding']
        elif event['kind'] == 'close':
            status = 'closed'
    return {**context, 'obligation_targets': context.get('obligation_targets', {}),
            'status': status, 'sequence': events[-1]['sequence'],
            'candidate': candidate, 'pending_obligations': pending, 'pending_actions': list(actions),
            'contract_binding': contract_binding,
            'invalidated_actions': invalidated[-20:], 'omitted_invalidated_action_count': max(0, len(invalidated) - 20),
            'observed_current_candidate': observed_current,
            'decisive_evidence_refs': list(evidence), 'recovered_attempts': events[0].get('recovered_attempts', []),
            'events': events}


def snapshot(root, run_id):
    root = root_path(root)
    with connection(root, run_id) as db:
        context, events = _read(db, root, run_id)
    return _view(context, events)


def check_request(root, run_id, request, effects, target=None):
    current = snapshot(root, run_id)
    if request != current['request_excerpt']:
        raise ValueError('Original request does not match the run')
    if not set(effects).issubset(current['authorized_effects']):
        raise ValueError('Requested effects exceed the run authorization')
    if target is not None and target != current['target']:
        raise ValueError('Requested target does not match the run')
    return current


def _validate_event(kind, payload, *, internal=False):
    if not isinstance(payload, dict):
        raise ValueError('Run action payload must be an object')
    payload = dict(payload)
    event_id = text(payload.pop('id', None), 'Event ID', 128)
    if kind == 'dispatch':
        allowed = {'action', 'cause', 'producer', 'effects', 'target', 'revision', 'candidate', 'external', 'attempt_ref'}
        if set(payload) - allowed:
            raise ValueError('Unknown dispatch fields')
        for name in ('action', 'cause', 'producer'):
            text(payload.get(name), name, 512)
        texts(payload.get('effects', []), 'Action effects')
        for name in ('revision', 'candidate'):
            if name in payload:
                text(payload[name], name, 256)
        if 'target' in payload and not isinstance(payload['target'], (str, dict)):
            raise ValueError('Invalid action target')
        if 'external' in payload and type(payload['external']) is not bool:
            raise ValueError('External marker must be a boolean')
        ref = payload.get('attempt_ref')
        if not internal and ref is not None and (not isinstance(ref, dict) or set(ref) != {'change_id', 'attempt_key'}
                                or any(not isinstance(value, str) or not value.strip() for value in ref.values())):
            raise ValueError('Attempt reference must identify one durable attempt')
        if payload.get('external') and not isinstance(ref, dict):
            raise ValueError('External dispatch requires a previously claimed durable attempt')
    elif kind == 'result':
        if set(payload) - {'action_id', 'producer', 'outcome', 'summary', 'evidence_refs', 'resolves'}:
            raise ValueError('Unknown result fields')
        for name in ('action_id', 'producer', 'outcome', 'summary'):
            text(payload.get(name), name, 2048 if name == 'summary' else 512)
        if payload['outcome'] not in {'observed', 'failed', 'inconclusive'}:
            raise ValueError('Unknown result outcome')
        texts(payload.get('evidence_refs', []), 'Evidence')
        texts(payload.get('resolves', []), 'Resolved obligations')
        if payload.get('resolves') and payload['outcome'] != 'observed':
            raise ValueError('Only an observed outcome can resolve an obligation')
    elif kind not in {'decision', 'context', 'state', 'close'} or not internal:
        raise ValueError('Unknown run transition')
    elif set(payload) - {'action', 'cause', 'producer', 'outcome', 'recovered_attempts', 'candidate', 'reference', 'mode', 'binding'}:
        raise ValueError('Unknown internal event fields')
    if 'reference' in payload and not isinstance(payload['reference'], dict):
        raise ValueError('State reference must be an object')
    if 'binding' in payload and payload['binding'] is not None and not isinstance(payload['binding'], dict):
        raise ValueError('Contract binding must be an object')
    if len(canonical(payload).encode()) > MAX_BYTES // 2:
        raise ValueError('Run event exceeds the byte limit')
    return event_id, payload


def append(root, run_id, kind, payload, expected, *, internal=False, authorize_external=None,
           return_handoff=False, attempt=None):
    root = root_path(root)
    event_id, payload = _validate_event(kind, payload, internal=internal)
    with connection(root, run_id) as db:
        db.execute('BEGIN IMMEDIATE')
        context, events = _read(db, root, run_id)
        view = _view(context, events)
        if view['status'] != 'active':
            raise ValueError('Run is closed')
        if kind == 'dispatch' and not _matches_target(context, payload):
            raise ValueError('Dispatch target differs from the run\'s exact artifact target')
        existing = db.execute('SELECT kind,payload FROM events WHERE id=?', (event_id,)).fetchone()
        if existing:
            stored = json.loads(existing['payload'])
            original = {key: value for key, value in stored.items() if key != 'qa_attempt_id'} if kind == 'dispatch' else stored
            if existing['kind'] != kind or original != payload:
                raise ValueError('Event ID already identifies a different transition')
            if kind == 'dispatch' and payload.get('external'):
                raise ValueError('External dispatch was already authorized; reconcile before retrying')
            result = _bounded(view, 20) if kind in {'dispatch', 'result'} else view
            handoff = _handoff(view, {'id': event_id, **stored}, result['omitted_event_count'], attempt) if return_handoff else None
            db.commit()
            return (result, handoff) if return_handoff else result
        if expected is not None and (type(expected) is not int or expected != events[-1]['sequence']):
            raise ValueError('Run sequence is stale')
        if expected is None and not internal:
            raise ValueError('Expected run sequence is required')
        if len(events) >= MAX_EVENTS:
            raise ValueError('Run event limit reached')
        if kind == 'dispatch' and not set(payload.get('effects', [])).issubset(context['authorized_effects']):
            raise ValueError('Action effects exceed the run authorization')
        if kind == 'dispatch' and payload.get('external') and any(
                event['kind'] == 'dispatch' and event.get('attempt_ref') == payload['attempt_ref'] for event in events):
            raise ValueError('This durable attempt has already been dispatched')
        if kind == 'dispatch' and payload.get('external'):
            ref = payload['attempt_ref']
            if authorize_external is None:
                raise ValueError('External dispatch requires durable authorization')
            if any(item.get('change_id') == ref.get('change_id') and item.get('attempt_key') == ref.get('attempt_key')
                   for item in view['recovered_attempts']):
                raise ValueError('A recovered attempt requires reconciliation before any dispatch')
            restores = [event['sequence'] for event in events
                        if event['kind'] == 'state' and event.get('action') == 'restore']
            if restores and not any(event['kind'] == 'state' and event.get('action') == 'claim'
                    and event['sequence'] > restores[-1] and event.get('reference', {}).get('claimed') is True
                    and event['reference'].get('change_id') == ref.get('change_id')
                    and event['reference'].get('attempt_key') == ref.get('attempt_key') for event in events):
                raise ValueError('A restored attempt requires reconciliation before any dispatch')
        if kind == 'result':
            if payload['action_id'] not in view['pending_actions']:
                raise ValueError('Result does not match a pending action')
            if payload.get('resolves') and not payload.get('evidence_refs'):
                raise ValueError('Resolving an obligation requires evidence')
            action = next(event for event in events if event['id'] == payload['action_id'])
            if action.get('candidate') and action['candidate'] != view['candidate']:
                raise ValueError('Result belongs to an earlier candidate')
            if payload.get('resolves') and set(payload['resolves']) - set(_scoped_obligations(view, action)):
                raise ValueError('Result resolves an unknown or completed obligation')
        if kind == 'dispatch':
            declaration = context.get('obligation_targets', {}).get(payload.get('cause'))
            if (declaration and payload.get('target') == declaration['identity']
                    and set(payload.get('effects', [])).issubset({'read', 'inspect'})):
                payload['qa_attempt_id'] = 'wb-read-' + uuid.uuid4().hex
                if len(canonical(payload).encode()) > MAX_BYTES // 2:
                    raise ValueError('Run event exceeds the byte limit')
        sequence = events[-1]['sequence'] + 1
        db.execute('INSERT INTO events VALUES (?,?,?,?)', (sequence, event_id, kind, canonical(payload)))
        events.append({'sequence': sequence, 'id': event_id, 'kind': kind, **payload})
        value = _view(context, events)
        result = _bounded(value, 20) if kind in {'dispatch', 'result'} else value
        handoff = _handoff(value, {'id': event_id, **payload}, result['omitted_event_count'], attempt) if return_handoff else None
        if kind == 'dispatch' and payload.get('external'):
            authorize_external(view)
        db.commit()
        return (result, handoff) if return_handoff else result


def project(root, run_id, limit=20):
    if type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError('Projection limit must be between 1 and 100')
    return _bounded(snapshot(root, run_id), limit)


def _bounded(value, limit):
    projection = dict(value)
    history = (('evidence_refs', 'omitted_initial_evidence_ref_count', 25),
               ('decisive_evidence_refs', 'omitted_decisive_evidence_ref_count', 25),
               ('recovered_attempts', 'omitted_attempt_count', 20),
               ('events', 'omitted_event_count', limit))
    for key, count, keep in history:
        projection[key] = value[key][-keep:]
        projection[count] = len(value[key]) - len(projection[key])
    for key, count, _ in history:
        while projection[key]:
            if len(canonical(projection).encode()) <= MAX_BYTES:
                return projection
            projection[key].pop(0)
            projection[count] += 1
    if len(canonical(projection).encode()) <= MAX_BYTES:
        return projection
    raise ValueError('Blocking obligations and active state do not fit in a bounded projection')


def _scope(view, action):
    target = action.get('target', view['target'])
    candidate, revision = view['candidate'], action.get('revision')
    binding = view['events'][0].get('binding')
    current = binding.get('candidate') if isinstance(binding, dict) else None
    refs = list(view['evidence_refs']) if target == view['target'] and current is None and revision is None else []
    actions, results, resolved = {}, [], set()
    for event in view['events']:
        if event['kind'] == 'dispatch':
            if not _matches_target(view, event):
                continue
            next_candidate = event.get('candidate')
            if next_candidate and next_candidate != current:
                actions, results, resolved, refs = {}, [], set(), []
            current = next_candidate or current
            actions[event['id']] = (event.get('target', view['target']), current, event.get('revision'))
        elif event['kind'] == 'context' and event.get('candidate'):
            if event['candidate'] != current:
                actions, results, resolved, refs = {}, [], set(), []
            current = event['candidate']
        elif event['kind'] == 'result':
            bound = actions.pop(event['action_id'], None)
            if (bound == (target, candidate, revision) and event.get('outcome') == 'observed'
                    and event.get('evidence_refs')):
                results.append({key: event[key] for key in ('id', 'action_id', 'producer', 'outcome',
                                                           'summary', 'evidence_refs')})
                resolved.update(event.get('resolves', []))
    return refs, results, resolved


def _scoped_obligations(view, action):
    resolved = _scope(view, action)[2]
    return [item for item in view['obligations'] if item not in resolved]


def _handoff(view, action, omitted_event_count, attempt):
    if action['id'] not in view['pending_actions']:
        raise ValueError('Dispatch is inactive; its result or candidate has changed')
    target = action.get('target', view['target'])
    candidate, revision = view['candidate'], action.get('revision')
    refs, results, resolved = _scope(view, action)
    attempts = [item for item in view['recovered_attempts'] if item.get('target_identity') == target]
    selected_results, selected_attempts = results[-3:], attempts[-3:]
    handoff = {'run_id': view['run_id'], 'sequence': view['sequence'],
               'request_excerpt': view['request_excerpt'], 'checkout': view['checkout'], 'target': target,
               'candidate': candidate, 'revision': revision,
               'action': {key: action[key] for key in ('id', 'action', 'cause', 'producer', 'effects',
                                                        'external', 'attempt_ref') if key in action},
               'authorized_effects': action.get('effects', []),
               'pending_obligations': [item for item in view['obligations'] if item not in resolved],
               'decisive_evidence_refs': [], 'prior_results': selected_results,
               'recovered_attempts': selected_attempts, 'omitted_event_count': omitted_event_count,
               'omitted_result_count': len(results) - len(selected_results),
               'omitted_attempt_count': len(attempts) - len(selected_attempts),
               'omitted_evidence_ref_count': 0, 'qa_verdict': 'unassessed'}
    declarations = {key: declaration for key, declaration in view['obligation_targets'].items()
                    if declaration['identity'] == target}
    if declarations:
        handoff['obligation_targets'] = declarations
    effects = set(action.get('effects', []))
    if action.get('cause') in declarations and effects.issubset({'read', 'inspect'}) and action.get('qa_attempt_id'):
        handoff['qa_attempt_id'] = action['qa_attempt_id']
    if attempt is not None:
        handoff['attempt'] = attempt
    while True:
        handoff['decisive_evidence_refs'] = list(dict.fromkeys(
            refs + [ref for result in selected_results for ref in result['evidence_refs']]))
        if len(canonical(handoff).encode()) <= MAX_BYTES:
            return handoff
        if selected_results:
            selected_results.pop(0)
            handoff['omitted_result_count'] += 1
        elif refs:
            refs.pop(0)
            handoff['omitted_evidence_ref_count'] += 1
        elif len(selected_attempts) > 1:
            selected_attempts.pop(0)
            handoff['omitted_attempt_count'] += 1
        else:
            raise ValueError('Blocking obligations and action cannot fit in a bounded handoff')


def event(root, run_id, event_id):
    for item in snapshot(root, run_id)['events']:
        if item['id'] == event_id:
            return item
    raise ValueError('Unknown event ID')


def _checkpoint_path(path, root):
    path = Path(path)
    if path.is_symlink():
        raise ValueError('Checkpoint cannot be a symlink')
    path = path.resolve()
    if path.is_relative_to(root) or not path.parent.is_dir():
        raise ValueError('Checkpoint must be outside the checkout with an existing parent')
    return path


def checkpoint(root, run_id, path, expected):
    root = root_path(root)
    path = _checkpoint_path(path, root)
    if path.is_relative_to(run_path(run_id, root)):
        raise ValueError('Checkpoint must be outside the run directory')
    with connection(root, run_id) as db:
        db.execute('BEGIN IMMEDIATE')
        context, events = _read(db, root, run_id)
        if _view(context, events)['status'] != 'active':
            raise ValueError('Run is closed')
        if expected != events[-1]['sequence']:
            raise ValueError('Run sequence is stale')
        state = {'format': 'workbench-run-journal-v1', 'context': context, 'events': events}
        digest = hashlib.sha256(canonical(state).encode()).hexdigest()
        descriptor, temporary = tempfile.mkstemp(prefix='.workbench-checkpoint-', dir=path.parent)
        try:
            with os.fdopen(descriptor, 'w', encoding='utf-8') as stream:
                stream.write(canonical({'state': state, 'sha256': digest}) + '\n')
                stream.flush()
                os.fsync(stream.fileno())
            try:
                os.link(temporary, path)
            except FileExistsError:
                raise ValueError('Checkpoint already exists') from None
        finally:
            Path(temporary).unlink(missing_ok=True)
        db.commit()
    return _view(context, events)


def restore(root, run_id, path, *, request, effects, target=None):
    root = root_path(root)
    path = _checkpoint_path(path, root)
    if not path.is_file() or path.stat().st_size > 32 * 1024 * 1024:
        raise ValueError('Checkpoint is unavailable or invalid')
    data = json.loads(path.read_text(encoding='utf-8'))
    state = data['state']
    if (set(data) != {'state', 'sha256'} or state.get('format') != 'workbench-run-journal-v1'
            or hashlib.sha256(canonical(state).encode()).hexdigest() != data['sha256']
            or state['context'].get('run_id') != run_id or state['context'].get('checkout') != str(root)):
        raise ValueError('Checkpoint identity or integrity is invalid')
    context, events = state['context'], state['events']
    if (set(context) - {'obligation_targets'} != {'run_id', 'checkout', 'target', 'request_excerpt', 'intent', 'authorized_effects',
                        'obligations', 'evidence_refs'} or request != context['request_excerpt']):
        raise ValueError('Original request does not match the checkpoint')
    text(context['target'], 'Target', 4096)
    if target is not None and target != context['target']:
        raise ValueError('Requested target does not match the checkpoint')
    text(context['request_excerpt'], 'Request', 4000)
    text(context['intent'], 'Intent', 32)
    texts(context['authorized_effects'], 'Effects')
    texts(context['obligations'], 'Obligations')
    validate_obligation_targets(context.get('obligation_targets', {}), context['obligations'])
    texts(context['evidence_refs'], 'Evidence')
    if not set(effects).issubset(context['authorized_effects']):
        raise ValueError('Requested effects exceed the checkpoint authorization')
    if not isinstance(events, list) or not events or len(events) > MAX_EVENTS:
        raise ValueError('Checkpoint events are invalid')
    seen = set()
    prior = []
    dispatches = {}
    issued_attempts = set()
    for number, item in enumerate(events, 1):
        if not isinstance(item, dict) or item.get('sequence') != number:
            raise ValueError('Checkpoint sequence is invalid')
        payload = {key: value for key, value in item.items() if key not in {'sequence', 'kind'}}
        issued = payload.pop('qa_attempt_id', None) if item.get('kind') == 'dispatch' else None
        event_id, checked = _validate_event(item.get('kind'), payload, internal=True)
        if event_id in seen or (number == 1 and (event_id != 'open' or item.get('kind') != 'decision')):
            raise ValueError('Checkpoint event identity is invalid')
        if item.get('kind') == 'close':
            raise ValueError('A closed run cannot be restored')
        if item['kind'] == 'dispatch':
            if not set(checked.get('effects', [])).issubset(context['authorized_effects']):
                raise ValueError('Checkpoint action exceeds its authorization')
            if 'qa_attempt_id' in item:
                declaration = context.get('obligation_targets', {}).get(checked.get('cause'))
                if (not isinstance(issued, str) or not re.fullmatch(r'wb-read-[0-9a-f]{32}', issued)
                        or issued in issued_attempts or not declaration
                        or checked.get('target') != declaration['identity']
                        or not set(checked.get('effects', [])).issubset({'read', 'inspect'})
                        or len(canonical({**checked, 'qa_attempt_id': issued}).encode()) > MAX_BYTES // 2):
                    raise ValueError('Checkpoint QA attempt identity is invalid')
                issued_attempts.add(issued)
            dispatches[event_id] = item
        if item['kind'] == 'result':
            action = dispatches.pop(checked['action_id'], None)
            if action is None or checked.get('resolves') and not checked.get('evidence_refs'):
                raise ValueError('Checkpoint result does not match its action or obligations')
            # Earlier checkpoints can contain a different artifact as historical evidence.
            if _matches_target(context, action):
                view = _view(context, prior)
                if checked['action_id'] not in view['pending_actions']:
                    raise ValueError('Checkpoint result does not match its action or obligations')
                if checked.get('resolves') and set(checked['resolves']) - set(_scoped_obligations(view, action)):
                    raise ValueError('Checkpoint result does not match its action or obligations')
        seen.add(event_id)
        prior.append(item)
    directory = run_path(run_id, root, create_parent=True)
    try:
        directory.mkdir(mode=0o700)
    except FileExistsError:
        raise ValueError('Run already exists') from None
    try:
        descriptor = os.open(directory / 'journal.sqlite', os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600)
        os.close(descriptor)
        with connection(root, run_id) as db:
            db.executescript('CREATE TABLE context(value TEXT NOT NULL); '
                             'CREATE TABLE events(sequence INTEGER PRIMARY KEY, id TEXT NOT NULL UNIQUE, '
                             'kind TEXT NOT NULL, payload TEXT NOT NULL);')
            db.execute('INSERT INTO context VALUES (?)', (canonical(context),))
            for number, item in enumerate(events, 1):
                item = dict(item)
                sequence, event_id, kind = item.pop('sequence'), item.pop('id'), item.pop('kind')
                if sequence != number:
                    raise ValueError('Checkpoint sequence is invalid')
                db.execute('INSERT INTO events VALUES (?,?,?,?)', (sequence, event_id, kind, canonical(item)))
            if len(events) >= MAX_EVENTS:
                raise ValueError('Checkpoint has no room for a restore event')
            db.execute('INSERT INTO events VALUES (?,?,?,?)', (len(events) + 1, uuid.uuid4().hex, 'state',
                       canonical({'action': 'restore', 'producer': 'workbench', 'outcome': 'restored', 'reference': {}})))
    except BaseException:
        shutil.rmtree(directory)
        raise
    return snapshot(root, run_id)


def close(root, run_id, expected, mode):
    root = root_path(root)
    with connection(root, run_id) as db:
        db.execute('BEGIN IMMEDIATE')
        context, events = _read(db, root, run_id)
        value = _view(context, events)
        if type(expected) is not int or expected != value['sequence']:
            raise ValueError('Run sequence is stale')
        if mode not in {'abandon', 'investigation', 'local', 'validated'}:
            raise ValueError('Unknown close mode')
        if mode != 'abandon' and (value['pending_obligations'] or value['pending_actions']):
            raise ValueError('Pending obligations or actions prevent closure')
        if mode == 'investigation' and (set(context['authorized_effects']) - {'read', 'inspect'}
                                         or not value['decisive_evidence_refs']):
            raise ValueError('Investigation closure requires read-only effects and evidence')
        if mode == 'local' and (not value['observed_current_candidate']
                                or any(event['kind'] == 'dispatch' and event.get('external') for event in events)):
            raise ValueError('Local closure requires a focused observed check and no external dispatch')
        db.execute('INSERT INTO events VALUES (?,?,?,?)', (value['sequence'] + 1, uuid.uuid4().hex,
                   'close', canonical({'mode': mode, 'producer': 'workbench', 'outcome': 'closed'})))
        db.commit()
        value['sequence'] += 1
    value['status'] = 'closed'
    value['close_mode'] = mode
    value['qa_verdict'] = 'unassessed' if mode != 'validated' else 'PASS'
    shutil.rmtree(run_path(run_id, root))
    return value


if __name__ == '__main__':
    try:
        main()
    except (ValueError, TypeError, OSError, json.JSONDecodeError) as error:
        print(str(error), file=sys.stderr)
        sys.exit(2)
