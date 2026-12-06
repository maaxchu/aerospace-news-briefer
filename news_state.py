"""Find and update local state shared by the digest, dashboard and scheduler."""
from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import tempfile


def state_dir(project: Path) -> Path:
    """Use an existing absolute directory from data/runtime.json, or local data."""
    data = Path(project).resolve() / 'data'
    try:
        pointer = json.loads((data / 'runtime.json').read_text(encoding='utf-8'))
        target = Path(pointer['data_dir'])
        if target.is_absolute() and target.is_dir():
            return target.resolve()
    except (FileNotFoundError, ValueError, KeyError, TypeError):
        pass
    return data


def atomic_write(path: Path, contents) -> None:
    """Replace one file only after its complete new contents have reached disk."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        binary = isinstance(contents, bytes)
        with tempfile.NamedTemporaryFile(mode='wb' if binary else 'w',
                                         encoding=None if binary else 'utf-8', dir=str(path.parent),
                                         prefix='.' + path.name + '.', delete=False) as handle:
            temporary = Path(handle.name)
            handle.write(contents)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(str(temporary), str(path))
        directory = os.open(str(path.parent), os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        if temporary is not None and temporary.exists():
            temporary.unlink()


def write_json(path, value):
    atomic_write(path, json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + '\n')


@contextmanager
def file_lock(path, busy_message=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('a') as handle:
        flags = fcntl.LOCK_EX | (fcntl.LOCK_NB if busy_message is not None else 0)
        try:
            fcntl.flock(handle, flags)
        except BlockingIOError:
            raise RuntimeError(busy_message) from None
        yield


@contextmanager
def locked_state(project, lock_name, busy_message=None):
    while True:
        data = state_dir(project)
        with file_lock(data / lock_name, busy_message):
            # The installer can switch the pointer while a writer is waiting.
            if data == state_dir(project):
                yield data
                return
