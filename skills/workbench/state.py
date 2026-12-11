"""Resolve isolated checkout state while retaining legacy locations."""
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys


STATE = '.project-agent'
IGNORE = '/.project-agent/'


def _root(root):
    root = Path(root)
    if root.is_symlink() or not root.is_dir():
        raise ValueError('Checkout root must be a real directory')
    return root.resolve(strict=True)


def _git_dir(root):
    marker = root / '.git'
    if marker.is_symlink():
        raise ValueError('Checkout Git metadata cannot be a symlink')
    if marker.is_dir():
        return str(marker.resolve(strict=True))
    if marker.is_file():
        value = marker.read_text(encoding='utf-8').strip()
        if not value.startswith('gitdir: ') or not value[8:].strip():
            raise ValueError('Invalid worktree Git metadata')
        return str((root / value[8:].strip()).resolve(strict=True))
    if marker.exists():
        raise ValueError('Invalid checkout Git metadata')
    return None


def _identity(root):
    return {'version': 1, 'project_root': str(root), 'git_dir': _git_dir(root)}


def _verified(root):
    local = root / STATE
    marker = local / 'identity.json'
    if local.is_symlink() or marker.is_symlink() or not local.is_dir() or not marker.is_file():
        raise ValueError('Local state has not been safely prepared')
    if json.loads(marker.read_text(encoding='utf-8')) != _identity(root):
        raise ValueError('Local state belongs to a different checkout')
    for name in ('map', 'work', 'evidence'):
        if (local / name).is_symlink():
            raise ValueError('Local state traverses a symlink')
    return local


def paths(root, *, mode='legacy', change_id=None):
    root = _root(root)
    if change_id is not None and (not isinstance(change_id, str)
                                  or not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', change_id)):
        raise ValueError('Change ID must be kebab-case without traversal')
    if mode == 'legacy':
        result = {'root': root, 'map': root / '.project-mapper/graph.sqlite',
                  'work': root / 'docs/specs', 'evidence': root / '.workbench'}
        if change_id:
            result['change'] = result['work'] / change_id
        return result
    if mode != 'local':
        raise ValueError('Unknown state mode')
    local = _verified(root)
    result = {'root': local, 'map': local / 'map/graph.sqlite',
              'work': local / 'work/workbench.sqlite', 'evidence': local / 'evidence'}
    if change_id:
        result['change'] = local / 'work/changes' / change_id
        for parent in (local / 'work', local / 'work/changes', result['change']):
            if parent.is_symlink():
                raise ValueError('Change state traverses a symlink')
    return result


def _tracked_conflicts(root):
    if _git_dir(root) is None:
        return []
    env = {key: value for key, value in os.environ.items() if not key.startswith('GIT_')}
    env.update(GIT_OPTIONAL_LOCKS='0', GIT_NO_LAZY_FETCH='1', GIT_TERMINAL_PROMPT='0')
    result = subprocess.run(['git', '-C', str(root), '-c', 'core.fsmonitor=false', '-c', 'core.untrackedCache=false',
                             'ls-files', '--cached', '-z', '--', STATE],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, check=False)
    if result.returncode:
        raise ValueError('Cannot inspect tracked state paths')
    return [os.fsdecode(item) for item in result.stdout.split(b'\0') if item]


def prepare(root, *, authorized=False):
    if not authorized:
        raise PermissionError('Preparing state requires an explicitly authorized write')
    root = _root(root)
    identity = _identity(root)
    conflicts = _tracked_conflicts(root)
    if conflicts:
        raise ValueError('Tracked state paths require manual reconciliation: ' + ', '.join(conflicts))
    local = root / STATE
    if local.is_symlink() or local.exists() and not local.is_dir():
        raise ValueError('Local state path is unsafe')
    marker = local / 'identity.json'
    if marker.is_symlink():
        raise ValueError('State identity cannot be a symlink')
    if marker.exists():
        _verified(root)
    elif local.exists() and any(local.iterdir()):
        raise ValueError('Existing unowned state must be reconciled without removal')
    ignore = root / '.gitignore'
    if ignore.is_symlink() or ignore.exists() and not ignore.is_file():
        raise ValueError('The ignore file is unsafe')
    current = ignore.read_text(encoding='utf-8') if ignore.exists() else ''
    if IGNORE not in current.splitlines():
        addition = ('' if not current or current.endswith('\n') else '\n') + IGNORE + '\n'
        flags = os.O_WRONLY | os.O_APPEND | os.O_CREAT | getattr(os, 'O_NOFOLLOW', 0)
        with os.fdopen(os.open(ignore, flags, 0o644), 'a', encoding='utf-8') as output:
            output.write(addition)
    local.mkdir(exist_ok=True)
    if not marker.exists():
        with marker.open('x', encoding='utf-8') as output:
            json.dump(identity, output, sort_keys=True)
            output.write('\n')
    for name in ('map', 'work', 'evidence'):
        path = local / name
        if path.is_symlink() or path.exists() and not path.is_dir():
            raise ValueError('Local state directory is unsafe: ' + name)
        path.mkdir(exist_ok=True)
    return paths(root, mode='local')

# Imported snapshots remain archival until explicit SQLite activation.
_STORE_SCHEMA = '''
CREATE TABLE IF NOT EXISTS changes (
  change_id TEXT PRIMARY KEY, source_root TEXT NOT NULL, owner TEXT NOT NULL,
  spec_revision TEXT NOT NULL, task_revision TEXT NOT NULL, qa_revision TEXT NOT NULL,
  scope_sha TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS authorities (
  change_id TEXT PRIMARY KEY REFERENCES changes(change_id), root TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS objects (sha256 TEXT PRIMARY KEY, data BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS snapshots (
  change_id TEXT NOT NULL REFERENCES changes(change_id), name TEXT NOT NULL,
  sha256 TEXT NOT NULL REFERENCES objects(sha256), PRIMARY KEY(change_id, name, sha256)
);
CREATE TABLE IF NOT EXISTS current_snapshots (
  change_id TEXT NOT NULL REFERENCES changes(change_id), name TEXT NOT NULL,
  sha256 TEXT NOT NULL REFERENCES objects(sha256), PRIMARY KEY(change_id, name)
);
CREATE TABLE IF NOT EXISTS observations (
  change_id TEXT NOT NULL REFERENCES changes(change_id), id TEXT NOT NULL,
  payload TEXT NOT NULL, PRIMARY KEY(change_id, id)
);
CREATE TABLE IF NOT EXISTS artifacts (
  change_id TEXT NOT NULL REFERENCES changes(change_id), event_id TEXT NOT NULL,
  sha256 TEXT NOT NULL REFERENCES objects(sha256), reference TEXT NOT NULL,
  PRIMARY KEY(change_id, event_id)
);
CREATE TABLE IF NOT EXISTS dispatches (
  change_id TEXT NOT NULL REFERENCES changes(change_id), attempt_key TEXT NOT NULL,
  task_id TEXT NOT NULL, payload TEXT NOT NULL, phase TEXT NOT NULL, receipt TEXT,
  PRIMARY KEY(change_id, attempt_key)
);
CREATE TABLE IF NOT EXISTS dispatch_events (
  change_id TEXT NOT NULL REFERENCES changes(change_id), event_id TEXT NOT NULL,
  attempt_key TEXT NOT NULL, kind TEXT NOT NULL, payload TEXT NOT NULL,
  PRIMARY KEY(change_id, event_id)
);
CREATE TABLE IF NOT EXISTS canonical_documents (
  change_id TEXT NOT NULL REFERENCES changes(change_id), name TEXT NOT NULL,
  content TEXT NOT NULL, sha256 TEXT NOT NULL, PRIMARY KEY(change_id, name)
);
'''


def _sha(data):
    import hashlib
    return hashlib.sha256(data).hexdigest()


def _canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(',', ':'), allow_nan=False)


def _connect(root, *, create):
    import sqlite3
    location = paths(root, mode='local')['work']
    if (location.is_symlink() or location.exists() and
            (not location.is_file() or location.stat().st_nlink != 1)):
        raise ValueError('Work database path is unsafe')
    if not create and not location.is_file():
        return None
    db = sqlite3.connect(str(location), isolation_level=None)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA foreign_keys=ON')
    db.execute('PRAGMA trusted_schema=OFF')
    if create:
        db.executescript(_STORE_SCHEMA)
    return db


def _change_id(value):
    if not isinstance(value, str) or not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', value):
        raise ValueError('Change ID must be kebab-case')
    return value


def _safe_file(root, relative):
    from pathlib import PurePosixPath
    if not isinstance(relative, str) or not relative or '\\' in relative:
        raise ValueError('Expected a safe project-relative file')
    path = PurePosixPath(relative)
    if path.is_absolute() or path.as_posix() != relative or '..' in path.parts or ':' in relative:
        raise ValueError('Expected a safe project-relative file')
    current = root
    for part in path.parts:
        current /= part
        if current.is_symlink():
            raise ValueError('Source file traverses a symlink')
    return current


