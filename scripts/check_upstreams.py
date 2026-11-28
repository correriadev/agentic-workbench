#!/usr/bin/env python3
"""Verify recorded subtree baselines; optionally check their remote heads."""
import argparse
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
OID = re.compile(r'[0-9a-f]{40}')


def git(root, *args):
    result = subprocess.run(['git', '-C', str(root), *args], capture_output=True, text=True, timeout=45)
    if result.returncode:
        raise ValueError(result.stderr.strip() or 'Git command failed')
    return result.stdout


def subtree_baseline(root, prefix):
    messages = git(root, 'log', '--format=%B%x00', '--grep=^git-subtree-dir: ' + re.escape(prefix) + '$', 'HEAD')
    for message in messages.split('\0'):
        if f'git-subtree-dir: {prefix}' not in message.splitlines():
            continue
        for line in message.splitlines():
            if line.startswith('git-subtree-split: '):
                return line.removeprefix('git-subtree-split: ')
    raise ValueError(f'No subtree history found for {prefix}')


def check(root, online=False):
    root = root.resolve(strict=True)
    source = json.loads((root / 'upstreams/sources.json').read_text(encoding='utf-8'))
    if source.get('version') != 1 or not isinstance(source.get('components'), list):
        raise ValueError('Invalid upstream source registry')
    results = []
    seen_ids, seen_paths = set(), set()
    for item in source['components']:
        name, prefix = item['id'], item['prefix']
        path = PurePosixPath(prefix)
        if (not isinstance(name, str) or not re.fullmatch(r'[a-z0-9-]+', name)
                or not isinstance(prefix, str) or path.is_absolute() or path.as_posix() != prefix
                or '..' in path.parts or len(path.parts) != 2 or path.parts[0] != 'components'
                or item.get('method') != 'subtree-squash' or not OID.fullmatch(item.get('integrated', ''))
                or (item.get('reviewed') is not None and not OID.fullmatch(item['reviewed']))
                or not item.get('url', '').startswith('https://github.com/')
                or not item.get('ref', '').startswith('refs/heads/') or name in seen_ids or prefix in seen_paths):
            raise ValueError(f'Invalid upstream entry: {name!r}')
        seen_ids.add(name)
        seen_paths.add(prefix)
        local = root.joinpath(*path.parts)
        if local.is_symlink() or not local.is_dir():
            raise ValueError(f'Component directory is unavailable or unsafe: {prefix}')
        baseline = subtree_baseline(root, prefix)
        if baseline != item['integrated']:
            raise ValueError(f'{name}: recorded integrated commit differs from subtree history')
        result = {'id': name, 'integrated': baseline, 'reviewed': item['reviewed'], 'status': 'verified'}
        if online:
            remote = git(root, 'ls-remote', item['url'], item['ref']).strip().split()
            if len(remote) != 2 or not OID.fullmatch(remote[0]) or remote[1] != item['ref']:
                raise ValueError(f'{name}: remote ref could not be verified')
            result.update(remote=remote[0], status='current' if remote[0] == baseline else 'changed')
        results.append(result)
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--online', action='store_true', help='Compare each official remote ref')
    parser.add_argument('--root', type=Path, default=ROOT, help=argparse.SUPPRESS)
    args = parser.parse_args()
    try:
        print(json.dumps(check(args.root, args.online), indent=2))
    except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired) as error:
        parser.exit(1, f'{error}\n')


if __name__ == '__main__':
    main()
