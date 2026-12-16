"""Inventory versioned guidance and retain explicit review dispositions."""
import hashlib
import re
from pathlib import Path, PurePosixPath, PureWindowsPath
import stat


STATUSES = {'updated', 'already_accurate', 'unresolved'}


def _relative(value):
    if (not isinstance(value, str) or not value or '\\' in value
            or PureWindowsPath(value).is_absolute()):
        raise ValueError('Expected a project-relative guidance path')
    relative = PurePosixPath(value)
    if relative.is_absolute() or relative.as_posix() != value or '..' in relative.parts:
        raise ValueError('Expected a project-relative guidance path')
    return relative


def _path(root, relative):
    current = root
    for part in relative.parts:
        current = current / part
        info = current.lstat()
        if (stat.S_ISLNK(info.st_mode)
                or getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
            raise ValueError('Guidance path traverses a link')
    if not current.is_file():
        raise ValueError('Guidance path is not a file')
    return current


def _owner(path):
    if path.name in {'AGENTS.md', 'CLAUDE.md'} or path.parts[:2] == ('.agents', 'ops'):
        return 'orchestrator'
    if (path.as_posix() in {'README.md', 'docs/.graph.json'}
            or path.parts[0] == 'docs' and path.suffix.lower() == '.md'):
        return 'project-mapper'
    return None


def _names(values):
    if not isinstance(values, (list, tuple)) or any(not isinstance(x, str) or not x for x in values):
        raise ValueError('Names must be a list of nonempty strings')
    return list(dict.fromkeys(values))


def _contains_name(text, name):
    token = r'[\w-]'
    left = rf'(?<!{token})' if re.match(token, name[0]) else ''
    right = rf'(?!{token})' if re.match(token, name[-1]) else ''
    return re.search(left + re.escape(name) + right, text) is not None


def inventory(root, tracked_paths, *, old_names, new_names):
    """Read the caller's tracked paths; no surface is assumed semantically accurate."""
    root = Path(root)
    if root.is_symlink() or not root.is_dir():
        raise ValueError('Project root must be a real directory')
    old_names, new_names = _names(old_names), _names(new_names)
    if not isinstance(tracked_paths, (list, tuple)):
        raise ValueError('Tracked paths must be a list')
    surfaces = []
    relatives = [_relative(value) for value in tracked_paths]
    for relative in sorted(set(relatives)):
        owner = _owner(relative)
        if owner is None:
            continue
        try:
            data = _path(root, relative).read_bytes()
        except FileNotFoundError:
            data = None
        text = data.decode('utf-8') if data is not None else ''
        surfaces.append(dict(path=relative.as_posix(), owner=owner,
                             old_names=[name for name in old_names if _contains_name(text, name)],
                             new_names=[name for name in new_names if _contains_name(text, name)],
                             content_sha256=hashlib.sha256(data).hexdigest() if data is not None else None,
                             status='unresolved',
                             reason='' if data is not None else 'Tracked guidance is missing from the checkout.',
                             evidence=[]))
    return dict(version=1, old_names=old_names, new_names=new_names, surfaces=surfaces)


def set_disposition(report, path, *, status, reason, evidence):
    """Record a reviewer decision; the inventory never edits guidance."""
    if (status not in STATUSES or not isinstance(reason, str) or not reason.strip()
            or not isinstance(evidence, list)
            or any(not isinstance(item, str) or not item.strip() for item in evidence)
            or status != 'unresolved' and not evidence):
        raise ValueError('A disposition requires a status, reason, and supporting evidence')
    matches = [entry for entry in report['surfaces'] if entry['path'] == path]
    if len(matches) != 1:
        raise ValueError('Disposition must identify one inventoried surface')
    matches[0].update(status=status, reason=reason, evidence=list(evidence))
    return matches[0]