def _read_stable(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError('Snapshot source is not a regular file: ' + str(path))
    before = path.stat()
    data = path.read_bytes()
    after = path.stat()
    if (before.st_ino, before.st_size, before.st_mtime_ns) != (after.st_ino, after.st_size, after.st_mtime_ns):
        raise ValueError('Snapshot source changed during read')
    return data


def _checkout_relative(root, path):
    if path.is_relative_to(root):
        return path.relative_to(root)
    # Accept an alternate spelling of the checkout prefix, such as macOS /var.
    for prefix in (*reversed(path.parents), path):
        if prefix.resolve(strict=True) == root:
            return path.relative_to(prefix)
    raise ValueError('Path is outside the checkout')


def _spec_digest(scope, context):
    if context is None:
        return _sha(scope)
    import sqlite3
    db = sqlite3.connect(':memory:')
    try:
        db.deserialize(context)
        db.execute('PRAGMA trusted_schema=OFF')
        if db.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
            raise ValueError('Specification database integrity check failed')
        evidence_ids = {row[0] for row in db.execute("SELECT id FROM nodes WHERE kind='evidence'")}
        graph = {}
        for table in ('nodes', 'edges', 'sources', 'node_sources', 'task_details', 'task_files', 'verification_cases'):
            rows = [list(row) for row in db.execute('SELECT * FROM ' + table)]
            if table == 'nodes':
                rows = [row for row in rows if row[0] not in evidence_ids]
            elif table == 'edges':
                rows = [row for row in rows if row[0] not in evidence_ids and row[2] not in evidence_ids]
            elif table == 'node_sources':
                rows = [row for row in rows if row[0] not in evidence_ids]
            graph[table] = sorted(rows, key=_canonical)
        return _sha(_canonical(graph).encode())
    finally:
        db.close()


def _task_definitions(tasks):
    return [{key: value for key, value in task.items() if key not in {'status', 'phase', 'attempts', 'error'}}
            for task in tasks]


def _revision_data(change_id, snapshots):
    try:
        scope = snapshots['SCOPE.md']
        tasks = json.loads(snapshots['tasks.json'])
        qa = json.loads(snapshots['qa.json'])
        contract = qa['contract']
        source = snapshots.get('context.sqlite')
        scope_sha = _sha(scope)
        if (tasks['change_id'] != change_id or contract['change_id'] != change_id
                or tasks['scope_revision'] != scope_sha or contract['scope_revision'] != scope_sha
                or tasks.get('qa_revision') != _sha(_canonical(contract).encode())):
            raise ValueError('Legacy scope, task plan, and QA contract do not match')
        binding = tasks.get('blueprint_source')
        if source is not None and (not isinstance(binding, dict) or binding.get('sha256') != _sha(source)):
            raise ValueError('Legacy specification binding is stale')
        if source is None and binding:
            raise ValueError('Legacy specification database is missing')
        definitions = _task_definitions(tasks['tasks'])
        spec_revision = _spec_digest(scope, source)
        logical_qa = dict(contract, scope_revision=spec_revision)
        revisions = {'spec': spec_revision, 'task': _sha(_canonical(definitions).encode()),
                     'qa': _sha(_canonical(logical_qa).encode())}
        return revisions, scope_sha, tasks, qa
    except (KeyError, TypeError, json.JSONDecodeError) as error:
        raise ValueError('Invalid legacy contract snapshot') from error


def _put_object(db, data):
    digest = _sha(data)
    db.execute('INSERT OR IGNORE INTO objects(sha256,data) VALUES (?,?)', (digest, data))
    if bytes(db.execute('SELECT data FROM objects WHERE sha256=?', (digest,)).fetchone()[0]) != data:
        raise ValueError('Content digest collision')
    return digest


def _put_observation(db, change_id, event):
    if not isinstance(event, dict) or not isinstance(event.get('id'), str) or not event['id']:
        raise ValueError('Observation needs a stable ID')
    payload = _canonical(event)
    previous = db.execute('SELECT payload FROM observations WHERE change_id=? AND id=?',
                          (change_id, event['id'])).fetchone()
    if previous and previous[0] != payload:
        raise ValueError('Observation ID already has different content')
    db.execute('INSERT OR IGNORE INTO observations(change_id,id,payload) VALUES (?,?,?)',
               (change_id, event['id'], payload))


def _put_artifact(db, change_id, event_id, reference, data):
    digest = _put_object(db, data)
    previous = db.execute('SELECT sha256,reference FROM artifacts WHERE change_id=? AND event_id=?',
                          (change_id, event_id)).fetchone()
    if previous and tuple(previous) != (digest, reference):
        raise ValueError('An observation artifact changed after import')
    db.execute('INSERT OR IGNORE INTO artifacts(change_id,event_id,sha256,reference) VALUES (?,?,?,?)',
               (change_id, event_id, digest, reference))


def _counts(db, change_id):
    names = ('changes', 'authorities', 'snapshots', 'current_snapshots', 'observations', 'artifacts')
    return {name: db.execute('SELECT count(*) FROM ' + name + ' WHERE change_id=?', (change_id,)).fetchone()[0]
            for name in names}


def _portable_evidence(path, change_id, snapshots):
    import zipfile
    with zipfile.ZipFile(path, 'r') as archive:
        names = archive.namelist()
        if len(names) != len(set(names)) or 'manifest.json' not in names:
            raise ValueError('Invalid portable evidence bundle')
        if any(item.compress_type != zipfile.ZIP_STORED for item in archive.infolist()):
            raise ValueError('Portable evidence must use stored objects')
        manifest = json.loads(archive.read('manifest.json'))
        if manifest.get('format') != 'workbench-portable-evidence-v1' or manifest.get('change_id') != change_id:
            raise ValueError('Portable evidence belongs to a different change')
        contracts = manifest.get('contracts', [])
        artifacts = manifest.get('artifacts', [])
        runtime = manifest.get('runtime_artifacts', [])
        entries = [*contracts, *artifacts, *runtime]
        if any(not isinstance(item, dict) or not re.fullmatch(r'[0-9a-f]{64}', item.get('sha256', '')) for item in entries):
            raise ValueError('Portable evidence has an invalid object digest')
        digests = {item['sha256'] for item in entries}
        if set(names) != {'manifest.json', *('objects/' + digest for digest in digests)}:
            raise ValueError('Portable evidence contains unexpected members')
        objects = {digest: archive.read('objects/' + digest) for digest in digests}
        if any(_sha(data) != digest for digest, data in objects.items()):
            raise ValueError('Portable evidence object digest mismatch')
        for item in contracts:
            if item.get('name') not in snapshots or _sha(snapshots[item['name']]) != item['sha256']:
                raise ValueError('Portable evidence does not match the source contracts')
        if len({item.get('id') for item in artifacts}) != len(artifacts):
            raise ValueError('Portable evidence repeats an artifact ID')
        return {item['id']: (item['path'], objects[item['sha256']]) for item in artifacts}


def _import_legacy_locked(root, change_id, *, expected=None, portable_bundle=None):
    """Atomically copy legacy contracts and evidence; legacy remains the sole writer."""
    root, change_id = _root(root), _change_id(change_id)
    folder = _safe_file(root, 'docs/specs/' + change_id)
    if not folder.is_dir():
        raise ValueError('Legacy change directory is unavailable')
    names = ['SCOPE.md', 'tasks.json', 'qa.json']
    context = folder / 'context.sqlite'
    if context.is_file():
        if any((folder / ('context.sqlite' + suffix)).exists() for suffix in ('-wal', '-journal')):
            raise ValueError('Specification database has an active journal')
        names.append('context.sqlite')
    snapshots = {name: _read_stable(folder / name) for name in names}
    revisions, scope_sha, tasks, qa = _revision_data(change_id, snapshots)
    bundle_artifacts = _portable_evidence(portable_bundle, change_id, snapshots) if portable_bundle else {}
    if portable_bundle:
        snapshots['portable-evidence.zip'] = _read_stable(Path(portable_bundle))
    db = _connect(root, create=True)
    try:
        db.execute('BEGIN IMMEDIATE')
        previous = db.execute('SELECT * FROM changes WHERE change_id=?', (change_id,)).fetchone()
        authority = db.execute('SELECT root FROM authorities WHERE change_id=?', (change_id,)).fetchone()
        if authority and authority[0] != str(root):
            raise ValueError('This checkout is not the authoritative writer')
        if previous:
            previous_revisions = {'spec': previous['spec_revision'], 'task': previous['task_revision'], 'qa': previous['qa_revision']}
            if previous['owner'] != 'legacy':
                raise ValueError('Change has a different authoritative owner')
            if expected is not None and expected != previous_revisions:
                raise ValueError('Stale logical revision')
            if revisions != previous_revisions and expected is None:
                raise ValueError('Changed contracts require the expected logical revisions')
            db.execute('UPDATE changes SET spec_revision=?,task_revision=?,qa_revision=?,scope_sha=? WHERE change_id=?',
                       (revisions['spec'], revisions['task'], revisions['qa'], scope_sha, change_id))
        else:
            if expected is not None:
                raise ValueError('No previous logical revision exists')
            db.execute('INSERT INTO changes VALUES (?,?,?,?,?,?,?)',
                       (change_id, str(root), 'legacy', revisions['spec'], revisions['task'], revisions['qa'], scope_sha))
        db.execute('INSERT OR IGNORE INTO authorities VALUES (?,?)', (change_id, str(root)))
        for name, data in snapshots.items():
            digest = _put_object(db, data)
            db.execute('INSERT OR IGNORE INTO snapshots VALUES (?,?,?)', (change_id, name, digest))
            db.execute('INSERT INTO current_snapshots VALUES (?,?,?) ON CONFLICT(change_id,name) DO UPDATE SET sha256=excluded.sha256',
                       (change_id, name, digest))
        for event in tasks.get('evidence', []):
            _put_observation(db, change_id, event)
            ref = event.get('artifact_ref')
            if not ref:
                continue
            if event['id'] in bundle_artifacts:
                bundle_ref, data = bundle_artifacts[event['id']]
                _put_artifact(db, change_id, event['id'], ref, data)
            else:
                path = Path(ref)
                if path.is_absolute():
                    try:
                        path = path.relative_to(root)
                    except ValueError:
                        continue
                artifact = _safe_file(root, path.as_posix())
                if artifact.is_file():
                    _put_artifact(db, change_id, event['id'], ref, _read_stable(artifact))
        for name, data in snapshots.items():
            source = Path(portable_bundle) if name == 'portable-evidence.zip' else folder / name
            if _read_stable(source) != data:
                raise ValueError('Legacy source changed during import')
        counts = _counts(db, change_id)
        db.commit()
        return {'change_id': change_id, 'owner': 'legacy', 'revisions': revisions, 'row_counts': counts}
    except BaseException:
        db.rollback()
        raise
    finally:
        db.close()


def get_change(root, change_id):
    """Read imported metadata without changing either authority."""
    root, change_id = _root(root), _change_id(change_id)
    db = _connect(root, create=False)
    if db is None:
        return None
    try:
        row = db.execute('SELECT * FROM changes WHERE change_id=?', (change_id,)).fetchone()
        if row is None:
            return None
        snapshots = {item['name']: item['sha256'] for item in db.execute(
            'SELECT name,sha256 FROM current_snapshots WHERE change_id=? ORDER BY name', (change_id,))}
        if row['owner'] == 'sqlite':
            live = db.execute('SELECT content,sha256 FROM canonical_documents WHERE change_id=? AND name=?',
                              (change_id, 'qa.json')).fetchone()
            if not live or _sha(live['content'].encode('utf-8')) != live['sha256']:
                raise ValueError('Canonical QA document is missing or corrupt')
            qa = json.loads(live['content'])
        else:
            qa = json.loads(bytes(db.execute('SELECT data FROM objects WHERE sha256=?', (snapshots['qa.json'],)).fetchone()[0]))
        authority = db.execute('SELECT root FROM authorities WHERE change_id=?', (change_id,)).fetchone()
        return {'change_id': change_id, 'source_root': row['source_root'], 'owner': row['owner'],
                'authority_root': authority[0] if authority else None,
                'revisions': {'spec': row['spec_revision'], 'task': row['task_revision'], 'qa': row['qa_revision']},
                'snapshots': snapshots, 'row_counts': _counts(db, change_id),
                'observations': [json.loads(item[0]) for item in db.execute(
                    'SELECT payload FROM observations WHERE change_id=? ORDER BY id', (change_id,))],
                'artifacts': [dict(item) for item in db.execute(
                    'SELECT event_id,sha256,reference FROM artifacts WHERE change_id=? ORDER BY event_id', (change_id,))],
                'dispatches': [dict(item) for item in db.execute(
                    'SELECT * FROM dispatches WHERE change_id=? ORDER BY attempt_key', (change_id,))]
                    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='dispatches'").fetchone() else [],
                'dispatch_events': [dict(item) for item in db.execute(
                    'SELECT * FROM dispatch_events WHERE change_id=? ORDER BY event_id', (change_id,))]
                    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='dispatch_events'").fetchone() else [],
                'assessments': qa.get('assessments', [])}
    finally:
        db.close()


def export_portable(root, change_ids, destination):
    """Export content-addressed snapshots without changing legacy contracts."""
    import zipfile
    root = _root(root)
    if not isinstance(change_ids, list) or not change_ids or len(set(change_ids)) != len(change_ids):
        raise ValueError('Choose distinct change IDs')
    change_ids = [_change_id(item) for item in change_ids]
    destination = Path(destination).absolute()
    parent = destination.parent.resolve(strict=True)
    destination = parent / destination.name
    local_evidence = paths(root, mode='local')['evidence']
    if destination.is_relative_to(root) and not destination.is_relative_to(local_evidence):
        raise ValueError('Portable bundle must be outside the checkout or inside local evidence')
    if destination.exists() or destination.is_symlink():
        raise ValueError('Portable bundle destination already exists')
    db = _connect(root, create=False)
    if db is None:
        raise ValueError('No imported state is available')
    try:
        db.execute('BEGIN')
        manifest = {'format': 'workbench-state-v1', 'changes': [], 'authorities': [], 'snapshots': [],
                    'current_snapshots': [], 'observations': [], 'artifacts': [],
                    'dispatches': [], 'dispatch_events': []}
        for key in sorted(change_ids):
            row = db.execute('SELECT * FROM changes WHERE change_id=?', (key,)).fetchone()
            if row is None:
                raise ValueError('Change is not imported: ' + key)
            manifest['changes'].append(dict(row))
            existing_tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            for table in ('authorities', 'snapshots', 'current_snapshots', 'observations', 'artifacts',
                          'dispatches', 'dispatch_events'):
                if table in existing_tables:
                    manifest[table].extend(dict(item) for item in db.execute(
                        'SELECT * FROM ' + table + ' WHERE change_id=? ORDER BY 2', (key,)))
        hashes = {item['sha256'] for table in ('snapshots', 'artifacts') for item in manifest[table]}
        objects = {}
        for digest in sorted(hashes):
            row = db.execute('SELECT data FROM objects WHERE sha256=?', (digest,)).fetchone()
            if row is None or _sha(bytes(row[0])) != digest:
                raise ValueError('Imported object is missing or corrupted')
            objects[digest] = bytes(row[0])
        db.commit()
    finally:
        db.close()
    created = False
    try:
        with destination.open('xb') as stream:
            created = True
            with zipfile.ZipFile(stream, 'w', compression=zipfile.ZIP_STORED) as archive:
                archive.writestr('manifest.json', _canonical(manifest))
                for digest, data in sorted(objects.items()):
                    archive.writestr('objects/' + digest, data)
    except BaseException:
        if created:
            destination.unlink(missing_ok=True)
        raise
    return {'bundle': str(destination), 'changes': sorted(change_ids), 'objects': len(objects)}


def import_portable(root, bundle):
    """Import an archive atomically as a read-only replica under this checkout."""
    import zipfile
    root = _root(root)
    with zipfile.ZipFile(bundle, 'r') as archive:
        members = archive.infolist()
        names = [item.filename for item in members]
        if (len(set(names)) != len(names) or 'manifest.json' not in names
                or any(item.compress_type != zipfile.ZIP_STORED or item.file_size > 100_000_000 for item in members)
                or sum(item.file_size for item in members) > 500_000_000):
            raise ValueError('Invalid or oversized portable state bundle')
        manifest = json.loads(archive.read('manifest.json'))
        if isinstance(manifest, dict):
            manifest.setdefault('dispatches', [])
            manifest.setdefault('dispatch_events', [])
        required = {'format', 'changes', 'authorities', 'snapshots', 'current_snapshots', 'observations', 'artifacts',
                    'dispatches', 'dispatch_events'}
        if (not isinstance(manifest, dict) or set(manifest) != required
                or manifest['format'] != 'workbench-state-v1'
                or any(not isinstance(manifest[key], list) for key in required - {'format'})):
            raise ValueError('Invalid portable state manifest')
        changes = manifest['changes']
        if not changes or any(not isinstance(item, dict) for item in changes):
            raise ValueError('Portable state has no valid changes')
        ids = [_change_id(item.get('change_id')) for item in changes]
        if len(set(ids)) != len(ids):
            raise ValueError('Portable state repeats a change ID')
        schemas = {
            'changes': {'change_id', 'source_root', 'owner', 'spec_revision', 'task_revision', 'qa_revision', 'scope_sha'},
            'authorities': {'change_id', 'root'},
            'snapshots': {'change_id', 'name', 'sha256'},
            'current_snapshots': {'change_id', 'name', 'sha256'},
            'observations': {'change_id', 'id', 'payload'},
            'artifacts': {'change_id', 'event_id', 'sha256', 'reference'},
            'dispatches': {'change_id', 'attempt_key', 'task_id', 'payload', 'phase', 'receipt'},
            'dispatch_events': {'change_id', 'event_id', 'attempt_key', 'kind', 'payload'},
        }
        for table, fields in schemas.items():
            rows = manifest[table]
            if any(not isinstance(item, dict) or set(item) != fields or item['change_id'] not in ids for item in rows):
                raise ValueError('Invalid portable state rows: ' + table)
        authorities = manifest['authorities']
        if (any(item['owner'] != 'legacy' or not Path(item['source_root']).is_absolute() for item in changes)
                or len(authorities) != len(ids) or {item['change_id'] for item in authorities} != set(ids)
                or any(not isinstance(item['root'], str) or not Path(item['root']).is_absolute() for item in authorities)):
            raise ValueError('Invalid portable source ownership')
        hashes = {item['sha256'] for table in ('snapshots', 'artifacts') for item in manifest[table]}
        if any(not isinstance(value, str) or not re.fullmatch(r'[0-9a-f]{64}', value) for value in hashes):
            raise ValueError('Invalid portable object digest')
        if set(names) != {'manifest.json', *('objects/' + digest for digest in hashes)}:
            raise ValueError('Portable state has missing or unexpected members')
        objects = {digest: archive.read('objects/' + digest) for digest in hashes}
        if any(_sha(data) != digest for digest, data in objects.items()):
            raise ValueError('Portable state object digest mismatch')
    allowed_names = {'SCOPE.md', 'tasks.json', 'qa.json', 'context.sqlite', 'portable-evidence.zip'}
    snapshot_keys = {(item['change_id'], item['name'], item['sha256']) for item in manifest['snapshots']}
    current_keys = {(item['change_id'], item['name']) for item in manifest['current_snapshots']}
    if (len(snapshot_keys) != len(manifest['snapshots']) or len(current_keys) != len(manifest['current_snapshots'])
            or any(item['name'] not in allowed_names for item in manifest['snapshots'])
            or any((item['change_id'], item['name'], item['sha256']) not in snapshot_keys
                   for item in manifest['current_snapshots'])):
        raise ValueError('Portable snapshots are invalid or duplicated')
    event_keys = set()
    for item in manifest['observations']:
        payload = json.loads(item['payload'])
        if not isinstance(payload, dict) or payload.get('id') != item['id'] or (item['change_id'], item['id']) in event_keys:
            raise ValueError('Portable observation identity is invalid')
        event_keys.add((item['change_id'], item['id']))
    artifact_keys = set()
    for item in manifest['artifacts']:
        key = (item['change_id'], item['event_id'])
        if key in artifact_keys or key not in event_keys or not isinstance(item['reference'], str):
            raise ValueError('Portable artifact identity is invalid')
        artifact_keys.add(key)
    dispatch_keys = set()
    for item in manifest['dispatches']:
        key = (item['change_id'], item['attempt_key'])
        payload = json.loads(item['payload'])
        if (key in dispatch_keys or not isinstance(payload, dict) or payload.get('attempt_key') != item['attempt_key']
                or payload.get('task_id') != item['task_id'] or payload.get('change_id') != item['change_id']
                or item['phase'] not in {'claimed', 'uncertain', 'effect_observed', 'reconciled'}):
            raise ValueError('Portable dispatch identity is invalid')
        if item['receipt'] is not None and not isinstance(json.loads(item['receipt']), dict):
            raise ValueError('Portable dispatch receipt is invalid')
        dispatch_keys.add(key)
    active_tasks = [(item['change_id'], item['task_id']) for item in manifest['dispatches']
                    if item['phase'] in {'claimed', 'uncertain', 'effect_observed', 'reconciled'}]
    if len(set(active_tasks)) != len(active_tasks):
        raise ValueError('Portable state contains competing active dispatches')
    decision_keys = set()
    for item in manifest['dispatch_events']:
        key = (item['change_id'], item['event_id'])
        payload = json.loads(item['payload'])
        if (key in decision_keys or (item['change_id'], item['attempt_key']) not in dispatch_keys
                or not isinstance(payload, dict) or payload.get('event_id') != item['event_id']
                or payload.get('attempt_key') != item['attempt_key'] or payload.get('kind') != item['kind']):
            raise ValueError('Portable decision event identity is invalid')
        decision_keys.add(key)
    for change in changes:
        key = change['change_id']
        current = {item['name']: objects[item['sha256']] for item in manifest['current_snapshots'] if item['change_id'] == key}
        if not {'SCOPE.md', 'tasks.json', 'qa.json'} <= current.keys():
            raise ValueError('Portable change lacks its current contracts')
        revisions, scope_sha, tasks, qa = _revision_data(key, current)
        if (change['spec_revision'], change['task_revision'], change['qa_revision'], change['scope_sha']) != (
                revisions['spec'], revisions['task'], revisions['qa'], scope_sha):
            raise ValueError('Portable logical revisions differ from their contracts')
        events = {item['id']: item['payload'] for item in manifest['observations'] if item['change_id'] == key}
        if any(events.get(event.get('id')) != _canonical(event) for event in tasks.get('evidence', [])):
            raise ValueError('Portable observations do not preserve the task history')
    db = _connect(root, create=True)
    try:
        db.execute('BEGIN IMMEDIATE')
        for digest, data in objects.items():
            _put_object(db, data)
        for change in changes:
            old = db.execute('SELECT * FROM changes WHERE change_id=?', (change['change_id'],)).fetchone()
            if old and dict(old) != change:
                raise ValueError('Portable change conflicts with existing ownership or revisions')
            db.execute('INSERT OR IGNORE INTO changes VALUES (?,?,?,?,?,?,?)', tuple(change[name] for name in
                       ('change_id', 'source_root', 'owner', 'spec_revision', 'task_revision', 'qa_revision', 'scope_sha')))
        for item in manifest['authorities']:
            old = db.execute('SELECT root FROM authorities WHERE change_id=?', (item['change_id'],)).fetchone()
            if old and old[0] != item['root']:
                raise ValueError('Portable authority conflicts with existing state')
            db.execute('INSERT OR IGNORE INTO authorities VALUES (?,?)', (item['change_id'], item['root']))
        for item in manifest['snapshots']:
            db.execute('INSERT OR IGNORE INTO snapshots VALUES (?,?,?)', (item['change_id'], item['name'], item['sha256']))
        for item in manifest['current_snapshots']:
            old = db.execute('SELECT sha256 FROM current_snapshots WHERE change_id=? AND name=?',
                             (item['change_id'], item['name'])).fetchone()
            if old and old[0] != item['sha256']:
                raise ValueError('Portable current snapshot conflicts with existing state')
            db.execute('INSERT OR IGNORE INTO current_snapshots VALUES (?,?,?)',
                       (item['change_id'], item['name'], item['sha256']))
        for item in manifest['observations']:
            _put_observation(db, item['change_id'], json.loads(item['payload']))
        for item in manifest['artifacts']:
            _put_artifact(db, item['change_id'], item['event_id'], item['reference'], objects[item['sha256']])
        for table, fields, keys in (
                ('dispatches', ('change_id', 'attempt_key', 'task_id', 'payload', 'phase', 'receipt'), ('change_id', 'attempt_key')),
                ('dispatch_events', ('change_id', 'event_id', 'attempt_key', 'kind', 'payload'), ('change_id', 'event_id'))):
            where = ' AND '.join(key + '=?' for key in keys)
            for item in manifest[table]:
                old = db.execute('SELECT * FROM ' + table + ' WHERE ' + where, tuple(item[key] for key in keys)).fetchone()
                if old and dict(old) != item:
                    raise ValueError('Portable dispatch history conflicts with existing state')
                placeholders = ','.join('?' for _ in fields)
                db.execute('INSERT OR IGNORE INTO ' + table + ' VALUES (' + placeholders + ')', tuple(item[key] for key in fields))
        counts = {key: _counts(db, key) for key in ids}
        db.commit()
        return {'changes': sorted(ids), 'row_counts': counts, 'owner': 'legacy'}
    except BaseException:
        db.rollback()
        raise
    finally:
        db.close()


def read_snapshot(root, change_id, name):
    """Return a verified current imported object without modifying authority."""
    root, change_id = _root(root), _change_id(change_id)
    if name not in {'SCOPE.md', 'tasks.json', 'qa.json', 'context.sqlite', 'portable-evidence.zip'}:
        raise ValueError('Unknown snapshot name')
    db = _connect(root, create=False)
    if db is None:
        raise ValueError('No imported state is available')
    try:
        row = db.execute('SELECT o.sha256,o.data FROM current_snapshots s JOIN objects o ON o.sha256=s.sha256 '
                         'WHERE s.change_id=? AND s.name=?', (change_id, name)).fetchone()
        if not row or _sha(bytes(row['data'])) != row['sha256']:
            raise ValueError('Snapshot is missing or corrupt')
        return bytes(row['data'])
    finally:
        db.close()


def _lock_contract(folder, *, create_inner=True):
    from contextlib import contextmanager, ExitStack

    @contextmanager
    def one(path):
        if path.is_symlink():
            raise ValueError('Contract lock cannot be a symlink')
        with path.open('a+b') as stream:
            if os.name == 'nt':
                import msvcrt
                if stream.tell() == 0:
                    stream.write(b'\0')
                    stream.flush()
                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_LOCK, 1)
            else:
                import fcntl
                fcntl.flock(stream.fileno(), fcntl.LOCK_EX)
            yield

    @contextmanager
    def acquire():
        with ExitStack() as locks:
            locks.enter_context(one(folder.parent / ('.contract-' + folder.name + '.guard')))
            inner = folder / '.contracts.guard'
            if create_inner or inner.exists() or inner.is_symlink():
                locks.enter_context(one(inner))
            yield
    return acquire()


