"""Safety checks for repository restoration; no live repositories are changed."""
import importlib.util
import os
import stat
import sys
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

    def test_private_caller_umask_does_not_hide_repository_files(self):
        patch = Path(self.directory.name) / 'readable.patch'
        patch.write_text('--- /dev/null\n+++ b/app-test/example/example-1.ebuild\n'
                         '@@ -0,0 +1 @@\n+EAPI=8\n')
        command = [sys.executable, str(PC / 'scripts/apply-patch-if-needed.py'),
                   '--root', str(self.root), '--patch', str(patch)]
        original = os.umask(0o077)
        try:
            RESTORE.apply_repository_command(command)
            target = self.root / 'app-test/example/example-1.ebuild'
            self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o644)
            self.assertEqual(stat.S_IMODE(target.parent.stat().st_mode), 0o755)
            private = Path(self.directory.name) / 'private-backup'
            private.write_text('private')
            self.assertEqual(stat.S_IMODE(private.stat().st_mode), 0o600)
        finally:
            os.umask(original)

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

    def nvidia_fixture(self):
        self.root.rename(self.root.parent / 'gentoo')
        self.root = self.root.parent / 'gentoo'
        directory = self.root / 'x11-drivers/nvidia-drivers'
        directory.mkdir(parents=True)
        return directory

    def test_retired_nvidia_retention_never_retargets_newer_driver(self):
        directory = self.nvidia_fixture()
        newer = directory / 'nvidia-drivers-620.85.02.ebuild'
        newer.write_text('# unrelated newer driver\n')
        patches = RESTORE.nvidia_patches(PC, self.root.parent, self.generated)
        self.assertEqual(patches[0].name, '0000-retain-tested-recipe.patch')
        self.assertIn('nvidia-drivers-620.70.06-r2.ebuild', patches[1].read_text())
        self.assertNotIn(newer.name, ''.join(p.read_text() for p in patches))
        self.assertEqual(newer.read_text(), '# unrelated newer driver\n')
        self.assertFalse((directory / 'nvidia-drivers-620.70.06-r2.ebuild').exists())

    def test_existing_nvidia_revision_does_not_import_older_recipe(self):
        directory = self.nvidia_fixture()
        existing = directory / 'nvidia-drivers-620.70.06-r3.ebuild'
        existing.write_text('# same version; strict patch applicability checked later\n')
        patches = RESTORE.nvidia_patches(PC, self.root.parent, self.generated)
        self.assertEqual(len(patches), 1)
        self.assertIn(existing.name, patches[0].read_text())
        self.assertNotIn('nvidia-drivers-620.70.06-r2.ebuild', patches[0].read_text())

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

    def thunderbird_fixture(self, incompatible=False):
        directory = self.root / 'mail-client/thunderbird'
        directory.mkdir(parents=True)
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
        for version in ['153.9.0', '162.0']:
            value = recipe
            if incompatible and version == '162.0':
                value = value.replace('src_configure()', 'changed_configure()')
            (directory / f'thunderbird-{version}.ebuild').write_text(value)
        patches = RESTORE.thunderbird_patches(PC, self.root.parent, self.generated)
        return directory, patches

    def test_all_thunderbird_esrs_receive_fix_and_repeat_safely(self):
        self.root.rename(self.root.parent / 'gentoo')
        self.root = self.root.parent / 'gentoo'
        directory, patches = self.thunderbird_fixture()
        self.apply(patches)
        for recipe in directory.glob('*.ebuild'):
            self.assertIn('export RUSTC_WRAPPER=', recipe.read_text())
        self.assertTrue((directory / 'files/thunderbird-musl-rustc-wrapper').is_file())
        self.apply(patches)

    def test_incompatible_thunderbird_esr_does_not_partially_patch_first(self):
        self.root.rename(self.root.parent / 'gentoo')
        self.root = self.root.parent / 'gentoo'
        directory, patches = self.thunderbird_fixture(incompatible=True)
        original = {path: path.read_bytes() for path in directory.glob('*.ebuild')}
        self.apply(patches, expected=2)
        self.assertEqual(original, {path: path.read_bytes() for path in original})
        self.assertFalse(
            (directory / 'files/thunderbird-musl-rustc-wrapper').exists())

    def wild_fixture(self):
        self.root.rename(self.root.parent / 'gentoo')
        self.root = self.root.parent / 'gentoo'
        directory = self.root / 'sys-devel/wild'
        directory.mkdir(parents=True)
        return directory

    def test_wild_recipe_and_manifest_are_managed_and_idempotent(self):
        directory = self.wild_fixture()
        patches = RESTORE.wild_patches(PC, self.root.parent, self.generated)
        self.assertEqual(
            [path.name for path in patches],
            ['0001-add-wild-0.11.0-ebuild.patch',
             '0002-add-wild-0.11.0-manifest.patch'])
        generated = RESTORE.prepare_repository_patches(
            self.root, patches, self.generated)
        self.apply(generated)
        recipe = (directory / 'wild-0.11.0.ebuild').read_text()
        self.assertIn('+lto', recipe)
        self.assertIn('use elibc_musl && append-ldflags', recipe)
        self.assertIn(
            'append-ldflags "-Wl,-z,stack-size=8388608"', recipe)
        manifest = (directory / 'Manifest').read_text()
        self.assertIn('wild-0.11.0.tar.gz', manifest)
        again = RESTORE.wild_patches(PC, self.root.parent, self.generated)
        self.assertEqual([path.name for path in again],
                         ['0002-add-wild-0.11.0-manifest.patch'])
        self.assertEqual(RESTORE.prepare_repository_patches(
            self.root, again, self.generated), [])

    def test_different_upstream_wild_recipe_stops_before_writing(self):
        directory = self.wild_fixture()
        recipe = directory / 'wild-0.11.0.ebuild'
        recipe.write_text('# upstream implementation differs\n')
        original = recipe.read_bytes()
        with self.assertRaisesRegex(ValueError, 'different Wild 0.11.0 recipe'):
            RESTORE.wild_patches(PC, self.root.parent, self.generated)
        self.assertEqual(recipe.read_bytes(), original)

    def test_shared_entrypoint_restores_only_wild_without_pc_repositories(self):
        directory = self.wild_fixture()
        result = subprocess.run(
            [sys.executable, str(PC / 'scripts/restore-repository-patches.py'),
             '--shared', '--repos-root', str(self.root.parent)],
            capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertFalse((self.root.parent / 'gentoo-zh').exists())
        self.assertEqual(sorted(path.name for path in directory.iterdir()), [])

        patches = RESTORE.wild_patches(PC, self.root.parent, self.generated)
        self.apply(RESTORE.prepare_repository_patches(
            self.root, patches, self.generated))
        again = subprocess.run(
            [sys.executable, str(PC / 'scripts/restore-repository-patches.py'),
             '--shared', '--repos-root', str(self.root.parent)],
            capture_output=True, text=True)
        self.assertEqual(again.returncode, 0, again.stdout + again.stderr)
        self.assertIn('already current; skip', again.stdout)

if __name__ == '__main__':
    unittest.main()
