"""Shared overlay layout and portable names for archive and SD paths."""

from pathlib import Path, PurePosixPath


TITLE = '0100152000022000'
GAME_VERSION = '4.0.1'
BUILD_ID = '158C0C7399AABD7BF83795C2EF3484C7'
PACKAGE_MANIFEST = 'bundle-sha256.json'
PAYLOAD_ROOTS = (
    Path('atmosphere/contents', TITLE),
    Path('atmosphere/exefs_patches/mk8dx-401-ctgp-picker'),
    Path('atmosphere/exefs_patches/mk8dx-401-ctgp-graphics-buffer'),
)

WINDOWS_DEVICE_NAMES = {'CON', 'PRN', 'AUX', 'NUL'} | {
    f'{prefix}{number}' for prefix in ('COM', 'LPT') for number in range(1, 10)
}


def asset_path(name):
    parts = name.split('/')
    if (any(part in {'', '.', '..'} or part.endswith((' ', '.')) for part in parts)
            or any(part.split('.', 1)[0].upper() in WINDOWS_DEVICE_NAMES for part in parts)
            or any(c in name for c in '\\:<>"|?*')
            or any(ord(c) < 32 for c in name) or not name.isascii()):
        raise ValueError(f'Unsafe archive name {name!r}')
    return PurePosixPath(*parts)