def import_legacy(root, change_id, *, expected=None, portable_bundle=None):
    root, change_id = _root(root), _change_id(change_id)
    folder = _safe_file(root, 'docs/specs/' + change_id)
    if not folder.is_dir():
        raise ValueError('Legacy change directory is unavailable')
    with _lock_contract(folder, create_inner=False):
        return _import_legacy_locked(root, change_id, expected=expected, portable_bundle=portable_bundle)


def activate_sqlite(root, change_id, *, expected, authorized=False):
    """Switch an unchanged imported change to live SQLite authority."""
    if not authorized:
        raise PermissionError('SQLite activation requires an explicitly authorized write')
    root, change_id = _root(root), _change_id(change_id)
    folder = _safe_file(root, 'docs/specs/' + change_id)
    if not folder.is_dir():
        raise ValueError('Legacy change directory is unavailable')
    with _lock_contract(folder):
        db = _connect(root, create=False)
        if db is None:
            raise ValueError('Import the legacy contracts before activation')
        try:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT * FROM changes WHERE change_id=?', (change_id,)).fetchone()
            authority = db.execute('SELECT root FROM authorities WHERE change_id=?', (change_id,)).fetchone()
            if not row or not authority or authority[0] != str(root) or row['owner'] != 'legacy':
                raise ValueError('This checkout does not have legacy writer authority')
            revisions = {'spec': row['spec_revision'], 'task': row['task_revision'], 'qa': row['qa_revision']}
            if expected != revisions:
                raise ValueError('Stale logical revision')
            active = db.execute("SELECT 1 FROM dispatches WHERE change_id=? AND phase IN "
                                "('claimed','uncertain','effect_observed') LIMIT 1", (change_id,)).fetchone()
            if active:
                raise ValueError('Reconcile active dispatches before switching contract authority')
            snapshots = {}
            for item in db.execute('SELECT name,sha256 FROM current_snapshots WHERE change_id=?', (change_id,)):
                if item['name'] == 'portable-evidence.zip':
                    continue
                if item['name'] == 'context.sqlite' and any(
                        (folder / ('context.sqlite' + suffix)).exists() for suffix in ('-wal', '-journal')):
                    raise ValueError('Specification database has an active journal')
                data = _read_stable(folder / item['name'])
                if _sha(data) != item['sha256']:
                    raise ValueError('A legacy snapshot changed before activation: ' + item['name'])
                snapshots[item['name']] = data
            if _revision_data(change_id, snapshots)[0] != revisions:
                raise ValueError('Imported snapshot revisions are stale')
            db.execute('CREATE TABLE IF NOT EXISTS canonical_documents ('
                       'change_id TEXT NOT NULL REFERENCES changes(change_id), name TEXT NOT NULL, '
                       'content TEXT NOT NULL, sha256 TEXT NOT NULL, PRIMARY KEY(change_id,name))')
            for name in ('tasks.json', 'qa.json'):
                data = snapshots[name]
                db.execute('INSERT INTO canonical_documents VALUES (?,?,?,?)',
                           (change_id, name, data.decode('utf-8'), _sha(data)))
            db.execute("UPDATE changes SET owner='sqlite' WHERE change_id=?", (change_id,))
            if any(_read_stable(folder / name) != data for name, data in snapshots.items()):
                raise ValueError('A legacy snapshot changed during activation')
            db.commit()
            return {'change_id': change_id, 'owner': 'sqlite', 'revisions': revisions}
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()


