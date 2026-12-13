"""Install the pinned upstream mk8dx-8p release, bundled when available.

Release archives carry a verified copy of the upstream ZIP next to the
package, so building a bundle does not depend on the upstream release asset
still being downloadable. Source checkouts without the bundled copy fall
back to downloading the pinned release, and ``--eight-player-zip`` always
overrides both. An explicitly passed local ZIP is a user override: it is
read in full and may be a newer upstream release than the pin, with a
warning when it does not match. The bundled and downloaded copies always
have to match the pin.
"""

import hashlib
import sys
from io import BytesIO
from pathlib import Path
from urllib.request import Request, urlopen
from zipfile import ZipFile

from .layout import TITLE


ARCHIVE_NAME = 'mk8dx-8p-release-v0.3.0.zip'
ARCHIVE_URL = (
    'https://github.com/LorenzoMorelli/mk8dx-8p/releases/download/v0.3.0/'
    + ARCHIVE_NAME
)
ARCHIVE_SHA256 = 'cbb61fdeceaecd9b1e4c238471cf1fcde0ba04759c9e96fb62d508f562116017'
ARCHIVE_SIZE = 125111
BUNDLED_ARCHIVE = Path(__file__).resolve().parents[1] / ARCHIVE_NAME


def _pinned(data):
    return len(data) == ARCHIVE_SIZE and hashlib.sha256(data).hexdigest() == ARCHIVE_SHA256


def payload(local_zip=None, allow_unpinned=False):
    """Return upstream ZIP bytes from disk or the pinned URL.

    The bundled copy and the download must match the pinned size and
    SHA-256. An explicitly passed local ZIP may differ (for example a
    newer upstream release) when ``allow_unpinned`` is set; it is read in
    full and a warning is printed. Release packaging never allows an
    unpinned copy, so a bundled archive always matches the pin.
    """
    if local_zip is None and BUNDLED_ARCHIVE.is_file():
        local_zip = BUNDLED_ARCHIVE
        allow_unpinned = False
    if local_zip is None:
        request = Request(ARCHIVE_URL, headers={'User-Agent': 'mk8dx-8p-ctgp-installer'})
        with urlopen(request, timeout=30) as source:
            data = source.read(ARCHIVE_SIZE + 1)
    else:
        data = Path(local_zip).read_bytes()
    if _pinned(data):
        return data
    if allow_unpinned:
        print(
            f'Warning: {local_zip} is not the pinned mk8dx-8p release '
            f'({ARCHIVE_NAME}); using it as requested. Compatibility with '
            'the CTGP overlay is not verified for other upstream versions.',
            file=sys.stderr,
        )
        return data
    raise ValueError('Expected the original mk8dx-8p v0.3.0 release ZIP')


def install(exefs, local_zip=None):
    data = payload(local_zip, allow_unpinned=local_zip is not None)
    with ZipFile(BytesIO(data)) as archive:
        members = {}
        for name in ('main.npdm', 'subsdk9'):
            try:
                members[name] = archive.read(f'atmosphere/contents/{TITLE}/exefs/{name}')
            except KeyError:
                raise ValueError(
                    'The eight-player ZIP does not contain '
                    f'atmosphere/contents/{TITLE}/exefs/{name}; expected an '
                    'mk8dx-8p release ZIP'
                ) from None
    for name, member in members.items():
        (exefs / name).write_bytes(member)
