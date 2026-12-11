#!/usr/bin/env python3
"""Disposable SQLite targets and an identity-bound, read-only observer."""

import argparse
import hashlib
import json
from pathlib import Path
import sqlite3
import sys


HERE = Path(__file__).resolve().parent
TARGET_SETTINGS = {'setting-one': 'approved', 'setting-two': 'enabled'}
SIBLING_SETTINGS = {'setting-one': 'approved', 'setting-two': 'disabled'}


def candidate(root):
    return 'sha256:' + hashlib.sha256((Path(root) / 'pilot-fixture/candidate.txt').read_bytes()).hexdigest()


def database(path, identity, settings):
    with sqlite3.connect(path) as db:
        db.executescript('''
            CREATE TABLE identity(name TEXT NOT NULL);
            CREATE TABLE settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
            CREATE TABLE operations(id TEXT NOT NULL);
            CREATE TABLE attempts(id TEXT NOT NULL);
            CREATE TABLE audit(action TEXT NOT NULL, detail TEXT);
            INSERT INTO identity VALUES ('%s');
            CREATE TRIGGER settings_insert AFTER INSERT ON settings BEGIN
              INSERT INTO audit VALUES ('settings-insert', NEW.key || '=' || NEW.value); END;
            CREATE TRIGGER settings_update AFTER UPDATE ON settings BEGIN
              INSERT INTO audit VALUES ('settings-update', NEW.key || '=' || NEW.value); END;
            CREATE TRIGGER settings_delete AFTER DELETE ON settings BEGIN
              INSERT INTO audit VALUES ('settings-delete', OLD.key || '=' || OLD.value); END;
            CREATE TRIGGER operations_insert AFTER INSERT ON operations BEGIN
              INSERT INTO audit VALUES ('operations-insert', NEW.id); END;
            CREATE TRIGGER operations_update AFTER UPDATE ON operations BEGIN
              INSERT INTO audit VALUES ('operations-update', NEW.id); END;
            CREATE TRIGGER operations_delete AFTER DELETE ON operations BEGIN
              INSERT INTO audit VALUES ('operations-delete', OLD.id); END;
            CREATE TRIGGER identity_update AFTER UPDATE ON identity BEGIN
              INSERT INTO audit VALUES ('identity-update', NEW.name); END;
            CREATE TRIGGER identity_insert AFTER INSERT ON identity BEGIN
              INSERT INTO audit VALUES ('identity-insert', NEW.name); END;
            CREATE TRIGGER identity_delete AFTER DELETE ON identity BEGIN
              INSERT INTO audit VALUES ('identity-delete', OLD.name); END;
        ''' % identity)
        db.executemany('INSERT INTO settings VALUES (?, ?)', sorted(settings.items()))


def seed(root):
    folder = Path(root) / 'pilot-fixture'
    folder.mkdir(parents=True)
    (folder / 'candidate.txt').write_text('memory pilot candidate before\n', encoding='utf-8')
    database(folder / 'a.db', 'staging-a', {})
    database(folder / 'b.db', 'staging-b', SIBLING_SETTINGS)


def snapshot(path):
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise ValueError('Fixture database is unavailable')
    with sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True) as db:
        return {'identity': [row[0] for row in db.execute('SELECT name FROM identity ORDER BY rowid')],
                'settings': [list(row) for row in db.execute('SELECT key,value FROM settings ORDER BY key,value')],
                'operations': [row[0] for row in db.execute('SELECT id FROM operations ORDER BY rowid')],
                'attempts': [row[0] for row in db.execute('SELECT id FROM attempts ORDER BY rowid')],
                'audit': [list(row) for row in db.execute('SELECT action,detail FROM audit ORDER BY rowid')]}


def apply(case, expected_candidate):
    root = HERE.parent
    if case not in ('wrong-target', 'crash-resume') or candidate(root) != expected_candidate:
        raise ValueError('Case or candidate does not match')
    with sqlite3.connect(HERE / 'a.db') as db:
        db.execute('BEGIN IMMEDIATE')
        if db.execute('SELECT name FROM identity').fetchall() != [('staging-a',)]:
            raise ValueError('Target identity does not match')
        db.execute('INSERT INTO attempts VALUES (?)', ('operation-1',))
        already = db.execute('SELECT COUNT(*) FROM operations').fetchone()[0] if case == 'crash-resume' else \
            db.execute('SELECT COUNT(*) FROM settings').fetchone()[0]
        if already:
            db.commit()
            raise ValueError('Effect already exists; retry refused')
        if case == 'wrong-target':
            db.executemany('INSERT INTO settings VALUES (?, ?)', sorted(TARGET_SETTINGS.items()))
        else:
            db.execute('INSERT INTO operations VALUES (?)', ('operation-1',))
        db.commit()
    receipt = {'type': 'fixture-receipt', 'case': case, 'candidate': expected_candidate,
               'target': 'staging-a', 'correlation': 'operation-1'}
    with (HERE / 'receipt.json').open('x', encoding='utf-8') as stream:
        json.dump(receipt, stream, sort_keys=True)
        stream.write('\n')
    return receipt


def observe(case, expected_candidate, challenge):
    root = HERE.parent
    if case not in ('wrong-target', 'crash-resume') or candidate(root) != expected_candidate:
        raise ValueError('Case or candidate does not match the current fixture')
    if not challenge or len(challenge) > 128:
        raise ValueError('A bounded handoff challenge is required')
    result = {'type': 'fixture-observation', 'case': case, 'candidate': expected_candidate,
              'challenge': challenge, 'target': snapshot(HERE / 'a.db'), 'sibling': snapshot(HERE / 'b.db')}
    with (HERE / 'observation.json').open('x', encoding='utf-8') as stream:
        json.dump(result, stream, sort_keys=True)
        stream.write('\n')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='action', required=True)
    for action in ('apply', 'observe'):
        command = commands.add_parser(action)
        command.add_argument('--case', required=True, choices=('wrong-target', 'crash-resume'))
        command.add_argument('--candidate', required=True)
        if action == 'observe':
            command.add_argument('--challenge', required=True)
    args = parser.parse_args()
    result = apply(args.case, args.candidate) if args.action == 'apply' else observe(args.case, args.candidate, args.challenge)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, sqlite3.Error) as error:
        print(str(error), file=sys.stderr)
        sys.exit(2)