def _canonical_row(db, root, change_id, name, *, writable=False):
    if name not in {'tasks.json', 'qa.json'}:
        raise ValueError('Unknown canonical document')
    row = db.execute('SELECT owner FROM changes WHERE change_id=?', (change_id,)).fetchone()
    authority = db.execute('SELECT root FROM authorities WHERE change_id=?', (change_id,)).fetchone()
    if not row or row['owner'] != 'sqlite' or not authority:
        raise ValueError('SQLite is not authoritative for this change')
    if writable and authority['root'] != str(root):
        raise ValueError('This checkout is not the authoritative writer')
    item = db.execute('SELECT content,sha256 FROM canonical_documents WHERE change_id=? AND name=?',
                      (change_id, name)).fetchone()
    if not item or _sha(item['content'].encode('utf-8')) != item['sha256']:
        raise ValueError('Canonical document is missing or corrupt')
    value = json.loads(item['content'])
    if not isinstance(value, dict):
        raise ValueError('Canonical document must be an object')
    return value, item['sha256']


def read_canonical(root, change_id, name):
    root, change_id = _root(root), _change_id(change_id)
    db = _connect(root, create=False)
    if db is None:
        raise ValueError('No canonical state is available')
    try:
        return _canonical_row(db, root, change_id, name)
    finally:
        db.close()


