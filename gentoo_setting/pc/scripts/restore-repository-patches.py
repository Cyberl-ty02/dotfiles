#!/usr/bin/env python3
"""Check, or explicitly restore, recorded repository patches after sync.

Preflight every repository before changing any. Old commits are evidence, not
hard pins. Incompatible patches stop the batch; no fuzzy application or sync.
"""
import argparse
import difflib
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from portage.versions import vercmp


def patch_sections(text):
    """Split ordinary unified patches without loosening code hunk checks."""
    lines = text.splitlines(keepends=True)
    starts, pending = [], None
    for index, line in enumerate(lines):
        if line.startswith('diff --git '):
            pending = index
        if line.startswith('--- ') and index + 1 < len(lines) and lines[index + 1].startswith('+++ '):
            starts.append(pending if pending is not None else index)
            pending = None
    if not starts:
        raise ValueError('No unified file sections in repository patch')
    return [''.join(lines[start:end])
            for start, end in zip(starts, starts[1:] + [len(lines)])]


def prepare_repository_patches(root, patches, temporary):
    """Merge verified DIST records by filename, retaining new upstream entries."""
    manifests, transformed = {}, []
    for number, patch in enumerate(patches):
        remaining = []
        for section in patch_sections(patch.read_text()):
            lines = section.splitlines(keepends=True)
            header = next(i for i, line in enumerate(lines) if line.startswith('--- '))
            target = lines[header + 1][4:].strip()
            relative = Path(target.removeprefix('b/'))
            if relative.name != 'Manifest':
                remaining.append(section)
                continue
            if target == '/dev/null' or relative.is_absolute() or '..' in relative.parts:
                raise ValueError('Unsupported Manifest deletion or path')
            if relative not in manifests:
                path = root / relative
                if path.is_symlink():
                    raise ValueError(f'Symlink Manifest: {relative}')
                original = path.read_text() if path.exists() else ''
                records = {}
                for line in original.splitlines():
                    fields = line.split()
                    if (len(fields) != 7 or fields[0] != 'DIST' or
                            fields[3] != 'BLAKE2B' or fields[5] != 'SHA512'):
                        raise ValueError(f'Expected thin DIST-only Manifest: {relative}')
                    if fields[1] in records:
                        raise ValueError(f'Duplicate DIST filename: {relative}/{fields[1]}')
                    records[fields[1]] = line
                manifests[relative] = (original, records)
            records = manifests[relative][1]
            for line in lines[header + 2:]:
                if line.startswith(('@@', '\\')):
                    continue
                if not line or line[0] not in '+- ':
                    raise ValueError(f'Unsupported Manifest patch line: {relative}')
                value = line[1:].rstrip('\n')
                fields = value.split()
                if (len(fields) != 7 or fields[0] != 'DIST' or
                        fields[3] != 'BLAKE2B' or fields[5] != 'SHA512'):
                    raise ValueError(f'Unsupported DIST format: {relative}')
                if (not fields[2].isdigit() or '/' in fields[1] or
                        not re.fullmatch('[0-9a-f]{128}', fields[-3]) or
                        not re.fullmatch('[0-9a-f]{128}', fields[-1])):
                    raise ValueError(f'Invalid DIST record: {relative}')
                name = fields[1]
                if name in records and records[name] != value:
                    raise ValueError(f'Conflicting DIST hashes: {relative}/{name}')
                if line[0] == '+':
                    records[name] = value
                elif line[0] == '-':
                    records.pop(name, None)
        if remaining:
            target = temporary / f'repository-{number:03d}.patch'
            target.write_text(''.join(remaining))
            transformed.append(target)
    changes = []
    for relative, (original, records) in sorted(manifests.items()):
        updated = ''.join(records[name] + '\n' for name in sorted(records))
        if original != updated:
            changes.extend(difflib.unified_diff(
                original.splitlines(keepends=True), updated.splitlines(keepends=True),
                fromfile='a/' + str(relative) if original else '/dev/null',
                tofile='b/' + str(relative)))
    if changes:
        target = temporary / 'verified-dist-records.patch'
        target.write_text(''.join(changes))
        transformed.append(target)
    return transformed


