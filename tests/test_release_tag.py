import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory


SELECT_TAG = Path(__file__).resolve().parents[1] / '.github/scripts/release_tag.py'


class ReleaseTagTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.repo = Path(temporary.name)
        self.git('init', '-q')
        self.git('config', 'user.name', 'Test')
        self.git('config', 'user.email', 'test@example.invalid')
        self.commit('README.md')
        self.git('tag', 'v0.1.9')

    def git(self, *args):
        return subprocess.check_output(['git', *args], cwd=self.repo, text=True).strip()

    def commit(self, name):
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('change\n')
        self.git('add', name)
        self.git('commit', '-qm', name)

    def select(self, latest='v0.1.9', requested=''):
        return subprocess.run([sys.executable, SELECT_TAG, latest, requested], cwd=self.repo,
                              text=True, capture_output=True)

    def assert_selection(self, expected, **kwargs):
        result = self.select(**kwargs)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), expected)

    def test_release_catches_up_across_multiple_pushes_and_skips_replay(self):
        self.commit('ctgp_install/upstream.py')
        self.commit('docs/install.md')
        self.assert_selection('v0.1.10')
        self.git('tag', 'v0.1.10')
        self.assert_selection('', latest='v0.1.10')
        self.git('checkout', '-q', 'v0.1.9')
        self.assert_selection('', latest='v0.1.10')

    def test_picker_data_triggers_but_test_and_doc_changes_do_not(self):
        for name in ['tests/test_installer.py', 'picker/test_stream_paths.c', 'picker/README.md']:
            self.commit(name)
        self.assert_selection('')
        self.commit('picker/cups.json')
        self.assert_selection('v0.1.10')

    def test_explicit_tag_may_select_a_minor_version(self):
        self.commit('notes.md')
        self.git('tag', '-a', 'v0.2.0', '-m', 'release')
        self.assert_selection('v0.2.0', requested='v0.2.0')
        self.assert_selection('', latest='v0.2.0', requested='v0.2.0')

    def test_conflicting_tag_invalid_version_and_unknown_baseline_fail_closed(self):
        self.git('tag', 'v0.1.10')
        self.commit('ctgp_install/upstream.py')
        for kwargs in [{}, {'requested': 'v0.1.0'}, {'requested': 'v0.2.0/invalid'},
                       {'requested': 'v0.1.9'}, {'latest': 'v1.0.0'}]:
            with self.subTest(kwargs=kwargs):
                self.assertNotEqual(self.select(**kwargs).returncode, 0)