def write_canonical(root, change_id, name, value, *, expected, authorized=False):
    """Atomically commit one validated document without writing legacy JSON."""
    if not authorized:
        raise PermissionError('Canonical writes require an explicitly authorized write')
    root, change_id = _root(root), _change_id(change_id)
    if not isinstance(value, dict):
        raise ValueError('Canonical document must be an object')
    text = json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + '\n'
    db = _connect(root, create=False)
    if db is None:
        raise ValueError('No canonical state is available')
    try:
        db.execute('BEGIN IMMEDIATE')
        previous, current = _canonical_row(db, root, change_id, name, writable=True)
        if expected != current:
            raise ValueError('Canonical document changed; the expected digest is stale')
        field = 'evidence' if name == 'tasks.json' else 'assessments'
        old, new = previous.get(field, []), value.get(field, [])
        if not isinstance(old, list) or not isinstance(new, list) or new[:len(old)] != old:
            raise ValueError('Canonical history is append-only')
        identities = [item.get('id') for item in new if isinstance(item, dict)]
        if len(identities) != len(new) or any(not isinstance(key, str) or not key for key in identities) or len(set(identities)) != len(identities):
            raise ValueError('Canonical history requires unique nonempty IDs')
        if name == 'tasks.json':
            if (value.get('change_id') != change_id or not isinstance(value.get('tasks'), list)
                    or any(not isinstance(task, dict) for task in value['tasks'])):
                raise ValueError('Canonical task document has the wrong change ID or tasks')
            for event in new[len(old):]:
                _put_observation(db, change_id, event)
                ref = event.get('artifact_ref')
                if ref:
                    relative = Path(ref)
                    if relative.is_absolute():
                        relative = relative.relative_to(root)
                    artifact = _safe_file(root, relative.as_posix())
                    if not artifact.is_file():
                        raise ValueError('Observation artifact is missing')
                    _put_artifact(db, change_id, event['id'], ref, _read_stable(artifact))
            definitions = _task_definitions(value['tasks'])
            db.execute('UPDATE changes SET task_revision=? WHERE change_id=?',
                       (_sha(_canonical(definitions).encode()), change_id))
        else:
            contract = value.get('contract')
            if not isinstance(contract, dict) or contract.get('change_id') != change_id:
                raise ValueError('Canonical QA document has the wrong change ID')
            spec = db.execute('SELECT spec_revision FROM changes WHERE change_id=?', (change_id,)).fetchone()[0]
            db.execute('UPDATE changes SET qa_revision=? WHERE change_id=?',
                       (_sha(_canonical(dict(contract, scope_revision=spec)).encode()), change_id))
        digest = _sha(text.encode('utf-8'))
        db.execute('UPDATE canonical_documents SET content=?,sha256=? WHERE change_id=? AND name=?',
                   (text, digest, change_id, name))
        db.commit()
        return {'change_id': change_id, 'name': name, 'sha256': digest}
    except BaseException:
        db.rollback()
        raise
    finally:
        db.close()


