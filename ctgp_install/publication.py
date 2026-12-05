"""Linux SD staging and no-replace activation on the same filesystem."""

from contextlib import contextmanager
import ctypes
import os
from pathlib import Path
import shutil
import stat
import sys


INSTALL_MARKER = '.mk8dx-8p-ctgp-installing'
RENAME_NOREPLACE = 1


def linux_renamer():
    if sys.platform != 'linux':
        raise ValueError('Automatic SD installation requires Linux. Use the manual SD copy steps.')
    try:
        rename = ctypes.CDLL(None, use_errno=True).renameat2
    except AttributeError as error:
        raise ValueError('This system lacks renameat2. Use the manual SD copy steps.') from error
    rename.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
    rename.restype = ctypes.c_int

    def move(source, target, name):
        path = os.fsencode(name)
        if rename(source, path, target, path, RENAME_NOREPLACE):
            code = ctypes.get_errno()
            raise OSError(code, os.strerror(code), name)

    return move


@contextmanager
def directory(relative, parent=None, *, create=False):
    fd = os.open('/' if parent is None else '.', os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
    try:
        parts = relative.parts[1:] if parent is None else relative.parts
        for part in parts:
            if create:
                try:
                    os.mkdir(part, dir_fd=fd)
                except FileExistsError:
                    pass
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = child
        yield fd
    finally:
        os.close(fd)


def transfer_file(bundle, staging, relative):
    with directory(relative.parent, bundle) as source_parent, directory(relative.parent, staging, create=True) as target_parent:
        fd = os.open(relative.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=source_parent)
        with os.fdopen(fd, 'rb') as source:
            if not stat.S_ISREG(os.fstat(source.fileno()).st_mode):
                raise ValueError(f'Unsupported bundle file: {relative}')
            dst = os.open(relative.name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644, dir_fd=target_parent)
            with os.fdopen(dst, 'wb') as copied:
                shutil.copyfileobj(source, copied, length=1024**2)
                copied.flush()
                os.fsync(copied.fileno())


def identity(value):
    return value.st_dev, value.st_ino


def identity_at(parent, name):
    try:
        return identity(os.stat(name, dir_fd=parent, follow_symlinks=False))
    except FileNotFoundError:
        return None


def move_directory(move, source_parent, target_parent, name, *, expected=None, record=None):
    with directory(Path(name), source_parent) as held:
        before = identity(os.fstat(held))
        if expected is not None and before != expected:
            raise ValueError(f'SD directory changed during install: {name}')
        if record is not None:
            record(before)
        move(source_parent, target_parent, name)
        if identity_at(target_parent, name) != before:
            raise ValueError(f'SD directory changed while it was being moved: {name}')


def stage_and_activate(bundle, sd, roots, entries, preflight, check_staged, check_active):
    move = linux_renamer()
    marker = Path(INSTALL_MARKER)
    with directory(sd) as sd_fd, directory(bundle) as bundle_fd:
        os.mkdir(marker, mode=0o700, dir_fd=sd_fd)
        with directory(marker, sd_fd) as staging:
            keep_marker = False
            attempted = []
            try:
                if preflight():
                    return
                for name in entries:
                    transfer_file(bundle_fd, staging, Path(name))
                check_staged(sd / marker)
                # Persist the staged directory entries before any payload becomes active.
                os.sync()
                for root in roots:
                    with directory(root.parent, staging) as old_parent, directory(root.parent, sd_fd, create=True) as new_parent:
                        move_directory(move, old_parent, new_parent, root.name,
                                       record=lambda key: attempted.append((root, key)))
                        os.fsync(new_parent)
                check_active()
                os.sync()
            except BaseException:
                try:
                    for root, expected in reversed(attempted):
                        with directory(root.parent, sd_fd) as old_parent, directory(root.parent, staging) as new_parent:
                            if identity_at(new_parent, root.name) != expected:
                                move_directory(move, old_parent, new_parent, root.name, expected=expected)
                    if attempted:
                        os.sync()
                except (OSError, ValueError) as error:
                    keep_marker = True
                    raise OSError(f'Rollback interrupted. Inspect the SD and staged files at {sd / marker}.') from error
                raise
            finally:
                if not keep_marker:
                    current_marker = os.stat(marker, dir_fd=sd_fd, follow_symlinks=False)
                    if identity(current_marker) != identity(os.fstat(staging)):
                        raise ValueError(f'SD install marker changed: {sd / marker}')
                    shutil.rmtree(marker, dir_fd=sd_fd)
