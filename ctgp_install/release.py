"""Package the source, prebuilt patches and pinned upstream release."""

import argparse
from hashlib import file_digest
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from . import prebuilt, upstream
from .layout import BUILD_ID
from .patches import build_patches


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def sha256(path):
    with path.open('rb') as source:
        return file_digest(source, 'sha256').hexdigest()


def write_patch_archive(compiled, output):
    builtin = BUILD_ID + '.ips'
    files = (compiled / 'exefs/subsdk1', compiled / 'picker' / builtin, compiled / 'graphics' / builtin)
    with ZipFile(output, 'x') as archive:
        for name, path in zip(prebuilt.PATCH_NAMES, files, strict=True):
            archive.writestr(ZipInfo(name), path.read_bytes())
    return sha256(output)


def write_installer_archive(output, patch_archive, upstream_archive):
    with ZipFile(output, 'x', ZIP_DEFLATED) as archive:
        for name in ('LICENSE', 'LICENSE-mk8dx-8p.txt', 'README.md'):
            archive.write(PROJECT_ROOT / name, name)
        archive.writestr('Make SD ZIP.py', 'from ctgp_install.desktop import main\n\nif __name__ == "__main__":\n    main()\n')
        for path in sorted((PROJECT_ROOT / 'ctgp_install').glob('*.py')):
            archive.write(path, path.relative_to(PROJECT_ROOT).as_posix())
        archive.write(patch_archive, prebuilt.ARCHIVE_NAME)
        archive.write(upstream_archive, upstream.ARCHIVE_NAME)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tag', required=True, help='release tag such as v0.1.0')
    parser.add_argument('--output', type=Path, required=True, help='new output directory')
    parser.add_argument('--zig', type=Path, help='Zig executable to use for the build')
    parser.add_argument('--eight-player-zip', type=Path,
                        help='local upstream release ZIP to bundle instead of downloading it')
    args = parser.parse_args()
    if not re.fullmatch(r'v\d+\.\d+\.\d+', args.tag):
        parser.error('expected a version tag such as v0.1.0')
    if args.output.exists():
        parser.error('output directory already exists')
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix='ctgp-release-', dir=args.output.parent) as temp:
        work = Path(temp)
        compiled = work / 'compiled'
        exefs = compiled / 'exefs'
        exefs.mkdir(parents=True)
        build_patches(work / 'compile', exefs, compiled / 'picker', compiled / 'graphics', args.zig)
        artifacts = work / 'assets'
        artifacts.mkdir()
        patches = artifacts / prebuilt.ARCHIVE_NAME
        digest = write_patch_archive(compiled, patches)
        if digest != prebuilt.ARCHIVE_SHA256:
            parser.exit(1, f'Pin {digest} as ARCHIVE_SHA256 in ctgp_install/prebuilt.py, then rebuild.\n')
        upstream_archive = artifacts / upstream.ARCHIVE_NAME
        upstream_archive.write_bytes(upstream.payload(args.eight_player_zip))
        installer = artifacts / f'mk8dx-8p-ctgp-{args.tag}.zip'
        write_installer_archive(installer, patches, upstream_archive)
        hashes = [f'{sha256(path)}  {path.name}'
                  for path in (installer, patches, upstream_archive)]
        (artifacts / 'SHA256SUMS.txt').write_text('\n'.join(hashes) + '\n', encoding='utf-8')
        artifacts.rename(args.output)
    print(f'Release files saved to {args.output}')


if __name__ == '__main__':
    main()