def nvidia_patch(base, repos_root, temporary):
    patch = base / 'patchsets/nvidia-620.70.06/repository/0001-modules-only.patch'
    directory = repos_root / 'gentoo/x11-drivers/nvidia-drivers'
    original = 'nvidia-drivers-620.70.06.ebuild'
    if (directory / original).exists():
        return patch
    revisions = [path for path in directory.glob('nvidia-drivers-620.70.06-r*.ebuild')
                 if re.fullmatch(r'nvidia-drivers-620\.70\.06-r[0-9]+\.ebuild', path.name)]
    if not revisions:
        raise ValueError('No same-version NVIDIA recipe; coordinated driver review required')
    recipe = max(revisions, key=lambda path: int(path.stem.rsplit('-r', 1)[1]))
    print(f'NVIDIA: check the existing modules-only patch against {recipe.name}; no driver install.')
    target = temporary / 'nvidia-same-version-revision.patch'
    target.write_text(patch.read_text().replace(original, recipe.name))
    return target


def nvidia_patches(base, repos_root, temporary):
    """Retain the tested driver only when upstream removed that whole version."""
    directory = repos_root / 'gentoo/x11-drivers/nvidia-drivers'
    existing = [path for path in directory.glob('nvidia-drivers-620.70.06*.ebuild')
                if re.fullmatch(r'nvidia-drivers-620\.70\.06(?:-r[0-9]+)?\.ebuild', path.name)]
    if existing:
        return [nvidia_patch(base, repos_root, temporary)]
    patches = base / 'patchsets/nvidia-620.70.06/repository'
    retained = patches / '0000-retain-tested-recipe.patch'
    if not retained.is_file():
        raise ValueError('Missing tested NVIDIA recipe; coordinated driver review required')
    target = temporary / 'nvidia-retained-revision.patch'
    target.write_text((patches / '0001-modules-only.patch').read_text().replace(
        'nvidia-drivers-620.70.06.ebuild', 'nvidia-drivers-620.70.06-r2.ebuild'))
    print('NVIDIA: retain tested 620.70.06-r2; newer driver recipes are not patched.')
    return [retained, target]


def firefox_patches(base, repos_root, temporary):
    """Keep historical imports separate from the musl fix for current ESRs."""
    directory = repos_root / 'gentoo/www-client/firefox'
    patches = base / 'patchsets/firefox-153.7/repository'
    recipes = sorted(path for path in directory.glob('firefox-*.ebuild')
                     if 'MOZ_ESR=yes' in path.read_text().splitlines())
    result = []
    if any(vercmp(path.stem.removeprefix('firefox-'), '153.7.0') >= 0
           for path in recipes):
        print('Firefox: native ESR recipes present; skip historical version/Manifest import.')
    else:
        result.append(patches / '0001-import-official-esr-153.7.patch')
        recipes.append(directory / 'firefox-153.7.0.ebuild')

    rust = (repos_root / 'gentoo/eclass/rust.eclass').read_text()
    if 'inherit llvm-r2' in rust:
        print('Firefox: current rust uses llvm-r2; skip historical llvm-r1 adapter. Previously applied adapters require strict reversal first.')
        for recipe in recipes:
            if recipe.exists() and 'linux-info llvm-r1 multiprocessing' in recipe.read_text():
                raise ValueError(f'{recipe.name}: reverse the historical llvm-r1 adapter first')
    elif 'inherit llvm-r1' in rust:
        if any(path.name == 'firefox-153.7.0.ebuild' for path in recipes):
            result.append(patches / '0002-use-baseline-llvm-eclass.patch')
    else:
        raise ValueError('Unknown rust LLVM inheritance; inspect before applying Firefox patches')

    # Change paths only; git apply still checks the original hunk context.
    # Add the shared wrapper once, rather than once for every ESR recipe.
    source = (patches / '0003-musl-rust-build-scripts-dlopen.patch').read_text()
    recipe_patch, separator, wrapper_patch = source.partition('--- /dev/null\n')
    if not separator:
        raise ValueError('Firefox musl patch has no separate wrapper addition')
    wrapper = temporary / 'firefox-musl-wrapper.patch'
    wrapper.write_text(separator + wrapper_patch)
    result.append(wrapper)
    for recipe in recipes:
        patch = temporary / (recipe.stem + '-musl-rust.patch')
        patch.write_text(recipe_patch.replace('firefox-153.7.0.ebuild', recipe.name))
        result.append(patch)
    return result