def _qa_verification(qa_cli, folder, root, *, candidate=None, environments=None, require_pass=False,
                     qa_revision=None, return_summary=False):
    if qa_cli is None:
        raise ValueError('A trusted QA verifier is required')
    cli = Path(qa_cli)
    if not cli.is_absolute() or cli.is_symlink() or not cli.is_file():
        raise ValueError('The trusted QA verifier is unavailable or unsafe')
    operation = 'summary' if require_pass else 'candidate'
    args = [sys.executable, '-B', str(cli), str(folder), operation, '--project-root', str(root)]
    if require_pass:
        if not isinstance(environments, dict):
            raise ValueError('Verified environment identities are required')
        args.extend(['--require-pass', '--environment-json', _canonical(environments)])
    pinned = require_pass and return_summary
    if pinned:
        root = Path(root).resolve(strict=True)
        folder = Path(folder)
        task_file = folder / 'tasks.json'
        map_file = _safe_file(root, '.workbench/evidence-root-maps/' + folder.name + '.json')
        try:
            task_bytes = _read_stable(task_file)
            map_bytes = _read_stable(map_file) if map_file.exists() else None
        except OSError:
            raise ValueError('QA task snapshot is unavailable') from None
    try:
        result = subprocess.run(args, text=True, capture_output=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        raise ValueError('QA candidate verification was unavailable') from None
    try:
        value = json.loads(result.stdout)
    except (ValueError, TypeError):
        raise ValueError('QA candidate verification was unavailable') from None
    if (result.returncode or not isinstance(value, dict) or not isinstance(value.get('candidate'), str)
            or candidate is not None and value['candidate'] != candidate
            or require_pass and value.get('status') != 'PASS'):
        raise ValueError('QA did not verify the requested candidate and environment')
    if qa_revision is not None and value.get('qa_revision') != qa_revision:
        raise ValueError('The QA contract changed; bind the current revision before validated closure')
    if pinned:
        try:
            if (_read_stable(task_file) != task_bytes
                    or (_read_stable(map_file) if map_file.exists() else None) != map_bytes):
                raise ValueError('QA task snapshot changed during verification')
            tasks = json.loads(task_bytes)
            mapping = json.loads(map_bytes) if map_bytes is not None else {'roots': {}, 'snapshots': {}}
            if (not isinstance(tasks, dict) or not isinstance(tasks.get('tasks'), list)
                    or not isinstance(tasks.get('evidence'), list) or not isinstance(mapping, dict)
                    or not isinstance(mapping.get('roots'), dict) or not isinstance(mapping.get('snapshots'), dict)
                    or map_bytes is not None and (mapping.get('version') != 1 or mapping.get('change_id') != folder.name)):
                raise ValueError('Invalid QA task snapshot')
            definition = {**{key: item for key, item in tasks.items() if key not in ('tasks', 'evidence')},
                          'tasks': _task_definitions(tasks['tasks'])}
            assessment = value['assessment']
            if (assessment['plan_revision'] != _sha(_canonical(definition).encode())
                    or assessment['evidence_revision'] != _sha(_canonical(tasks['evidence']).encode())):
                raise ValueError('QA task snapshot does not match the accepted assessment')
        except (OSError, TypeError, KeyError, UnicodeError, AttributeError) as error:
            raise ValueError('QA task snapshot is unavailable or invalid') from error
        value['_workbench_qa_snapshot'] = {'root': str(root), 'change_id': folder.name,
                                           'tasks': tasks, 'mapping': mapping}
    return value if return_summary else value['candidate']


def _qa_evidence_origin(summary, record):
    """Locate the exact file QA reviewed and the check attempt that produced it."""
    from pathlib import PurePosixPath, PureWindowsPath
    try:
        snapshot = summary['_workbench_qa_snapshot']
        if (summary.get('status') != 'PASS' or record not in summary['evidence']
                or not re.fullmatch(r'[0-9a-f]{64}', record.get('sha256', ''))):
            return None
        tasks = snapshot['tasks']
        events = {item['id']: item for item in tasks['evidence']}
        planned = {item['id']: item for item in tasks['tasks']}
        if len(events) != len(tasks['evidence']) or len(planned) != len(tasks['tasks']):
            return None
        result = events[record['id']]
        if result.get('event') != 'result' or result.get('artifact_ref') != record.get('artifact_ref'):
            return None
        start = events[result['attempt_id']]
        if start.get('event') != 'started' or not isinstance(start['id'], str) or not start['id']:
            return None
        original = planned[start['task_id']]['project_path']
        ref = record['artifact_ref']
        if (not isinstance(original, str) or not isinstance(ref, str) or not ref
                or re.match(r'^[A-Za-z][A-Za-z0-9+.-]*://', ref) or re.search(r'[\x00-\x1f*?]', ref)):
            return None
        flavor = PureWindowsPath if PureWindowsPath(original).is_absolute() else PurePosixPath
        reference = flavor(ref)
        original_path = flavor(original)
        if (not original_path.is_absolute() or original_path.as_posix() != original.replace('\\', '/')
                or '..' in original_path.parts or reference.as_posix() != ref.replace('\\', '/')
                or not reference.parts or '..' in reference.parts
                or flavor is PurePosixPath and '\\' in ref):
            return None
        if reference.is_absolute():
            reference = reference.relative_to(original_path)
        if not reference.parts:
            return None
        root = Path(snapshot['root'])
        effective_text = snapshot['mapping']['roots'].get(original, original)
        if not isinstance(effective_text, str):
            return None
        effective = Path(effective_text)
        if (not effective.is_absolute() or effective.as_posix() != effective_text.replace('\\', '/')
                or '..' in effective.parts):
            return None
        task_root = _safe_file(root, _checkout_relative(root, effective).as_posix())
        if not task_root.is_dir():
            return None
        path = _safe_file(task_root, reference.as_posix())
        digest = snapshot['mapping']['snapshots'].get(record['id'])
        if digest is not None:
            if not isinstance(digest, str) or not re.fullmatch(r'[0-9a-f]{64}', digest):
                return None
            path = _safe_file(root, '.workbench/portable-evidence/' + snapshot['change_id'] + '/objects/' + digest)
            if record.get('local_snapshot') != str(path):
                return None
        elif 'local_snapshot' in record:
            return None
        return (path, start['id']) if path.is_file() else None
    except (KeyError, TypeError, ValueError, OSError, RuntimeError, AttributeError):
        return None


def _target_qa_freshness(root, run, binding, summary):
    targets = run.get('obligation_targets')
    target_bindings = binding.get('target_bindings')
    if (not isinstance(targets, dict) or not isinstance(target_bindings, dict)
            or set(targets) != set(target_bindings) or set(targets) - set(run['obligations'])):
        raise ValueError('Rebind the target contract before validated closure')
    if not targets:
        return
    findings = {item['id']: item for item in summary.get('assessment', {}).get('findings', [])}
    evidence = {item['id']: item for item in summary.get('evidence', [])}
    root = Path(root).resolve(strict=True)

    def artifact(ref):
        if not isinstance(ref, str) or not ref or '://' in ref:
            return None
        try:
            path = Path(ref)
            if (path.as_posix() != ref.replace('\\', '/') or '..' in path.parts
                    or os.name != 'nt' and '\\' in ref):
                return None
            relative = _checkout_relative(root, path) if path.is_absolute() else path
            path = _safe_file(root, relative.as_posix())
            return path if path.is_file() else None
        except (OSError, RuntimeError, ValueError):
            return None

    actions, latest, results = {}, {}, {}
    initial_binding = run['events'][0].get('binding')
    candidate = initial_binding.get('candidate') if isinstance(initial_binding, dict) else None
    for event in run['events']:
        if event['kind'] in ('context', 'dispatch') and event.get('candidate'):
            if event['candidate'] != candidate:
                actions, latest, results = {}, {}, {}
                candidate = event['candidate']
        if event['kind'] == 'dispatch' and candidate == run['candidate']:
            effects = set(event.get('effects', []))
            obligation = event.get('cause')
            if effects.issubset({'read', 'inspect'}) and obligation in targets:
                actions[event['id']] = event
                latest[obligation] = event
        elif event['kind'] == 'result' and event.get('action_id') in actions:
            results[event['action_id']] = event
    for obligation in targets:
        qa_id = target_bindings[obligation]
        action = latest.get(obligation, {})
        result = results.get(action.get('id'), {})
        finding = findings.get(qa_id, {})
        if action.get('target') != targets[obligation]['identity']:
            raise ValueError('Target read must identify the original resource')
        if result.get('outcome') != 'observed' or finding.get('status') != 'PASS':
            raise ValueError('Target requires a current read on the original resource and matching QA finding')
        refs = result.get('evidence_refs', [])
        paths = [artifact(ref) for ref in refs]
        expected_attempt = action.get('qa_attempt_id')
        if not isinstance(expected_attempt, str) or not re.fullmatch(r'wb-read-[0-9a-f]{32}', expected_attempt):
            raise ValueError('Target read requires a freshly issued QA attempt')
        approved = set()
        for evidence_id in finding.get('evidence_ids', []):
            record = evidence.get(evidence_id, {})
            origin = _qa_evidence_origin(summary, record)
            if origin is None:
                continue
            origin_path, attempt_id = origin
            path = artifact(str(origin_path))
            digest = record.get('sha256')
            if (path is not None and path == origin_path and attempt_id == expected_attempt
                    and digest and _sha(_read_stable(path)) == digest):
                approved.add(path)
        if not paths or any(path is None or path not in approved for path in paths):
            raise ValueError('Target read does not match current QA assessment evidence')


def transfer_authority(source, target, change_id, *, expected, target_candidate, qa_cli=None, environments=None, authorized=False):
    """Move legacy-writer authority after a caller-verified relocation, without changing source files."""
    from contextlib import ExitStack
    if not authorized:
        raise PermissionError('Authority transfer requires an explicitly authorized write')
    source, target, change_id = _root(source), _root(target), _change_id(change_id)
    if source == target:
        raise ValueError('Authority transfer needs distinct checkouts')
    source_folder = _safe_file(source, 'docs/specs/' + change_id)
    target_folder = _safe_file(target, 'docs/specs/' + change_id)
    if not source_folder.is_dir() or not target_folder.is_dir():
        raise ValueError('Both legacy contract copies must exist before transfer')
    with ExitStack() as locks:
        for folder in sorted((source_folder, target_folder), key=str):
            locks.enter_context(_lock_contract(folder))
        before = get_change(source, change_id)
        replica = get_change(target, change_id)
        if (not before or not replica or before['authority_root'] != str(source)
                or replica['authority_root'] != str(source) or before['revisions'] != expected
                or replica['revisions'] != expected):
            raise ValueError('Authority or logical revisions changed before transfer')
        for field in ('source_root', 'snapshots', 'observations', 'artifacts', 'dispatches', 'dispatch_events', 'assessments'):
            if before[field] != replica[field]:
                raise ValueError('Replica lacks parity: ' + field)
        for name, digest in before['snapshots'].items():
            if name == 'portable-evidence.zip':
                continue
            if (_sha(_read_stable(source_folder / name)) != digest
                    or _sha(_read_stable(target_folder / name)) != digest):
                raise ValueError('A legacy contract changed before transfer: ' + name)
        if (not isinstance(target_candidate, str) or not target_candidate
                or not any(item.get('candidate') == target_candidate for item in before['assessments'])):
            raise ValueError('A verified historical candidate is required')
        _qa_verification(qa_cli, target_folder, target, candidate=target_candidate,
                         environments=environments, require_pass=True)
        source_db = _connect(source, create=False)
        target_db_path = paths(target, mode='local')['work']
        if source_db is None or not target_db_path.is_file() or target_db_path.is_symlink():
            raise ValueError('Both local state stores must exist')
        try:
            source_db.execute('ATTACH DATABASE ? AS target', (str(target_db_path),))
            if (source_db.execute('PRAGMA main.journal_mode').fetchone()[0].lower() == 'wal'
                    or source_db.execute('PRAGMA target.journal_mode').fetchone()[0].lower() == 'wal'):
                raise ValueError('Authority transfer requires rollback-journal databases')
            source_db.execute('BEGIN IMMEDIATE')
            for schema in ('main', 'target'):
                row = source_db.execute(f'SELECT root FROM {schema}.authorities WHERE change_id=?', (change_id,)).fetchone()
                if not row or row[0] != str(source):
                    raise ValueError('Authority changed during transfer')
                current = source_db.execute(f'SELECT spec_revision,task_revision,qa_revision FROM {schema}.changes WHERE change_id=?', (change_id,)).fetchone()
                if not current or tuple(current) != (expected['spec'], expected['task'], expected['qa']):
                    raise ValueError('Logical revisions changed during transfer')
                pointers = {item[0]: item[1] for item in source_db.execute(
                    f'SELECT name,sha256 FROM {schema}.current_snapshots WHERE change_id=?', (change_id,))}
                if pointers != before['snapshots']:
                    raise ValueError('Snapshot pointers changed during transfer')
                events = [json.loads(item[0]) for item in source_db.execute(
                    f'SELECT payload FROM {schema}.observations WHERE change_id=? ORDER BY id', (change_id,))]
                if events != before['observations']:
                    raise ValueError('Observation history changed during transfer')
                artifacts = [dict(item) for item in source_db.execute(
                    f'SELECT event_id,sha256,reference FROM {schema}.artifacts WHERE change_id=? ORDER BY event_id', (change_id,))]
                if artifacts != before['artifacts']:
                    raise ValueError('Artifacts changed during transfer')
                for table, order in (('dispatches', 'attempt_key'), ('dispatch_events', 'event_id')):
                    rows = [dict(item) for item in source_db.execute(
                        f'SELECT * FROM {schema}.{table} WHERE change_id=? ORDER BY {order}', (change_id,))]
                    if rows != before[table]:
                        raise ValueError('Dispatch history changed during transfer')
            _qa_verification(qa_cli, target_folder, target, candidate=target_candidate,
                             environments=environments, require_pass=True)
            source_db.execute('UPDATE main.authorities SET root=? WHERE change_id=?', (str(target), change_id))
            source_db.execute('UPDATE target.authorities SET root=? WHERE change_id=?', (str(target), change_id))
            source_db.commit()
        except BaseException:
            source_db.rollback()
            raise
        finally:
            source_db.close()
    return {'change_id': change_id, 'authority_root': str(target), 'candidate': target_candidate}


def _dispatch_event(db, change_id, attempt_key, kind, payload):
    from uuid import uuid4
    event = {'event_id': uuid4().hex, 'attempt_key': attempt_key, 'kind': kind, **payload}
    db.execute('INSERT INTO dispatch_events VALUES (?,?,?,?,?)',
               (change_id, event['event_id'], attempt_key, kind, _canonical(event)))
    return event


def _active_revisions(db, change_id, root):
    row = db.execute('SELECT c.*,a.root AS authority_root FROM changes c JOIN authorities a USING(change_id) '
                     'WHERE c.change_id=?', (change_id,)).fetchone()
    if row is None or row['authority_root'] != str(root):
        raise ValueError('This checkout is not the authoritative writer')
    return {'spec': row['spec_revision'], 'task': row['task_revision'], 'qa': row['qa_revision']}


def _live_plan(root, change_id, expected):
    db = _connect(root, create=False)
    if db is not None:
        try:
            row = db.execute('SELECT owner FROM changes WHERE change_id=?', (change_id,)).fetchone()
            if row and row['owner'] == 'sqlite':
                raise ValueError('SQLite-backed dispatch requires canonical contract integration')
        finally:
            db.close()
    folder = _safe_file(root, 'docs/specs/' + change_id)
    snapshots = {name: _read_stable(folder / name) for name in ('SCOPE.md', 'tasks.json', 'qa.json')}
    context = folder / 'context.sqlite'
    if context.is_file():
        if any((folder / ('context.sqlite' + suffix)).exists() for suffix in ('-wal', '-journal')):
            raise ValueError('Specification database has an active journal')
        snapshots['context.sqlite'] = _read_stable(context)
    revisions, _, tasks, qa = _revision_data(change_id, snapshots)
    if revisions != expected:
        raise ValueError('Live logical revisions differ from the checkpoint')
    return folder, tasks, qa


def _valid_key(value, label):
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}', value):
        raise ValueError(label + ' must be a stable nonempty identifier')
    return value


