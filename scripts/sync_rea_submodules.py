#!/usr/bin/env python3
"""Project REA's nested Git submodules into the Workbench root registry."""
import argparse
import configparser
import io
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[1]
BEGIN = '# BEGIN: workbench-rea-submodules'
END = '# END: workbench-rea-submodules'
ALLOWED = {'path', 'url', 'branch', 'shallow', 'update', 'fetchRecurseSubmodules', 'ignore'}


def parse(text):
    config = configparser.RawConfigParser(interpolation=None, strict=True)
    config.optionxform = str
    config.read_string(text)
    return config


def render(root):
    nested = root / 'components/rea/.gitmodules'
    if nested.is_symlink() or not nested.is_file():
        raise ValueError('REA submodule registry is unavailable or unsafe')
    config = parse(nested.read_text(encoding='utf-8'))
    lines = [BEGIN]
    paths = set()
    for section in sorted(config.sections()):
        match = re.fullmatch(r'submodule "([^"\n]+)"', section)
        if not match:
            raise ValueError('Unexpected REA submodule section')
        values = dict(config.items(section))
        raw = values.get('path', '')
        path = PurePosixPath(raw)
        if (not raw or path.is_absolute() or path.as_posix() != raw or '..' in path.parts
                or '\\' in raw or path.parts[0] != 'third_party' or raw in paths
                or not values.get('url', '').startswith('https://') or set(values) - ALLOWED
                or any('\n' in value or '\r' in value for value in values.values())
                or values.get('update', '').startswith('!')):
            raise ValueError(f'Unsafe REA submodule entry: {section}')
        paths.add(raw)
        lines.append(f'[submodule "rea/{match.group(1)}"]')
        for key, value in values.items():
            lines.append(f'\t{key} = ' + ('components/rea/' + raw if key == 'path' else value))
    lines.append(END)
    result = subprocess.run(['git', '-C', str(root), 'ls-files', '--stage', '-z', '--', 'components/rea'],
                            capture_output=True, check=True)
    links = set()
    for entry in result.stdout.split(b'\0'):
        if not entry:
            continue
        meta, raw_path = entry.split(b'\t', 1)
        if meta.split()[0] == b'160000':
            if len(meta.split()) != 3 or meta.split()[2] != b'0':
                raise ValueError('REA has an unresolved submodule gitlink')
            links.add(raw_path.decode('utf-8'))
    expected = {'components/rea/' + path for path in paths}
    if links != expected:
        raise ValueError('REA submodule registry does not match the Git index gitlinks')
    return '\n'.join(lines) + '\n'


def synchronize(root, check):
    root = root.resolve(strict=True)
    output = root / '.gitmodules'
    if output.is_symlink():
        raise ValueError('Root submodule registry cannot be a symlink')
    old = output.read_text(encoding='utf-8') if output.exists() else ''
    block = render(root)
    if old.count(BEGIN) != old.count(END) or old.count(BEGIN) > 1:
        raise ValueError('Invalid managed REA submodule block')
    if BEGIN in old:
        prefix, after = old.split(BEGIN, 1)
        _, suffix = after.split(END, 1)
        new = prefix + block.rstrip('\n') + suffix
    else:
        new = old + ('\n' if old and not old.endswith('\n') else '') + block
    parsed = parse(new)
    declared = [parsed.get(section, 'path', fallback='') for section in parsed.sections()]
    if len(declared) != len(set(declared)):
        raise ValueError('Duplicate root submodule paths')
    changed = old != new
    if changed and not check:
        with tempfile.NamedTemporaryFile(dir=root, delete=False) as stream:
            temporary = Path(stream.name)
            try:
                stream.write(new.encode('utf-8'))
                stream.flush()
                os.fsync(stream.fileno())
                stream.close()
                os.replace(temporary, output)
            finally:
                temporary.unlink(missing_ok=True)
    return changed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='Report drift without writing')
    parser.add_argument('--root', type=Path, default=ROOT, help=argparse.SUPPRESS)
    args = parser.parse_args()
    try:
        changed = synchronize(args.root, args.check)
    except (OSError, ValueError, configparser.Error, subprocess.CalledProcessError) as error:
        parser.exit(1, f'{error}\n')
    print('REA submodule registry ' + ('differs' if changed and args.check else 'updated' if changed else 'is current'))
    return 1 if changed and args.check else 0


if __name__ == '__main__':
    sys.exit(main())