def thunderbird_patches(base, repos_root, temporary):
    """Apply the musl Rust build-script fix to current Thunderbird ESRs."""
    directory = repos_root / 'gentoo/mail-client/thunderbird'
    recipes = sorted(path for path in directory.glob('thunderbird-*.ebuild')
                     if 'MOZ_ESR=yes' in path.read_text().splitlines())
    if not recipes:
        return []
    source = (base / 'patchsets/thunderbird-153.9/repository/'
              '0001-musl-rust-build-scripts-dlopen.patch').read_text()
    recipe_patch, separator, wrapper_patch = source.partition('--- /dev/null\n')
    if not separator:
        raise ValueError('Thunderbird musl patch has no separate wrapper addition')
    wrapper = temporary / 'thunderbird-musl-wrapper.patch'
    wrapper.write_text(separator + wrapper_patch)
    result = [wrapper]
    for recipe in recipes:
        patch = temporary / (recipe.stem + '-musl-rust.patch')
        patch.write_text(recipe_patch.replace('thunderbird-153.9.0.ebuild', recipe.name))
        result.append(patch)
    return result


def apply_repository_command(command):
    # Repository sources must remain readable by Portage's unprivileged user.
    # Keep the caller's private backup umask out of git apply.
    subprocess.run(command + ['--apply'], check=True, umask=0o022)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--repos-root', type=Path, default=Path('/var/db/repos'))
    ap.add_argument('--apply', action='store_true')
    args = ap.parse_args()
    with tempfile.TemporaryDirectory(prefix='musl-repository-preflight-') as temporary:
        try:
            restore(ap, args, Path(temporary))
        except (ValueError, subprocess.CalledProcessError) as error:
            ap.error(str(error))