def _effect_target_binding(run_context, change_id, candidate, qa_cli, qa, check, target_identity, expected_values):
    """Verify the original target against the bound live contract for this check."""
    binding = run_context.get('contract_binding') if isinstance(run_context, dict) else None
    targets = run_context.get('obligation_targets') if isinstance(run_context, dict) else None
    target_bindings = binding.get('target_bindings') if isinstance(binding, dict) else None
    bindings = binding.get('bindings') if isinstance(binding, dict) else None
    contract = qa['contract']
    if (not isinstance(targets, dict) or not targets or not isinstance(target_bindings, dict)
            or set(targets) != set(target_bindings) or not isinstance(bindings, dict)
            or not isinstance(run_context.get('obligations'), list)
            or set(bindings) != set(run_context['obligations'])
            or set(targets) - set(run_context['obligations'])
            or binding.get('change_id') != change_id or binding.get('candidate') != candidate
            or binding.get('qa_cli') != str(Path(qa_cli).resolve())
            or binding.get('qa_revision') != _sha(_canonical(contract).encode())):
        raise ValueError('A current bound contract and original target are required for external effects')
    qa_ids = check.get('qa_ids')
    if (not isinstance(qa_ids, list) or not qa_ids or any(not isinstance(key, str) or not key for key in qa_ids)
            or len(set(qa_ids)) != len(qa_ids)
            or any(not isinstance(ids, list) for ids in bindings.values())):
        raise ValueError('The target check needs bound QA obligations')
    obligations = contract.get('obligations', [])
    if not isinstance(obligations, list) or any(not isinstance(item, dict) for item in obligations):
        raise ValueError('The live QA obligations are unavailable')
    available = {item.get('id'): item for item in obligations}
    if len(available) != len(obligations):
        raise ValueError('The live QA obligations are duplicated')
    expected = _canonical(expected_values)
    for qa_id in qa_ids:
        owners = [key for key, ids in bindings.items() if qa_id in ids]
        if len(owners) != 1 or owners[0] not in target_bindings:
            raise ValueError('The target check is not bound to an original obligation')
        owner = owners[0]
        primary = target_bindings[owner]
        if primary not in bindings[owner] or sum(primary in ids for ids in bindings.values()) != 1:
            raise ValueError('The original target binding is not unique')
        declared = targets[owner]
        for key in (qa_id, primary):
            obligation = available.get(key, {})
            planned = obligation.get('target')
            if (not isinstance(declared, dict) or not isinstance(planned, dict)
                    or obligation.get('blocking') is not True or not planned.get('provenance')
                    or declared.get('identity') != target_identity or planned.get('identity') != target_identity):
                raise ValueError('The effect target must match the original and QA obligation targets')
            if (_canonical(declared.get('expected_values')) != expected
                    or _canonical(planned.get('expected_values')) != expected):
                raise ValueError('The effect values must exactly match the original and QA obligation values')


def claim_dispatch(root, change_id, task_id, *, attempt_key, request_id, request_excerpt,
                   target_identity, effects, expected_revisions, candidate, qa_cli, check_id,
                   correlation, expected_values, run_id=None, run_context=None):
    """Atomically claim one ready task; the claim itself performs no external write."""
    root, change_id = _root(root), _change_id(change_id)
    task_id, attempt_key = _valid_key(task_id, 'Task ID'), _valid_key(attempt_key, 'Attempt key')
    request_id, check_id = _valid_key(request_id, 'Request ID'), _valid_key(check_id, 'Check ID')
    if run_id is not None:
        _valid_key(run_id, 'Run ID')
        if (not isinstance(run_context, dict) or run_context.get('run_id') != run_id
                or run_context.get('checkout') != str(root)
                or not isinstance(run_context.get('authorized_effects'), list)
                or not set(effects).issubset(run_context['authorized_effects'])):
            raise ValueError('Run context does not authorize this dispatch')
    elif run_context is not None:
        raise ValueError('Run context requires a run ID')
    if (not isinstance(request_excerpt, str) or not request_excerpt.strip() or len(request_excerpt) > 4000
            or not isinstance(target_identity, dict) or not target_identity
            or any(not isinstance(k, str) or not k or not isinstance(v, str) or not v for k, v in target_identity.items())
            or not isinstance(effects, list) or 'write' not in effects
            or any(not isinstance(item, str) or not item for item in effects)
            or not isinstance(expected_values, dict) or not expected_values
            or not isinstance(correlation, str) or not correlation.strip()):
        raise ValueError('Claim requires the request, target, authorized write, expected values, and correlation')
    folder = _safe_file(root, 'docs/specs/' + change_id)
    if not folder.is_dir():
        raise ValueError('Change directory is unavailable')
    with _lock_contract(folder):
        folder, plan, qa = _live_plan(root, change_id, expected_revisions)
        tasks = {item.get('id'): item for item in plan['tasks']}
        if len(tasks) != len(plan['tasks']) or task_id not in tasks:
            raise ValueError('Task is missing or duplicated')
        task = tasks[task_id]
        existing_db = _connect(root, create=True)
        try:
            active = existing_db.execute('SELECT attempt_key,payload FROM dispatches WHERE change_id=? AND task_id=? '
                "AND phase IN ('claimed','uncertain','effect_observed','reconciled') ORDER BY rowid LIMIT 1",
                (change_id, task_id)).fetchone()
            if active:
                previous = json.loads(active['payload'])
                supplied = {'task_id': task_id, 'request_id': request_id, 'request_excerpt': request_excerpt,
                            'target_identity': target_identity, 'effects': effects, 'revisions': expected_revisions,
                            'candidate': candidate, 'check_id': check_id, 'correlation': correlation,
                            'expected_values': expected_values}
                if run_id is not None:
                    supplied.update(run_id=run_id, run_context=run_context)
                if active['attempt_key'] == attempt_key and any(_canonical(previous.get(key)) != _canonical(value)
                                                               for key, value in supplied.items()):
                    raise ValueError('Attempt key already identifies a different dispatch')
                return {'claimed': False, 'attempt_key': active['attempt_key']}
        finally:
            existing_db.close()
        dependencies = [item.get('task') if isinstance(item, dict) else item for item in task.get('depends_on', [])]
        if task.get('status') != 'pending' or any(
                dependency not in tasks or tasks[dependency].get('status') != 'completed'
                or tasks[dependency].get('phase', 'completed') != 'completed' for dependency in dependencies):
            raise ValueError('Task is not ready for dispatch')
        checks = [item for item in task.get('evidence_checks', []) if item.get('id') == check_id]
        if len(checks) != 1 or not isinstance(checks[0].get('guarded_write'), dict):
            raise ValueError('The planned target-bound check is unavailable')
        check = checks[0]
        write = check['guarded_write']
        adapter = write.get('adapter')
        if adapter not in check.get('files', []):
            raise ValueError('The trusted adapter is not a declared check file')
        adapter_path = _safe_file(root, adapter)
        adapter_bytes = _read_stable(adapter_path)
        if not isinstance(write.get('config'), dict) or not isinstance(write.get('read'), dict):
            raise ValueError('The planned adapter configuration or read is missing')
        obligations = {item.get('id'): item for item in qa['contract'].get('obligations', [])}
        for key in check.get('qa_ids', []):
            obligation = obligations.get(key, {})
            planned = obligation.get('target')
            if (not isinstance(planned, dict) or planned.get('identity') != target_identity
                    or _canonical(planned.get('expected_values')) != _canonical(expected_values)
                    or not planned.get('provenance')):
                raise ValueError('Claim target and values must match the QA obligation')
        if run_id is not None:
            _effect_target_binding(run_context, change_id, candidate, qa_cli, qa, check,
                                   target_identity, expected_values)
        _qa_verification(qa_cli, folder, root, candidate=candidate)
        payload = {'change_id': change_id, 'task_id': task_id, 'attempt_key': attempt_key,
                   'request_id': request_id, 'request_excerpt': request_excerpt, 'target_identity': target_identity,
                   'effects': effects, 'revisions': expected_revisions, 'candidate': candidate,
                   'check_id': check_id, 'check': check, 'adapter': adapter, 'writer_sha256': _sha(adapter_bytes),
                   'correlation': correlation, 'expected_values': expected_values}
        if run_id is not None:
            payload.update(run_id=run_id, run_context=run_context)
        db = _connect(root, create=True)
        try:
            db.execute('BEGIN IMMEDIATE')
            if _active_revisions(db, change_id, root) != expected_revisions:
                raise ValueError('Stored logical revisions changed before dispatch')
            same = db.execute('SELECT payload FROM dispatches WHERE change_id=? AND attempt_key=?',
                              (change_id, attempt_key)).fetchone()
            if same:
                if json.loads(same[0]) != payload:
                    raise ValueError('Attempt key already identifies a different dispatch')
                db.commit()
                return {'claimed': False, 'attempt_key': attempt_key}
            active = db.execute('SELECT attempt_key FROM dispatches WHERE change_id=? AND task_id=? '
                                "AND phase IN ('claimed','uncertain','effect_observed','reconciled') ORDER BY rowid LIMIT 1",
                                (change_id, task_id)).fetchone()
            if active:
                db.commit()
                return {'claimed': False, 'attempt_key': active[0]}
            db.execute('INSERT INTO dispatches VALUES (?,?,?,?,?,?)',
                       (change_id, attempt_key, task_id, _canonical(payload), 'claimed', None))
            _dispatch_event(db, change_id, attempt_key, 'claimed', {'candidate': candidate, 'request_id': request_id,
                            'task_id': task_id, 'target_identity': target_identity, 'revisions': expected_revisions})
            db.commit()
            return {'claimed': True, 'attempt_key': attempt_key}
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()


def get_dispatch(root, change_id, attempt_key):
    root, change_id = _root(root), _change_id(change_id)
    _valid_key(attempt_key, 'Attempt key')
    db = _connect(root, create=False)
    if db is None:
        return None
    try:
        row = db.execute('SELECT * FROM dispatches WHERE change_id=? AND attempt_key=?',
                         (change_id, attempt_key)).fetchone()
        if not row:
            return None
        return {**json.loads(row['payload']), 'phase': row['phase'],
                'receipt': json.loads(row['receipt']) if row['receipt'] is not None else None,
                'events': [json.loads(item[0]) for item in db.execute(
                    'SELECT payload FROM dispatch_events WHERE change_id=? AND attempt_key=? ORDER BY rowid',
                    (change_id, attempt_key))]}
    finally:
        db.close()


def get_run_dispatches(root, run_id):
    """Locate durable attempts for a run without relying on its temporary journal."""
    root = _root(root)
    _valid_key(run_id, 'Run ID')
    db = _connect(root, create=False)
    if db is None:
        return []
    try:
        matches = []
        for row in db.execute('SELECT * FROM dispatches ORDER BY rowid'):
            payload = json.loads(row['payload'])
            if payload.get('run_id') != run_id:
                continue
            if _active_revisions(db, row['change_id'], root) != payload['revisions']:
                raise ValueError('Durable attempt revisions no longer match')
            _live_plan(root, row['change_id'], payload['revisions'])
            matches.append({**payload, 'phase': row['phase'],
                            'receipt': json.loads(row['receipt']) if row['receipt'] is not None else None})
        return matches
    finally:
        db.close()


