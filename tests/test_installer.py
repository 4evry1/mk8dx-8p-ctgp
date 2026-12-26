from contextlib import redirect_stderr
from pathlib import Path
from io import BytesIO, StringIO
from hashlib import sha256
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from ctgp_install.archives import Pfs, ZipRomFs, read_lakitu_model
from ctgp_install.__main__ import main, verify_nsp
from ctgp_install.builder import build_files, write_sd_zip
from ctgp_install.assets import resource_paths
from ctgp_install.layout import BUILD_ID
from ctgp_install.navigation_assets import extract_arrow
from ctgp_install import prebuilt, release, upstream
from ctgp_install.publication import identity_at, linux_renamer
from ctgp_install.sd import PACKAGE_MANIFEST, PAYLOAD_ROOTS, install, seal, verify


linux_install_test = unittest.skipUnless(sys.platform == 'linux', 'automatic SD installation uses Linux renameat2')


class InstallerTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)

    def test_pfs_rejects_out_of_bounds_entry(self):
        path = self.root / 'bad.nsp'
        path.write_bytes(struct.pack('<4sIIIQQII', b'PFS0', 1, 2, 0, 0, 9, 0, 0) + b'a\0')
        with path.open('rb') as source, self.assertRaisesRegex(ValueError, 'outside'):
            Pfs(source)

    def test_nsp_rejects_changed_program_with_same_metadata_and_size(self):
        path = self.root / 'program.nsp'
        metadata, program = b'metadata', b'program'
        meta_hash, program_hash = (sha256(item).hexdigest() for item in (metadata, program))
        meta_name = (meta_hash[:32] + '.cnmt.nca\0').encode()
        program_name = (program_hash[:32] + '.nca\0').encode()
        names = meta_name + program_name
        header = struct.pack('<4sIIIQQIIQQII', b'PFS0', 2, len(names), 0,
                             0, len(metadata), 0, 0, len(metadata), len(program), len(meta_name), 0)
        spec = (meta_hash, len(metadata), program_hash, len(program))
        path.write_bytes(header + names + metadata + program)
        verify_nsp(path, spec, 'fixture')
        path.write_bytes(header + names + metadata + b'altered')
        with self.assertRaisesRegex(ValueError, 'program checksum'):
            verify_nsp(path, spec, 'fixture')

    def test_archive_rejects_path_traversal(self):
        path = self.root / 'ctgp.zip'
        with zipfile.ZipFile(path, 'w') as archive:
            archive.writestr('romfs/Course/CT_00/course_model.szs', b'asset')
            archive.writestr('romfs/Course/CT_00/../escape', b'asset')
        with zipfile.ZipFile(path) as archive, self.assertRaisesRegex(ValueError, 'Unsafe'):
            ZipRomFs(archive)

    def test_zip_reads_only_its_romfs_tree(self):
        path = self.root / 'ctgp.zip'
        marker = 'Course/CT_00/course_model.szs'
        wrapped = 'CTGP/atmosphere/contents/0100152000022000/romfs/'
        with zipfile.ZipFile(path, 'w') as archive:
            archive.writestr('CTGP/README.txt', 'instructions')
            archive.writestr(wrapped + marker, b'asset')
        with zipfile.ZipFile(path) as archive:
            romfs = ZipRomFs(archive)
            self.assertEqual(list(romfs.files), [marker])
            output = BytesIO()
            romfs.copy(marker, output)
            self.assertEqual(output.getvalue(), b'asset')

    def test_race_audio_and_lighting_selection(self):
        final_lap = 'Audio/Resource/Stream/pBGM_CT_00_F.bfstm'
        city_lighting = 'Course/CT_20/course.bgenv'
        assets = [final_lap, city_lighting, 'Audio/Resource/Stream/BGM_TITLE.bfstm']
        self.assertEqual(list(resource_paths(assets)), [(final_lap, final_lap)])

    def test_lakitu_model_is_selected_without_other_racecommon_files(self):
        board = 'RaceCommon/JugemObj/JugemObj.bfres'
        inputs = [board, 'RaceCommon/JugemObj/other.bfres', 'skyline/plugins/CTGPDX.nro']
        self.assertEqual(list(resource_paths(inputs)), [(board, board)])

    def test_reject_incompatible_lakitu_model(self):
        board = 'RaceCommon/JugemObj/JugemObj.bfres'
        archive = self.root / 'ctgp.zip'
        for size in (4, 7684736):
            with self.subTest(size=size):
                with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED) as bundle:
                    bundle.writestr('Course/CT_00/course_model.szs', b'course')
                    bundle.writestr(board, b'FRES' + bytes(size - 4))
                with zipfile.ZipFile(archive) as bundle, self.assertRaisesRegex(ValueError, 'Lakitu'):
                    read_lakitu_model(ZipRomFs(bundle))

    def test_ctgp_arrow_is_taken_from_the_original_back_button(self):
        def sarc(content, name=None):
            names = (name.encode('ascii') + b'\0') if name else b''
            start = 56 + len(names)
            return (struct.pack('<4sHHIII', b'SARC', 20, 0xfeff, start + len(content), start, 0x100)
                    + struct.pack('<4sHHI4I', b'SFAT', 12, 1, 0x65, 0, bool(name) << 24, 0, len(content))
                    + struct.pack('<4sHH', b'SFNT', 8, 0) + names + content)

        original = b'BNTX' + bytes(8)
        nested = sarc(original)
        chunks = [nested[i:i + 8] for i in range(0, len(nested), 8)]
        yaz = struct.pack('>4sI8x', b'Yaz0', len(nested)) + b''.join(b'\xff' + chunk for chunk in chunks)
        packed = sarc(yaz, 'cm_L_BackBtn_00.szs')
        with patch('ctgp_install.navigation_assets.BACK_ARROW_BNTX_SHA256', sha256(original).hexdigest()):
            self.assertEqual(extract_arrow(packed), original)
            with self.assertRaisesRegex(ValueError, 'SARC'):
                extract_arrow(packed[:-1])
        with self.assertRaisesRegex(ValueError, 'arrow texture'):
            extract_arrow(packed)

    def test_prebuilt_patches_are_copied_without_compiling(self):
        patch_zip = self.root / prebuilt.ARCHIVE_NAME
        data = (b'picker module', b'picker ips', b'graphics ips')
        with zipfile.ZipFile(patch_zip, 'w') as archive:
            for name, payload in zip(prebuilt.PATCH_NAMES, data, strict=True):
                archive.writestr(name, payload)
        exefs, picker, graphics = (self.root / name for name in ('exefs', 'picker', 'graphics'))
        exefs.mkdir()
        digest = sha256(patch_zip.read_bytes()).hexdigest()
        with patch.object(prebuilt, 'ARCHIVE_SHA256', digest):
            prebuilt.install(patch_zip, exefs, picker, graphics)
        self.assertEqual((exefs / 'subsdk1').read_bytes(), data[0])
        self.assertEqual((picker / (BUILD_ID + '.ips')).read_bytes(), data[1])
        self.assertEqual((graphics / (BUILD_ID + '.ips')).read_bytes(), data[2])
        with self.assertRaisesRegex(ValueError, 'checksum'):
            prebuilt.install(patch_zip, exefs, picker, graphics)

    def test_bundled_upstream_zip_is_used_without_downloading(self):
        bundled = self.root / upstream.ARCHIVE_NAME
        with zipfile.ZipFile(bundled, 'w') as archive:
            archive.writestr(f'atmosphere/contents/{upstream.TITLE}/exefs/main.npdm', b'npdm')
            archive.writestr(f'atmosphere/contents/{upstream.TITLE}/exefs/subsdk9', b'8p')
        data = bundled.read_bytes()
        exefs = self.root / 'exefs'
        exefs.mkdir()
        with patch.object(upstream, 'BUNDLED_ARCHIVE', bundled), \
                patch.object(upstream, 'ARCHIVE_SIZE', len(data)), \
                patch.object(upstream, 'ARCHIVE_SHA256', sha256(data).hexdigest()), \
                patch.object(upstream, 'urlopen', side_effect=AssertionError('downloaded')):
            upstream.install(exefs)
        self.assertEqual((exefs / 'main.npdm').read_bytes(), b'npdm')
        self.assertEqual((exefs / 'subsdk9').read_bytes(), b'8p')

    def test_local_upstream_zip_larger_than_the_pin_is_an_override(self):
        # Adapted from PR #2: an explicit local ZIP may be a newer
        # upstream release than the pin and must be read in full.
        local = self.root / 'eightplayer.zip'
        subsdk9 = bytes(upstream.ARCHIVE_SIZE + 1)
        with zipfile.ZipFile(local, 'w') as archive:
            archive.writestr(f'atmosphere/contents/{upstream.TITLE}/exefs/main.npdm', b'npdm')
            archive.writestr(f'atmosphere/contents/{upstream.TITLE}/exefs/subsdk9', subsdk9)
        exefs = self.root / 'exefs'
        exefs.mkdir()
        with patch.object(upstream, 'urlopen', side_effect=AssertionError('downloaded')):
            upstream.install(exefs, local)
        self.assertEqual((exefs / 'main.npdm').read_bytes(), b'npdm')
        self.assertEqual((exefs / 'subsdk9').read_bytes(), subsdk9)
        # Release packaging still requires the pinned release.
        with self.assertRaisesRegex(ValueError, 'Expected the original'):
            upstream.payload(local)

    def test_local_upstream_zip_without_expected_members_is_rejected(self):
        local = self.root / 'eightplayer.zip'
        with zipfile.ZipFile(local, 'w') as archive:
            archive.writestr('README.md', b'not an eight-player release')
        exefs = self.root / 'exefs'
        exefs.mkdir()
        with self.assertRaisesRegex(ValueError, 'does not contain'):
            upstream.install(exefs, local)
        self.assertEqual(list(exefs.iterdir()), [])

    def test_installer_archive_bundles_upstream_zip(self):
        patches = self.root / prebuilt.ARCHIVE_NAME
        patches.write_bytes(b'patches')
        bundled = self.root / upstream.ARCHIVE_NAME
        bundled.write_bytes(b'upstream')
        installer = self.root / 'installer.zip'
        release.write_installer_archive(installer, patches, bundled)
        with zipfile.ZipFile(installer) as archive:
            self.assertEqual(archive.read(upstream.ARCHIVE_NAME), b'upstream')
            self.assertIn('LICENSE-mk8dx-8p.txt', archive.namelist())
            self.assertIn('ctgp_install/upstream.py', archive.namelist())
            self.assertIn('Make SD ZIP.py', archive.namelist())
            self.assertIn('ctgp_install/desktop.py', archive.namelist())

    def fixture_bundle(self):
        bundle, sd = self.root / 'bundle', self.root / 'sd'
        firmware = sd / 'atmosphere/package3'
        firmware.parent.mkdir(parents=True)
        firmware.write_bytes(b'firmware')
        for root in PAYLOAD_ROOTS:
            path = bundle / root / 'fixture'
            path.parent.mkdir(parents=True)
            path.write_bytes(b'payload')
        seal(bundle)
        return bundle, sd

    def test_sd_zip_contains_only_verified_files_at_sd_root(self):
        bundle, _ = self.fixture_bundle()
        (bundle / 'personal.txt').write_text('private')
        output = self.root / 'files.zip'
        write_sd_zip(bundle, output)
        with zipfile.ZipFile(output) as archive:
            names = {(root / 'fixture').as_posix() for root in PAYLOAD_ROOTS}
            self.assertEqual(set(archive.namelist()), names)
            for name in names:
                self.assertEqual(archive.read(name), b'payload')
        (bundle / PAYLOAD_ROOTS[0] / 'fixture').write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, 'checksum'):
            write_sd_zip(bundle, self.root / 'changed.zip')

    def test_installed_game_version_and_dump_requirements(self):
        shared = ['--ctgp', 'ctgp.zip', '--output', str(self.root / 'result')]
        for args in (['sd-zip'], ['sd-zip', '--installed-version', '3.0.3'],
                     ['build', '--base', 'base.nsp']):
            with self.subTest(args=args), redirect_stderr(StringIO()), self.assertRaises(SystemExit) as failure:
                main(args + shared)
            self.assertEqual(failure.exception.code, 2)
        with patch('ctgp_install.__main__.build_files') as build:
            main(['sd-zip', '--installed-version', '4.0.1', *shared])
            build.assert_called_once_with(Path('ctgp.zip'), self.root / 'result', as_zip=True)

    def test_failed_release_build_cleans_staging_and_keeps_existing_output(self):
        bundled = self.root / 'bad-upstream.zip'
        bundled.write_bytes(b'wrong pinned payload')
        output = self.root / 'result'
        with patch.object(upstream, 'BUNDLED_ARCHIVE', bundled):
            with self.assertRaisesRegex(ValueError, 'original mk8dx'):
                build_files(self.root / 'ctgp.zip', output, as_zip=True)
        self.assertEqual(list(self.root.iterdir()), [bundled])
        output.mkdir()
        (output / 'previous').write_bytes(b'keep')
        with self.assertRaisesRegex(ValueError, 'already exists'):
            build_files(self.root / 'ctgp.zip', output, as_zip=True)
        self.assertEqual((output / 'previous').read_bytes(), b'keep')

    @linux_install_test
    def test_bundle_integrity_install_and_resume(self):
        bundle, sd = self.fixture_bundle()
        self.assertTrue((bundle / PACKAGE_MANIFEST).is_file())
        install(bundle, sd)
        install(bundle, sd)
        verify(bundle, sd)
        path = sd / PAYLOAD_ROOTS[0] / 'fixture'
        path.write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, 'checksum'):
            verify(bundle, sd)
        with self.assertRaises(ValueError):
            install(bundle, sd)
        self.assertEqual(path.read_bytes(), b'changed')

    @linux_install_test
    def test_install_rejects_conflict_before_creating_payload(self):
        bundle, sd = self.fixture_bundle()
        conflict = sd / PAYLOAD_ROOTS[1] / 'previous'
        conflict.parent.mkdir(parents=True)
        conflict.write_bytes(b'old mod')
        with self.assertRaisesRegex(ValueError, 'Existing'):
            install(bundle, sd)
        self.assertFalse((sd / PAYLOAD_ROOTS[0]).exists())
        self.assertEqual(conflict.read_bytes(), b'old mod')

    @linux_install_test
    def test_install_and_verify_reject_an_equivalent_foreign_patch(self):
        bundle, sd = self.fixture_bundle()
        foreign = sd / 'atmosphere/exefs_patches/another-mod' / (BUILD_ID.lower() + '0' * 32 + '.ips')
        foreign.parent.mkdir(parents=True)
        foreign.write_bytes(b'foreign patch')
        with self.assertRaisesRegex(ValueError, 'Existing 4.0.1 patch'):
            install(bundle, sd)
        foreign.unlink()
        install(bundle, sd)
        foreign.write_bytes(b'foreign patch')
        with self.assertRaisesRegex(ValueError, 'Existing 4.0.1 patch'):
            verify(bundle, sd)

    @linux_install_test
    def test_extra_installed_file_invalidates_the_verification(self):
        bundle, sd = self.fixture_bundle()
        install(bundle, sd)
        title = sd / PAYLOAD_ROOTS[0]
        (title / 'romfs_metadata.bin').write_bytes(b'normal Atmosphere cache')
        verify(bundle, sd)
        (title / 'stray-module').write_bytes(b'extra')
        with self.assertRaisesRegex(ValueError, 'Installed files differ'):
            verify(bundle, sd)

    @linux_install_test
    def test_interrupted_copy_rolls_back_only_the_claimed_files(self):
        bundle, sd = self.fixture_bundle()
        unrelated = sd / 'atmosphere/contents/another-title/readme'
        unrelated.parent.mkdir(parents=True)
        unrelated.write_bytes(b'keep')
        def disconnected(source, dest, length):
            dest.write(source.read(3))
            self.assertFalse(any((sd / root).exists() for root in PAYLOAD_ROOTS))
            raise OSError('disconnected')

        with patch('ctgp_install.publication.shutil.copyfileobj', side_effect=disconnected):
            with self.assertRaisesRegex(OSError, 'disconnected'):
                install(bundle, sd)
        self.assertFalse(any((sd / root).exists() for root in PAYLOAD_ROOTS))
        self.assertEqual(unrelated.read_bytes(), b'keep')
        install(bundle, sd)
        verify(bundle, sd)

    @linux_install_test
    def test_interrupted_activation_moves_the_complete_title_back(self):
        bundle, sd = self.fixture_bundle()
        rename = linux_renamer()

        def failed_patch(source, target, name):
            if name == PAYLOAD_ROOTS[2].name:
                self.assertEqual((sd / PAYLOAD_ROOTS[0] / 'fixture').read_bytes(), b'payload')
                raise OSError('failed to activate patch')
            rename(source, target, name)

        with patch('ctgp_install.publication.linux_renamer', return_value=failed_patch):
            with self.assertRaisesRegex(OSError, 'failed to activate patch'):
                install(bundle, sd)
        self.assertFalse(any((sd / root).exists() for root in PAYLOAD_ROOTS))
        self.assertFalse((sd / '.mk8dx-8p-ctgp-installing').exists())

    @linux_install_test
    def test_post_rename_failure_is_rolled_back(self):
        bundle, sd = self.fixture_bundle()
        saw_rename = False

        def fail_first_readback(parent, name):
            nonlocal saw_rename
            if not saw_rename:
                self.assertEqual((sd / PAYLOAD_ROOTS[0] / 'fixture').read_bytes(), b'payload')
                saw_rename = True
                raise OSError('post-rename stat failed')
            return identity_at(parent, name)

        with patch('ctgp_install.publication.identity_at', side_effect=fail_first_readback):
            with self.assertRaisesRegex(OSError, 'post-rename stat failed'):
                install(bundle, sd)
        self.assertTrue(saw_rename)
        self.assertFalse(any((sd / root).exists() for root in PAYLOAD_ROOTS))
        self.assertFalse((sd / '.mk8dx-8p-ctgp-installing').exists())
