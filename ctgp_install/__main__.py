"""Build and install an eight-player CTGP Deluxe overlay for Switch 1."""

import argparse
import hashlib
from pathlib import Path
import subprocess
import sys
from zipfile import BadZipFile

from . import sd
from .archives import Pfs, hash_region, read_at
from .builder import build_files
from .layout import GAME_VERSION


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


def build(args):
    print('Checking the base game and 4.0.1 update program checksums', flush=True)
    verify_nsp(args.base, BASE_NSP, 'base game')
    verify_nsp(args.update, UPDATE_NSP, '4.0.1 update (v1507328)')
    build_files(args.ctgp, args.output, as_zip=False, eight_player_zip=args.eight_player_zip,
                patch_zip=args.patch_zip, zig=args.zig)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    pack = commands.add_parser('build', help='build an SD bundle from local inputs')
    pack.add_argument('--base', required=True, type=Path, help='your Mario Kart 8 Deluxe base NSP')
    pack.add_argument('--update', required=True, type=Path, help='your 4.0.1 update NSP (v1507328)')
    pack.add_argument('--ctgp', required=True, type=Path, help='CTGP Deluxe 1.1.1 ZIP or MSP')
    pack.add_argument('--output', required=True, type=Path, help='new directory for the bundle')
    pack.add_argument('--eight-player-zip', type=Path, help='use a local upstream release ZIP instead of the bundled copy; '
         'a newer upstream release is accepted with a warning')
    patches = pack.add_mutually_exclusive_group()
    patches.add_argument('--patch-zip', type=Path, help='use the prebuilt GitHub release patches')
    patches.add_argument('--zig', type=Path, help='compile from source with this Zig executable')
    sd_zip = commands.add_parser('sd-zip', help='make SD-card files for an already-installed game')
    sd_zip.add_argument('--installed-version', choices=[GAME_VERSION], required=True,
                        help='version you confirmed on the Switch')
    sd_zip.add_argument('--ctgp', required=True, type=Path, help='your CTGP Deluxe 1.1.1 ZIP or MSP')
    sd_zip.add_argument('--output', required=True, type=Path, help='new folder to receive the SD ZIP')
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
        elif args.command == 'sd-zip':
            build_files(args.ctgp, args.output, as_zip=True)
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