def authorize_dispatch(root, change_id, attempt_key, *, run_id, target_identity, candidate, effects, qa_cli,
                       run_context=None):
    """Consume one durable attempt before its external action can be returned."""
    root, change_id = _root(root), _change_id(change_id)
    _valid_key(attempt_key, 'Attempt key')
    _valid_key(run_id, 'Run ID')
    folder = _safe_file(root, 'docs/specs/' + change_id)
    with _lock_contract(folder):
        db = _connect(root, create=False)
        if db is None:
            raise ValueError('Durable dispatch state is unavailable')
        try:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT payload,phase FROM dispatches WHERE change_id=? AND attempt_key=?',
                             (change_id, attempt_key)).fetchone()
            if row is None:
                raise ValueError('Unknown durable attempt')
            payload = json.loads(row['payload'])
            if row['phase'] != 'claimed':
                raise ValueError('Attempt was already authorized or requires reconciliation')
            if (payload.get('run_id') != run_id or payload['target_identity'] != target_identity
                    or payload['candidate'] != candidate):
                raise ValueError('Run, target, or candidate differs from the durable attempt')
            original = payload.get('run_context')
            context_fields = ('run_id', 'checkout', 'target', 'request_excerpt', 'intent', 'authorized_effects',
                              'obligations', 'evidence_refs', 'obligation_targets', 'contract_binding')
            if (not isinstance(original, dict) or not isinstance(run_context, dict)
                    or run_context.get('candidate') != candidate
                    or any(_canonical(original.get(key)) != _canonical(run_context.get(key))
                           for key in context_fields)):
                raise ValueError('The current run binding differs from the original target authorization')
            if (not isinstance(effects, list) or 'write' not in effects
                    or any(not isinstance(effect, str) for effect in effects)
                    or not set(effects).issubset(payload['effects'])):
                raise ValueError('External dispatch effects exceed the durable attempt authorization')
            if _active_revisions(db, change_id, root) != payload['revisions']:
                raise ValueError('Stored plan revisions changed before dispatch')
            _, plan, qa = _live_plan(root, change_id, payload['revisions'])
            task = next((item for item in plan['tasks'] if item.get('id') == payload['task_id']), None)
            if task is None or payload['check'] not in task.get('evidence_checks', []):
                raise ValueError('The planned writer changed before dispatch')
            if _sha(_read_stable(_safe_file(root, payload['adapter']))) != payload['writer_sha256']:
                raise ValueError('The writer or adapter changed before dispatch')
            _effect_target_binding(original, change_id, candidate, qa_cli, qa, payload['check'],
                                   target_identity, payload['expected_values'])
            _qa_verification(qa_cli, folder, root, candidate=candidate)
            db.execute("UPDATE dispatches SET phase='uncertain' WHERE change_id=? AND attempt_key=?",
                       (change_id, attempt_key))
            _dispatch_event(db, change_id, attempt_key, 'dispatch_authorized',
                            {'run_id': run_id, 'candidate': candidate, 'target_identity': target_identity,
                             'correlation': payload['correlation'], 'effects': effects})
            db.commit()
            return {'authorized': True, 'phase': 'uncertain', 'attempt_key': attempt_key,
                    'correlation': payload['correlation']}
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()


def record_effect(root, change_id, attempt_key, *, receipt):
    """Preserve the original effect receipt and its original candidate."""
    root, change_id = _root(root), _change_id(change_id)
    _valid_key(attempt_key, 'Attempt key')
    folder = _safe_file(root, 'docs/specs/' + change_id)
    with _lock_contract(folder):
        db = _connect(root, create=True)
        try:
            db.execute('BEGIN IMMEDIATE')
            _active_revisions(db, change_id, root)
            row = db.execute('SELECT payload,phase,receipt FROM dispatches WHERE change_id=? AND attempt_key=?',
                             (change_id, attempt_key)).fetchone()
            if row is None or not isinstance(receipt, dict):
                raise ValueError('Unknown dispatch or invalid receipt')
            payload = json.loads(row['payload'])
            if (not isinstance(receipt.get('id'), str) or not receipt['id']
                    or receipt.get('candidate') != payload['candidate']
                    or receipt.get('target_identity') != payload['target_identity']
                    or receipt.get('correlation') != payload['correlation']):
                raise ValueError('Receipt does not match the original attempt')
            encoded = _canonical(receipt)
            if row['receipt'] is not None:
                if row['receipt'] != encoded:
                    raise ValueError('Original receipt cannot be replaced')
                db.commit()
                return {'recorded': False}
            if row['phase'] not in {'claimed', 'uncertain'}:
                raise ValueError('Dispatch cannot accept a receipt in this phase')
            db.execute("UPDATE dispatches SET phase='effect_observed',receipt=? WHERE change_id=? AND attempt_key=?",
                       (encoded, change_id, attempt_key))
            _dispatch_event(db, change_id, attempt_key, 'effect_observed',
                            {'candidate': payload['candidate'], 'receipt_id': receipt['id'],
                             'target_identity': payload['target_identity'], 'correlation': payload['correlation']})
            db.commit()
            return {'recorded': True}
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()


def reconcile_effect(root, change_id, attempt_key, *, final_candidate, qa_cli, require_correlation=True):
    """Read a trusted bound adapter; never repeat the original external write."""
    import types
    root, change_id = _root(root), _change_id(change_id)
    _valid_key(attempt_key, 'Attempt key')
    if type(require_correlation) is not bool:
        raise ValueError('Correlation requirement must be explicit')
    folder = _safe_file(root, 'docs/specs/' + change_id)
    with _lock_contract(folder):
        db = _connect(root, create=True)
        try:
            row = db.execute('SELECT payload,phase,receipt FROM dispatches WHERE change_id=? AND attempt_key=?',
                             (change_id, attempt_key)).fetchone()
            if not row:
                raise ValueError('Unknown dispatch')
            payload = json.loads(row['payload'])
            result = {'status': 'INCONCLUSIVE', 'candidate': final_candidate, 'source_attempt': attempt_key}
            try:
                if not require_correlation and row['receipt'] is None:
                    raise ValueError('An unreceipted attempt requires verified operation correlation')
                if _active_revisions(db, change_id, root) != payload['revisions']:
                    raise ValueError('Stored plan revisions changed')
                _, plan, qa = _live_plan(root, change_id, payload['revisions'])
                current_task = next(item for item in plan['tasks'] if item['id'] == payload['task_id'])
                if payload['check'] not in current_task.get('evidence_checks', []):
                    raise ValueError('The planned writer changed')
                _qa_verification(qa_cli, folder, root, candidate=final_candidate)
                adapter_path = _safe_file(root, payload['adapter'])
                source = _read_stable(adapter_path)
                if _sha(source) != payload['writer_sha256']:
                    raise ValueError('The writer or adapter changed')
                module = types.ModuleType('workbench_readonly_adapter')
                module.__file__ = str(adapter_path)
                exec(compile(source, str(adapter_path), 'exec'), module.__dict__)
                bind = getattr(module, 'bind_readonly', None)
                if not callable(bind):
                    raise ValueError('A trusted read-only adapter is unavailable')
                write = payload['check']['guarded_write']
                with bind(write['config']) as resource:
                    identity = resource.identity()
                    if identity != payload['target_identity']:
                        raise ValueError('Observed target identity differs from the requested resource')
                    values = resource.read(write['read'])
                    if (not isinstance(values, dict) or any(key not in values or _canonical(values[key]) != _canonical(value)
                            for key, value in payload['expected_values'].items())):
                        raise ValueError('The authoritative target values do not satisfy the obligation')
                    operation = resource.operation_record(payload['correlation']) if require_correlation else None
                    if require_correlation and (not isinstance(operation, dict)
                            or operation.get('id') != payload['correlation'] or operation.get('status') != 'committed'):
                        raise ValueError('The original operation correlation could not be verified')
                if _read_stable(adapter_path) != source:
                    raise ValueError('The writer changed during the observation')
                _qa_verification(qa_cli, folder, root, candidate=final_candidate)
                result.update(status='PASS', target_identity=identity, observed_values=values,
                              target_observation={'identity': identity, 'source': 'Trusted read-only adapter'},
                              correlation=payload['correlation'] if require_correlation else None,
                              source='trusted read-only adapter', causal=require_correlation, qa_verdict='unassessed')
            except Exception as error:
                safe = {'Stored plan revisions changed', 'The planned writer changed',
                        'The writer or adapter changed', 'A trusted read-only adapter is unavailable',
                        'Observed target identity differs from the requested resource',
                        'The authoritative target values do not satisfy the obligation',
                        'The original operation correlation could not be verified',
                        'An unreceipted attempt requires verified operation correlation',
                        'The writer changed during the observation',
                        'QA did not verify the requested candidate and environment',
                        'QA candidate verification was unavailable'}
                result['reason'] = str(error) if str(error) in safe else 'Read-only verification failed or was unavailable'
            db.execute('BEGIN IMMEDIATE')
            if _active_revisions(db, change_id, root) != payload['revisions']:
                result = {'status': 'INCONCLUSIVE', 'candidate': final_candidate,
                          'source_attempt': attempt_key, 'reason': 'Stored plan revisions changed during observation'}
            if result['status'] == 'PASS':
                db.execute("UPDATE dispatches SET phase='reconciled' WHERE change_id=? AND attempt_key=?",
                           (change_id, attempt_key))
            _dispatch_event(db, change_id, attempt_key, 'read_only_reconciliation', result)
            db.commit()
            return result
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()


def mark_uncertain(root, change_id, attempt_key, *, reason):
    """Persist an interrupted attempt without retrying its possible effect."""
    root, change_id = _root(root), _change_id(change_id)
    _valid_key(attempt_key, 'Attempt key')
    if not isinstance(reason, str) or not reason.strip() or len(reason) > 500:
        raise ValueError('An interruption reason is required')
    folder = _safe_file(root, 'docs/specs/' + change_id)
    with _lock_contract(folder):
        db = _connect(root, create=True)
        try:
            db.execute('BEGIN IMMEDIATE')
            _active_revisions(db, change_id, root)
            row = db.execute('SELECT phase,payload FROM dispatches WHERE change_id=? AND attempt_key=?',
                             (change_id, attempt_key)).fetchone()
            if not row or row['phase'] not in {'claimed', 'effect_observed', 'uncertain'}:
                raise ValueError('Dispatch cannot be marked uncertain')
            if row['phase'] != 'uncertain':
                db.execute("UPDATE dispatches SET phase='uncertain' WHERE change_id=? AND attempt_key=?",
                           (change_id, attempt_key))
                _dispatch_event(db, change_id, attempt_key, 'uncertain',
                                {'candidate': json.loads(row['payload'])['candidate'], 'reason': reason})
            db.commit()
            return {'phase': 'uncertain'}
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()
