"""Verify bundles and copy only this project's Atmosphère payload to a mounted SD."""

from hashlib import file_digest
from pathlib import Path
import json
import os
import stat

from .layout import BUILD_ID, PACKAGE_MANIFEST, PAYLOAD_ROOTS, asset_path
from .publication import stage_and_activate


def sha256(path):
    with path.open('rb') as source:
        return file_digest(source, 'sha256').hexdigest()


def has_link(path):
    try:
        value = path.lstat()
    except FileNotFoundError:
        return False
    return stat.S_ISLNK(value.st_mode) or bool(
        getattr(value, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def rooted(base, relative):
    for part in relative.parts:
        base /= part
        if has_link(base):
            raise ValueError(f'Linked path is not a supported install target: {base}')
    return base


def files_below(base, installed=False):
    result = set()
    for relative in PAYLOAD_ROOTS:
        root = rooted(base, relative)
        if not root.is_dir():
            raise ValueError(f'Missing bundle directory {root}')
        for path in root.rglob('*'):
            if has_link(path):
                raise ValueError(f'Linked file or directory in bundle: {path}')
            if path.is_file():
                name = path.relative_to(base)
                if installed and name == PAYLOAD_ROOTS[0] / 'romfs_metadata.bin':
                    continue
                result.add(name.as_posix())
            elif not path.is_dir():
                raise ValueError(f'Unsupported bundle entry {path}')
    return result


def seal(bundle):
    entries = {name: sha256(bundle / name) for name in sorted(files_below(bundle))}
    (bundle / PACKAGE_MANIFEST).write_text(json.dumps(entries, indent=2) + '\n', encoding='utf-8')


def load_manifest(bundle):
    path = rooted(bundle, Path(PACKAGE_MANIFEST))
    limit = 1024**2
    if not stat.S_ISREG(path.lstat().st_mode):
        raise ValueError('Bundle manifest must be a regular file')
    flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
    fd = os.open(path, flags)
    with os.fdopen(fd, 'rb') as source:
        if not stat.S_ISREG(os.fstat(source.fileno()).st_mode):
            raise ValueError('Bundle manifest must be a regular file')
        blob = source.read(limit + 1)
    if len(blob) > limit:
        raise ValueError('Bundle manifest is larger than expected')
    entries = json.loads(blob)
    if not isinstance(entries, dict) or not entries:
        raise ValueError('Bundle manifest is empty or invalid')
    if set(entries) != files_below(bundle):
        raise ValueError('Bundle files differ from the manifest')
    for name in entries:
        asset_path(name)
    return entries


def check_files(base, entries):
    for name, digest in entries.items():
        path = rooted(base, Path(name))
        if not path.is_file() or sha256(path) != digest:
            raise ValueError(f'File missing or checksum differs: {path}')


def verify(bundle, destination=None):
    entries = load_manifest(bundle)
    if destination is None:
        check_files(bundle, entries)
    else:
        check_installed(destination, entries)
    return len(entries)


def check_foreign_patches(sd, targets):
    patch_root = rooted(sd, Path('atmosphere/exefs_patches'))
    if patch_root.is_dir():
        for directory in patch_root.iterdir():
            if directory in targets:
                continue
            if has_link(directory):
                raise ValueError(f'Linked IPS directory on SD: {directory}')
            if any(targets_main(path) for path in directory.glob('*')):
                raise ValueError(f'Existing 4.0.1 patch in {directory}. Back it up off the SD before installing.')


def targets_main(path):
    if path.suffix.casefold() not in {'.ips', '.ips32'} or not 2 <= len(path.stem) <= 64:
        return False
    try:
        candidate = bytes.fromhex(path.stem)
    except ValueError:
        return False
    return candidate.ljust(32, b'\0') == bytes.fromhex(BUILD_ID).ljust(32, b'\0')


def check_installed(sd, entries):
    check_foreign_patches(sd, [rooted(sd, relative) for relative in PAYLOAD_ROOTS])
    if files_below(sd, installed=True) != set(entries):
        raise ValueError('Installed files differ from the bundle manifest')
    check_files(sd, entries)


def install(bundle, sd):
    if not rooted(sd, Path('atmosphere/package3')).is_file():
        raise ValueError('Expected the root of a mounted Atmosphère SD card (atmosphere/package3)')
    entries = load_manifest(bundle)

    def preflight():
        targets = [rooted(sd, relative) for relative in PAYLOAD_ROOTS]
        check_foreign_patches(sd, targets)
        if all(target.is_dir() for target in targets):
            check_installed(sd, entries)
            return True
        if any(target.exists() for target in targets):
            paths = ', '.join(str(target) for target in targets if target.exists())
            raise ValueError(f'Existing Mario Kart mod paths: {paths}. Back them up off the SD before installing.')
        check_files(bundle, entries)
        return False

    def check_staged(stage):
        if files_below(stage) != set(entries):
            raise ValueError('Staged files differ from the bundle manifest')
        check_files(stage, entries)

    title, picker, graphics = PAYLOAD_ROOTS
    stage_and_activate(bundle, sd, (title, graphics, picker), entries, preflight, check_staged,
                       lambda: check_installed(sd, entries))
    return len(entries)
