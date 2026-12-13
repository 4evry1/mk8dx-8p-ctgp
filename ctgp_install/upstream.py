"""Install the pinned upstream mk8dx-8p release, bundled when available.

Release archives carry a verified copy of the upstream ZIP next to the
package, so building a bundle does not depend on the upstream release asset
still being downloadable. Source checkouts without the bundled copy fall
back to downloading the pinned release, and ``--eight-player-zip`` always
overrides both.
"""

import hashlib
from io import BytesIO
from pathlib import Path
from urllib.request import Request, urlopen
from zipfile import ZipFile

from .layout import TITLE


ARCHIVE_NAME = 'mk8dx-8p-release-v0.1.0.zip'
ARCHIVE_URL = (
    'https://github.com/LorenzoMorelli/mk8dx-8p/releases/download/v0.1.0/'
    + ARCHIVE_NAME
)
ARCHIVE_SHA256 = '26111d1543f8207d95da2b448e43bdd76f0bdc76295fab03faf05360f1873cb1'
ARCHIVE_SIZE = 118294
BUNDLED_ARCHIVE = Path(__file__).resolve().parents[1] / ARCHIVE_NAME


def payload(local_zip=None):
    """Return the verified upstream ZIP bytes from disk or the pinned URL."""
    if local_zip is None and BUNDLED_ARCHIVE.is_file():
        local_zip = BUNDLED_ARCHIVE
    if local_zip is None:
        request = Request(ARCHIVE_URL, headers={'User-Agent': 'mk8dx-8p-ctgp-installer'})
        with urlopen(request, timeout=30) as source:
            data = source.read(ARCHIVE_SIZE + 1)
    else:
        with Path(local_zip).open('rb') as source:
            data = source.read(ARCHIVE_SIZE + 1)
    if len(data) != ARCHIVE_SIZE or hashlib.sha256(data).hexdigest() != ARCHIVE_SHA256:
        raise ValueError('Expected the original mk8dx-8p v0.1.0 release ZIP')
    return data


def install(exefs, local_zip=None):
    with ZipFile(BytesIO(payload(local_zip))) as archive:
        for name in ('main.npdm', 'subsdk9'):
            data = archive.read(f'atmosphere/contents/{TITLE}/exefs/{name}')
            (exefs / name).write_bytes(data)