def restore(ap, args, temporary):
    base = Path(__file__).resolve().parent.parent
    groups = {
        'gentoo': [('dragonwell-21.0.13', '0002'), ('mold-musl-stack', '*'),
                   ('sec-keys-short-gnupghome', '*')],
        'gentoo-zh': [('bun-1.4.4', '*'), ('dragonwell-21.0.13', '0001'),
                      ('dragonwell-21.0.13', '0003'), ('neomacs-aacf292', '0001'),
                      ('flclash-private-runtime', '*'), ('cuda-13.4', '*'),
                      ('magpie-native-0.1.7041', '*')]
                      + [('nvidia-620.70.06', f'{i:04}') for i in range(2, 9)],
        'sonicde': [('sonic-quick-image-editor', '*')],
    }
    magpie_recipes = [
        path for repo in ('gentoo', 'gentoo-zh')
        for path in (args.repos_root / repo / 'app-misc/magpie').glob('magpie-*.ebuild')
        if repo == 'gentoo' or path.name != 'magpie-0.1.7041.ebuild'
    ]
    if magpie_recipes:
        groups['gentoo-zh'].remove(('magpie-native-0.1.7041', '*'))
        print('Magpie: another source recipe exists; review it before upgrading, skip historical import.')
    bun = args.repos_root / 'gentoo-zh/dev-lang/bun-bin/bun-bin-1.4.4.ebuild'
    bun_runtime = args.repos_root / 'gentoo-zh/sys-libs/musl-cxx-runtime'
    if (bun.exists() and
            'bun-linux-x64-musl-baseline.zip' in bun.read_text() and
            bun_runtime.is_dir()):
        groups['gentoo-zh'].remove(('bun-1.4.4', '*'))
        print('Bun: historical musl recipe already applied; skip creation patch.')
    dragonwell = args.repos_root / (
        'gentoo-zh/dev-java/dragonwell-bin/'
        'dragonwell-bin-21.0.13.0.13_p9.ebuild')
    if (dragonwell.exists() and
            'LIBC="musl"' in dragonwell.read_text() and
            'dragonwell-glibc-${PVR}' in dragonwell.read_text()):
        groups['gentoo-zh'] = [entry for entry in groups['gentoo-zh']
                               if entry[0] != 'dragonwell-21.0.13']
        print('Dragonwell: historical native/private-runtime recipes already applied; skip creation patches.')
    flclash = args.repos_root / 'gentoo-zh/net-proxy/flclash-bin/flclash-bin-0.9.3.ebuild'
    flclash_files = args.repos_root / 'gentoo-zh/net-proxy/flclash-bin/files'
    if (flclash.exists() and
            'glibc-compat' in flclash.read_text() and
            (flclash_files / 'FlClash-musl').is_file() and
            (flclash_files / 'native-helper').is_file()):
        groups['gentoo-zh'].remove(('flclash-private-runtime', '*'))
        print('FlClash: historical private runtime already applied; skip creation patch.')
    cuda_headers = args.repos_root / (
        'gentoo-zh/dev-util/cuda-clang-device-headers/'
        'cuda-clang-device-headers-13.4.1.ebuild')
    cuda_sdk = args.repos_root / (
        'gentoo-zh/dev-util/cuda-sdk-flatpak/cuda-sdk-flatpak-13.4.1.ebuild')
    if (cuda_headers.exists() and cuda_sdk.exists() and
            (cuda_headers.parent / 'files/cuda-13.4.59-musl-host-math.patch').is_file() and
            (cuda_sdk.parent / 'files/cuda-sdk').is_file()):
        groups['gentoo-zh'].remove(('cuda-13.4', '*'))
        print('CUDA: historical private recipes already applied; skip creation patch.')
    nvidia_historical = args.repos_root / (
        'gentoo-zh/x11-drivers/nvidia-userspace-musl/'
        'nvidia-userspace-musl-620.70.06.ebuild')
    nvidia_helper = args.repos_root / (
        'gentoo-zh/x11-misc/nvidia-modprobe/nvidia-modprobe-620.70.06.ebuild')
    if (nvidia_historical.exists() and nvidia_helper.exists() and
            'IUSE="xlibre"' in nvidia_historical.read_text()):
        groups['gentoo-zh'] = [
            entry for entry in groups['gentoo-zh']
            if not (entry[0] == 'nvidia-620.70.06' and
                    entry[1] in {f'{i:04}' for i in range(2, 8)})]
        print('NVIDIA: historical private recipes already applied; keep only current adapters.')
    old_assets = base / 'patchsets/neomacs-aacf292/repository/0002-install-pinned-source-assets.patch'
    recipe = args.repos_root / 'gentoo-zh/app-editors/neomacs/neomacs-9999.ebuild'
    text = recipe.read_text()
    # Upstream changed its runtime crate layout and removed obsolete DOCS.
    # Do not overwrite that fix with asset paths for the historical source pin.
    if 'crates/neomacs-display-runtime/assets/window-icon.svg' in text and 'BUGS CONTRIBUTE' not in text:
        print('Neomacs: upstream asset/DOCS fix present; historical 0002 is not replayed.')
    else:
        groups['gentoo-zh'].insert(4, ('neomacs-aacf292', '0002'))
    commands = []
    for repo, entries in groups.items():
        command = [sys.executable, str(base / 'scripts/apply-patch-if-needed.py'),
                   '--root', str(args.repos_root / repo)]
        repository_patches = []
        for group, prefix in entries:
            paths = sorted((base / 'patchsets' / group / 'repository').glob(
                '*.patch' if prefix == '*' else prefix + '*.patch'))
            if not paths:
                ap.error(f'Missing patch: {group}/{prefix}')
            for path in paths:
                repository_patches.append(path)
        if repo == 'gentoo':
            repository_patches.extend(nvidia_patches(base, args.repos_root, temporary))
            repository_patches.extend(firefox_patches(base, args.repos_root, temporary))
            repository_patches.extend(thunderbird_patches(base, args.repos_root, temporary))
        directory = temporary / repo
        directory.mkdir()
        for path in prepare_repository_patches(args.repos_root / repo, repository_patches, directory):
            command += ['--patch', str(path)]
        commands.append(command)
    for command in commands:
        subprocess.run(command, check=True)
    if args.apply:
        for command in commands:
            apply_repository_command(command)


if __name__ == '__main__':
    main()
