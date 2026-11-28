#!/usr/bin/env python3
"""Generate the 100x package's Workbench skills from their canonical sources."""
import argparse
import json
import os
from pathlib import Path
import re
import stat
import sys


ROOT = Path(__file__).resolve().parents[1]
SKILLS = ('project-mapper', 'new-scope', 'execute-scope', 'qa-scope')
IGNORED_DIRS = {'__pycache__', '.pytest_cache'}
COMPATIBILITY = ('Python 3.12+ with SQLite 3.37+ and Git. The 100x adapter needs Node 22+. '
                 'C# parsing and browser checks use optional dependencies.')
REPLACEMENTS = {
    ('project-mapper', 'SKILL.md'): {
        '{{PROJECT_MAPPER_SEMANTIC_WORKER_POLICY}}': 'See [worker guidance](references/worker.md) when investigating a unit.',
    },
    ('project-mapper', 'references/worker.md'): {'1–120 lines': '1 to 120 lines'},
    ('execute-scope', 'SKILL.md'): {
        '{{FAST_CODE_SUBAGENTS_POLICY}}': ('Use the host\'s permitted dispatch and the user\'s explicit model configuration. '
                                          'If no subagent is permitted or available, perform the same phase and audit locally; '
                                          'never assume a model is available.'),
        'No git, worktrees, independent QA or mandatory REFACTOR phase.':
            'No independent QA or mandatory REFACTOR phase.',
        '1. ZERO GIT: No git commands or automatic rollback/staging/commits.':
            '1. WORKERS: No git commands or automatic rollback/staging/commits. The supervisor may perform explicitly authorized repository operations separately from RED/GREEN; never inject them into a builder phase.',
    },
}


def files_under(root):
    result = {}
    if not root.is_dir() or root.is_symlink():
        raise ValueError(f'Expected a real skill directory: {root}')
    for current, dirs, files in os.walk(root, followlinks=False):
        current = Path(current)
        dirs[:] = sorted(name for name in dirs if name not in IGNORED_DIRS)
        if any((current / name).is_symlink() for name in dirs):
            raise ValueError(f'Symlinked skill directory: {current}')
        for name in sorted(files):
            path = current / name
            if path.suffix in {'.pyc', '.pyo'}:
                continue
            if path.is_symlink() or not path.is_file():
                raise ValueError(f'Unsafe skill file: {path}')
            result[path.relative_to(root).as_posix()] = path
    return result


def stamp(text, version):
    match = re.match(r'\A---\r?\n([\s\S]*?)\r?\n---', text)
    if not match:
        raise ValueError('A skill has no frontmatter')
    kept = []
    skipping = False
    for line in match.group(1).split('\n'):
        key = re.match(r'^([A-Za-z0-9_-]+):', line)
        if key:
            skipping = key.group(1) in {'license', 'compatibility', 'metadata'}
        if not skipping:
            kept.append(line)
    description = next((i for i, line in enumerate(kept) if line.startswith('description:')), None)
    if description is None:
        raise ValueError('A skill has no description')
    added = ['license: MIT', f'compatibility: {json.dumps(COMPATIBILITY)}', 'metadata:',
             '  author: "correriadev"', f'  version: {json.dumps(str(version))}',
             '  repository: "https://github.com/correriadev/agentic-workbench"']
    kept[description + 1:description + 1] = added
    return '---\n' + '\n'.join(kept) + '\n---' + text[match.end():]


def expected_tree(root):
    component = root / 'components/100x'
    version = json.loads((component / 'package.json').read_text(encoding='utf-8'))['version']
    result = {}
    for skill in SKILLS:
        for relative, source in files_under(root / 'skills' / skill).items():
            data = source.read_bytes()
            replacements = REPLACEMENTS.get((skill, relative), {})
            if replacements or relative == 'SKILL.md':
                content = data.decode('utf-8')
                for old, new in replacements.items():
                    if content.count(old) != 1:
                        raise ValueError(f'Expected one transformation in {skill}/{relative}: {old}')
                    content = content.replace(old, new)
                if relative == 'SKILL.md':
                    content = stamp(content, version)
                data = content.encode('utf-8')
            result[f'{skill}/{relative}'] = (data, stat.S_IMODE(source.stat().st_mode))
    return result


def sync(root, check):
    root = root.resolve(strict=True)
    destination = root / 'components/100x/skills'
    for parent in (root / 'components', root / 'components/100x', destination):
        if parent.is_symlink():
            raise ValueError(f'Generated skill destination traverses a symlink: {parent}')
    expected = expected_tree(root)
    actual = {}
    for skill in SKILLS:
        target = destination / skill
        if target.exists() or target.is_symlink():
            actual.update({f'{skill}/{rel}': path for rel, path in files_under(target).items()})
    extras = sorted(actual.keys() - expected.keys())
    if extras:
        raise ValueError('Unexpected files in generated skill directories; inspect before removing: ' + ', '.join(extras))
    changed = []
    for relative, (data, mode) in expected.items():
        target = destination / relative
        if (relative not in actual or actual[relative].read_bytes() != data
                or bool(actual[relative].stat().st_mode & 0o111) != bool(mode & 0o111)):
            changed.append(relative)
            if not check:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
                target.chmod(mode)
    return changed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='Report drift without writing')
    parser.add_argument('--root', type=Path, default=ROOT, help=argparse.SUPPRESS)
    args = parser.parse_args()
    try:
        changed = sync(args.root, args.check)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.exit(1, f'{error}\n')
    print(f'{len(changed)} generated skill files ' + ('differ' if args.check else 'updated'))
    if args.check and changed:
        for path in changed:
            print(path)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
