"""Assemble the Atmosphère payload and publish a verified local folder or ZIP."""

from hashlib import file_digest
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

from . import prebuilt, sd, upstream
from .archives import ctgp_archive, extract_assets
from .layout import GAME_VERSION, PAYLOAD_ROOTS
from .patches import PICKER, build_patches


SD_ZIP_NAME = f'MK8DX-{GAME_VERSION}-SD.zip'


def write_sd_zip(bundle, output):
    entries = sd.load_manifest(bundle)
    with ZipFile(output, 'x', ZIP_DEFLATED, compresslevel=1) as archive:
        for name in entries:
            archive.write(bundle / name, name)
    with ZipFile(output) as archive:
        for name, digest in entries.items():
            with archive.open(name) as member:
                if file_digest(member, 'sha256').hexdigest() != digest:
                    raise ValueError(f'SD ZIP checksum differs for {name}')
    return len(entries)


def install_picker_patches(compile_dir, exefs, picker, graphics, patch_zip, zig):
    archive = patch_zip
    if archive is None and zig is None and prebuilt.BUNDLED_ARCHIVE.is_file():
        archive = prebuilt.BUNDLED_ARCHIVE
    if archive is not None:
        print('Checking and installing the prebuilt patches', flush=True)
        prebuilt.install(archive, exefs, picker, graphics)
    else:
        if not (PICKER / 'slots.inc').is_file():
            if zig is not None:
                raise ValueError('Compile from a source checkout, or run the installer without --zig to use its patches.')
            raise ValueError(f'{prebuilt.ARCHIVE_NAME} is missing. Re-extract the full installer release ZIP.')
        build_patches(compile_dir, exefs, picker, graphics, zig)


def assemble_overlay(work, bundle, ctgp, eight_player_zip, patch_zip, zig):
    title = bundle / PAYLOAD_ROOTS[0]
    exefs = title / 'exefs'
    exefs.mkdir(parents=True)
    upstream.install(exefs, eight_player_zip)
    picker, graphics = (bundle / relative for relative in PAYLOAD_ROOTS[1:])
    install_picker_patches(work / 'compile', exefs, picker, graphics, patch_zip, zig)
    print('Reading CTGP Deluxe 1.1.1 and building the 64-course overlay', flush=True)
    with ctgp_archive(ctgp) as archive:
        extract_assets(archive, title / 'romfs')


def build_files(ctgp, output, *, as_zip, eight_player_zip=None, patch_zip=None, zig=None):
    out = output.absolute()
    if out.exists() or out.is_symlink():
        raise ValueError(f'Output already exists: {out}')
    out.parent.mkdir(parents=True, exist_ok=True)
    lock = out.with_name(f'.{out.name}.building')
    lock.mkdir()
    try:
        with TemporaryDirectory(prefix='mk8dx-', dir=out.parent) as temp:
            work = Path(temp)
            bundle = work / 'bundle'
            assemble_overlay(work, bundle, ctgp, eight_player_zip, patch_zip, zig)
            sd.seal(bundle)
            result = bundle
            if as_zip:
                result = work / 'sd-files'
                result.mkdir()
                files = write_sd_zip(bundle, result / SD_ZIP_NAME)
            else:
                files = sd.verify(bundle)
            if out.exists() or out.is_symlink():
                raise ValueError(f'Output appeared during build: {out}')
            result.rename(out)
    finally:
        lock.rmdir()
    print(f'Built and verified {files} overlay files in {out}')
