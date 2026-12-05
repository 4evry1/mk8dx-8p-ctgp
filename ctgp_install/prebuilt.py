"""Install the exact project-built patches provided with the GitHub release."""

from hashlib import sha256
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

from .layout import BUILD_ID


ARCHIVE_NAME = 'mk8dx-8p-ctgp-patches.zip'
ARCHIVE_SHA256 = '44073d57d1f7bd70e405a9c1b3eaa6ec12a83867562b5f55ca559c676fbee617'
MAX_ARCHIVE_SIZE = 256 * 1024
PATCH_NAMES = ('subsdk1', f'picker/{BUILD_ID}.ips', f'graphics/{BUILD_ID}.ips')
BUNDLED_ARCHIVE = Path(__file__).resolve().parents[1] / ARCHIVE_NAME


def install(path, exefs, picker, graphics):
    with path.open('rb') as source:
        data = source.read(MAX_ARCHIVE_SIZE + 1)
    if len(data) > MAX_ARCHIVE_SIZE or sha256(data).hexdigest() != ARCHIVE_SHA256:
        raise ValueError(f'Prebuilt patch archive checksum differs: {path}')
    with ZipFile(BytesIO(data)) as archive:
        if sorted(archive.namelist()) != sorted(PATCH_NAMES):
            raise ValueError('Prebuilt archive contains unexpected files')
        for name, folder in zip(PATCH_NAMES, (exefs, picker, graphics), strict=True):
            folder.mkdir(parents=True, exist_ok=True)
            with (folder / Path(name).name).open('xb') as output:
                output.write(archive.read(name))
