#!/usr/bin/env python3
"""Verify integration guides and runtime pins, optionally checking the fork heads."""
import argparse
import json
from pathlib import Path
import re
import subprocess


ROOT = Path(__file__).resolve().parents[1]
OID = re.compile(r'[0-9a-f]{40}')
GITHUB_REPO = re.compile(r'https://github\.com/[\w.-]+/[\w.-]+\.git')


def git(root, *args):
    try:
        result = subprocess.run(['git', '-C', str(root), *args], capture_output=True, text=True, timeout=45)
    except subprocess.TimeoutExpired as error:
        raise ValueError(f'Git {args[0]} timed out in {root}') from error
    if result.returncode:
        raise ValueError(result.stderr.strip() or f'Git {args[0]} failed')
    return result.stdout


def index_entries(root, directory, expected_mode):
    entries = {}
    for entry in git(root, 'ls-files', '--stage', '-z', '--', directory).split('\0'):
        if not entry:
            continue
        metadata, path = entry.split('\t', 1)
        mode, oid, stage = metadata.split()
        if mode != expected_mode or stage != '0' or not OID.fullmatch(oid):
            raise ValueError(f'{path}: expected one resolved Git entry with mode {expected_mode}')
        entries[path] = oid
    return entries


def submodule_config(root):
    if (root / '.gitmodules').is_symlink():
        raise ValueError('.gitmodules must be a regular file')
    modules = {}
    entries = git(root, 'config', '--null', '--file', '.gitmodules', '--list').split('\0')
    for entry in filter(None, entries):
        key, _, value = entry.partition('\n')
        if key in modules:
            raise ValueError(f'Duplicate Git submodule setting: {key}')
        modules[key] = value
    return modules


def check(root, online=False):
    root = root.resolve(strict=True)
    source = json.loads((root / 'upstreams/sources.json').read_text(encoding='utf-8'))
    if source.get('version') != 2 or not source.get('components') or not isinstance(source['components'], list):
        raise ValueError('Invalid upstream source registry')
    if (root / 'runtimes').is_symlink():
        raise ValueError('Runtime paths must be inside the Workbench checkout')

    pins = index_entries(root, 'runtimes', '160000')
    guides = set(index_entries(root, 'components', '100644'))
    modules = {}
    results = []
    for item in source['components']:
        name, prefix, fork, ref = (item[key] for key in ('id', 'prefix', 'fork', 'ref'))
        if (not re.fullmatch(r'[a-z0-9-]+', name) or prefix != f'runtimes/{name}'
                or not GITHUB_REPO.fullmatch(fork) or not GITHUB_REPO.fullmatch(item['url'])
                or not ref.startswith('refs/heads/') or prefix not in pins):
            raise ValueError(f'Invalid component entry or missing gitlink: {name!r}')
        pin = pins.pop(prefix)
        settings = {'path': prefix, 'url': fork, 'shallow': 'true', 'fetchrecursesubmodules': 'false'}
        modules.update({f'submodule.{prefix}.{key}': value for key, value in settings.items()})

        local = root / prefix
        if local.is_symlink():
            raise ValueError(f'Unsafe component path: {prefix}')
        initialized = (local / '.git').exists()
        if initialized:
            if git(local, 'rev-parse', 'HEAD').strip() != pin:
                raise ValueError(f'{prefix} differs from the pinned commit {pin}; run git submodule update --init -- {prefix}')
            if git(local, 'status', '--porcelain', '--untracked-files=no', '--ignore-submodules=all').strip():
                raise ValueError(f'{prefix} has local changes; use a separate fork checkout to edit it')
        results.append({'id': name, 'pin': pin, 'fork': fork, 'initialized': initialized, 'status': 'verified'})
    if pins or submodule_config(root) != modules:
        raise ValueError('Component gitlinks, .gitmodules and upstreams/sources.json must agree')
    if guides != {f"components/{item['id']}/README.md" for item in source['components']}:
        raise ValueError('components/ must contain exactly one README.md per registered fork')

    if online:
        for item, result in zip(source['components'], results):
            remote = git(root, 'ls-remote', item['fork'], item['ref']).strip().split()
            if len(remote) != 2 or not OID.fullmatch(remote[0]) or remote[1] != item['ref']:
                raise ValueError(f"{item['id']}: fork ref could not be verified")
            result.update(remote=remote[0], status='current' if remote[0] == result['pin'] else 'changed')
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--online', action='store_true', help='Compare each fork head with the pinned commit')
    parser.add_argument('--root', type=Path, default=ROOT, help=argparse.SUPPRESS)
    args = parser.parse_args()
    try:
        print(json.dumps(check(args.root, args.online), indent=2))
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        parser.exit(1, f'{error}\n')


if __name__ == '__main__':
    main()
