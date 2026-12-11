"""Adapt opt-in contract commands to the checkout's live SQLite documents."""
import importlib.util
from pathlib import Path


def _state():
    path = Path(__file__).with_name('state.py')
    spec = importlib.util.spec_from_file_location('workbench_contract_state', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _identity(folder):
    folder = Path(folder)
    if (folder.is_symlink() or folder.parent.name != 'specs' or folder.parent.parent.name != 'docs'
            or not folder.is_dir()):
        raise ValueError('SQLite contracts require a safe docs/specs change directory')
    root = folder.parents[2].resolve(strict=True)
    if folder.resolve(strict=True) != root / 'docs' / 'specs' / folder.name:
        raise ValueError('SQLite contract path traverses a symlink')
    return root, folder.name


def read(path):
    path = Path(path)
    root, change = _identity(path.parent)
    return _state().read_canonical(root, change, path.name)


def require_authority(folder, *, write=False):
    root, change = _identity(folder)
    value = _state().get_change(root, change)
    if not value or value['owner'] != 'sqlite':
        raise ValueError('SQLite is not authoritative for this change')
    if write and value['authority_root'] != str(root):
        raise ValueError('This checkout is not the authoritative writer')
    return value


def write(path, value, *, expected):
    path = Path(path)
    root, change = _identity(path.parent)
    return _state().write_canonical(root, change, path.name, value, expected=expected, authorized=True)
