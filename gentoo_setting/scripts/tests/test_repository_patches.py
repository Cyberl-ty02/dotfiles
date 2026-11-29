"""Safety checks for repository restoration; no live repositories are changed."""
import importlib.util
from pathlib import Path
import subprocess
import tempfile
import unittest


PC = Path(__file__).resolve().parents[2] / 'pc'
SPEC = importlib.util.spec_from_file_location(
    'repository_restore', PC / 'scripts/restore-repository-patches.py')
RESTORE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(RESTORE)


class RepositoryPatchTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name) / 'repo'
        self.root.mkdir()
        self.generated = Path(self.directory.name) / 'generated'
        self.generated.mkdir()

    @staticmethod
    def record(name, value='a'):
        return f'DIST {name} 123 BLAKE2B {value * 128} SHA512 {value * 128}\n'

    def manifest_patch(self, records):
        patch = Path(self.directory.name) / 'input.patch'
        patch.write_text('--- /dev/null\n+++ b/app-test/example/Manifest\n'
                         f'@@ -0,0 +1,{len(records)} @@\n' +
                         ''.join('+' + record for record in records))
        return patch

    def apply(self, patches, expected=0):
        command = ['python3', str(PC / 'scripts/apply-patch-if-needed.py'),
                   '--root', str(self.root), '--apply']
        for patch in patches:
            command.extend(['--patch', str(patch)])
        result = subprocess.run(command, capture_output=True, text=True)
        self.assertEqual(result.returncode, expected, result.stdout + result.stderr)

    def test_manifest_preserves_new_versions_and_is_idempotent(self):
        manifest = self.root / 'app-test/example/Manifest'
        manifest.parent.mkdir(parents=True)
        newest = self.record('new-2.tar.xz', 'b')
        manifest.write_text(newest)
        patch = self.manifest_patch([self.record('old-1.tar.xz')])
        generated = RESTORE.prepare_repository_patches(
            self.root, [patch], self.generated)
        self.apply(generated)
        self.assertIn(newest, manifest.read_text())
        self.assertIn(self.record('old-1.tar.xz'), manifest.read_text())
        self.assertEqual(RESTORE.prepare_repository_patches(
            self.root, [patch], self.generated), [])

    def test_manifest_hash_conflict_stops_without_writing(self):
        manifest = self.root / 'app-test/example/Manifest'
        manifest.parent.mkdir(parents=True)
        original = self.record('old-1.tar.xz', 'b')
        manifest.write_text(original)
        patch = self.manifest_patch([self.record('old-1.tar.xz')])
        with self.assertRaisesRegex(ValueError, 'Conflicting DIST hashes'):
            RESTORE.prepare_repository_patches(self.root, [patch], self.generated)
        self.assertEqual(manifest.read_text(), original)

    def firefox_fixture(self, incompatible=False):
        directory = self.root / 'www-client/firefox'
        directory.mkdir(parents=True)
        eclass = self.root / 'eclass/rust.eclass'
        eclass.parent.mkdir()
        eclass.write_text('inherit llvm-r2\n')
        recipe = '''MOZ_ESR=yes

src_prepare() {
\t:
}

src_configure() {
\t# Show flags set at the beginning
\teinfo "Current BINDGEN_CFLAGS:\\t${BINDGEN_CFLAGS:-no value set}"
\teinfo "Current CFLAGS:\\t\\t${CFLAGS:-no value set}"
}
'''
        for version in ['153.7.0', '153.8.0']:
            value = recipe
            if incompatible and version == '153.8.0':
                value = value.replace('src_configure()', 'changed_configure()')
            (directory / f'firefox-{version}.ebuild').write_text(value)
        patches = RESTORE.firefox_patches(PC, self.root.parent, self.generated)
        return directory, patches

    def test_all_native_esrs_receive_fix_and_repeat_safely(self):
        # firefox_patches accepts the parent of the gentoo repository.
        self.root.rename(self.root.parent / 'gentoo')
        self.root = self.root.parent / 'gentoo'
        directory, patches = self.firefox_fixture()
        self.apply(patches)
        for recipe in directory.glob('*.ebuild'):
            self.assertIn('export RUSTC_WRAPPER=', recipe.read_text())
        self.apply(patches)

    def test_incompatible_second_esr_does_not_partially_patch_first(self):
        self.root.rename(self.root.parent / 'gentoo')
        self.root = self.root.parent / 'gentoo'
        directory, patches = self.firefox_fixture(incompatible=True)
        original = {path: path.read_bytes() for path in directory.glob('*.ebuild')}
        self.apply(patches, expected=2)
        self.assertEqual(original, {path: path.read_bytes() for path in original})
        self.assertFalse((directory / 'files/firefox-musl-rustc-wrapper').exists())


if __name__ == '__main__':
    unittest.main()
