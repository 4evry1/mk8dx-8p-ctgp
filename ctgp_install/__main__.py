"""Build and install an eight-player CTGP Deluxe overlay for Switch 1."""

import argparse
import hashlib
from io import BytesIO
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.request import Request, urlopen
from zipfile import BadZipFile, ZipFile

from . import prebuilt, sd
from .archives import Pfs, ctgp_archive, extract_assets, hash_region, read_at
from .layout import PAYLOAD_ROOTS, TITLE
from .patches import PICKER, build_patches


UPSTREAM_ZIP = (
    'https://github.com/LorenzoMorelli/mk8dx-8p/releases/download/v0.1.0/'
    'mk8dx-8p-release-cfd47bb.zip'
)
UPSTREAM_SHA256 = '26111d1543f8207d95da2b448e43bdd76f0bdc76295fab03faf05360f1873cb1'
UPSTREAM_SIZE = 118294

# The CNMT and program fingerprints identify the supported retail game and update.
# PFS0 container names, alignment, certificates and tickets can vary by dumper.
BASE_NSP = (
    '4ab8e1624f331b306abcc07d9cf42119fecac642ae92599dffcd01cb2692ebf7',
    4096, 'e1ace5248218fa6393ec1637ce8c2c7943fb1d126c2dea93135d641cfd692183', 7242874880,
)
UPDATE_NSP = (
    'f6b0e9c108413934cc4ea53fbef207db59cc26a3a2a2f463bcf234c436aa5779',
    9728, '9b5ca1863da58ddfa3012591878ef6704cc1f39525d50b6c4252c550233a83b5', 4848707072,
)


def verify_nsp(path, spec, label):
    digest, metadata_size, program_hash, program_size = spec
    with path.open('rb') as source:
        entries = Pfs(source).files
        metadata = entries.get(digest[:32] + '.cnmt.nca')
        content = entries.get(program_hash[:32] + '.nca')
        if (metadata is None or metadata.size != metadata_size or content is None
                or content.size != program_size or hashlib.sha256(read_at(source, metadata)).hexdigest() != digest):
            raise ValueError(f'Expected an unmodified Mario Kart 8 Deluxe {label} NSP: {path}')
        if hash_region(source, content) != program_hash:
            raise ValueError(f'Mario Kart 8 Deluxe {label} program checksum differs: {path}')


def install_eight_player(exefs, local_zip):
    if local_zip is None:
        req = Request(UPSTREAM_ZIP, headers={'User-Agent': 'mk8dx-8p-ctgp-installer'})
        with urlopen(req, timeout=30) as source:
            payload = source.read(UPSTREAM_SIZE + 1)
    else:
        with local_zip.open('rb') as source:
            payload = source.read(UPSTREAM_SIZE + 1)
    if len(payload) != UPSTREAM_SIZE or hashlib.sha256(payload).hexdigest() != UPSTREAM_SHA256:
        raise ValueError('Expected the original mk8dx-8p v0.1.0 release ZIP')
    with ZipFile(BytesIO(payload)) as archive:
        for name in ('main.npdm', 'subsdk9'):
            data = archive.read(f'atmosphere/contents/{TITLE}/exefs/{name}')
            (exefs / name).write_bytes(data)


def build(args):
    print('Checking the base game and 4.0.1 update program checksums', flush=True)
    verify_nsp(args.base, BASE_NSP, 'base game')
    verify_nsp(args.update, UPDATE_NSP, '4.0.1 update (v1507328)')
    out = args.output.resolve()
    if out.exists():
        raise ValueError(f'Output already exists: {out}')
    out.parent.mkdir(parents=True, exist_ok=True)
    lock = out.with_name(f'.{out.name}.building')
    lock.mkdir()
    try:
        with TemporaryDirectory(prefix='mk8dx-', dir=out.parent) as temp:
            work = Path(temp)
            bundle = work / 'bundle'
            title = bundle / PAYLOAD_ROOTS[0]
            exefs = title / 'exefs'
            exefs.mkdir(parents=True)
            install_eight_player(exefs, args.eight_player_zip)
            archive = args.patch_zip
            if archive is None and args.zig is None and prebuilt.BUNDLED_ARCHIVE.is_file():
                archive = prebuilt.BUNDLED_ARCHIVE
            picker, graphics = (bundle / relative for relative in PAYLOAD_ROOTS[1:])
            if archive is not None:
                print('Checking and installing the prebuilt patches', flush=True)
                prebuilt.install(archive, exefs, picker, graphics)
            else:
                if not (PICKER / 'slots.inc').is_file():
                    if args.zig is not None:
                        raise ValueError('Compile from a source checkout, or run the installer without --zig to use its patches.')
                    raise ValueError(f'{prebuilt.ARCHIVE_NAME} is missing. Re-extract the full installer release ZIP.')
                build_patches(work / 'compile', exefs, picker, graphics, args.zig)
            print('Reading CTGP Deluxe 1.1.1 and building the 64-course overlay', flush=True)
            with ctgp_archive(args.ctgp) as archive:
                extract_assets(archive, title / 'romfs')
            sd.seal(bundle)
            files = sd.verify(bundle)
            if out.exists():
                raise ValueError(f'Output appeared during build: {out}')
            bundle.rename(out)
    finally:
        lock.rmdir()
    print(f'Built and verified {files} overlay files in {out}')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    pack = commands.add_parser('build', help='build an SD bundle from local inputs')
    pack.add_argument('--base', required=True, type=Path, help='your Mario Kart 8 Deluxe base NSP')
    pack.add_argument('--update', required=True, type=Path, help='your 4.0.1 update NSP (v1507328)')
    pack.add_argument('--ctgp', required=True, type=Path, help='CTGP Deluxe 1.1.1 ZIP or MSP')
    pack.add_argument('--output', required=True, type=Path, help='new directory for the bundle')
    pack.add_argument('--eight-player-zip', type=Path, help='use a local upstream release ZIP instead of downloading it')
    patches = pack.add_mutually_exclusive_group()
    patches.add_argument('--patch-zip', type=Path, help='use the prebuilt GitHub release patches')
    patches.add_argument('--zig', type=Path, help='compile from source with this Zig executable')
    copy = commands.add_parser('install', help='install a verified bundle on a mounted Atmosphère SD')
    copy.add_argument('--bundle', required=True, type=Path)
    copy.add_argument('--sd-root', required=True, type=Path)
    check = commands.add_parser('verify', help='check a bundle or its installed files')
    check.add_argument('--bundle', required=True, type=Path)
    check.add_argument('--sd-root', type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == 'build':
            build(args)
        elif args.command == 'install':
            count = sd.install(args.bundle.resolve(), args.sd_root.resolve())
            print(f'Installed and verified {count} overlay files. Eject the SD card before removing it.')
        else:
            count = sd.verify(args.bundle.resolve(), args.sd_root.resolve() if args.sd_root else None)
            print(f'Verified {count} overlay files')
    except (OSError, ValueError, BadZipFile, subprocess.CalledProcessError) as error:
        parser.exit(1, f'{parser.prog}: {error}\n')


if __name__ == '__main__':
    main()
