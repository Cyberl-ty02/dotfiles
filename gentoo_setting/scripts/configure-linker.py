#!/usr/bin/env python3
"""Preview, apply, verify or restore the PC/WSL userland linker policy."""
from __future__ import annotations

import argparse
import datetime
import os
from pathlib import Path
import subprocess
import sys
import tempfile


SETTINGS = Path(__file__).resolve().parents[1]
PROFILES = {
    "pc": SETTINGS / "pc",
    "wsl": SETTINGS / "wsl",
}
SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))
import linker_policy


def parse_arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--policy",
        choices=linker_policy.POLICIES,
        help="auto, wild or lld; mold is an explicit recovery option",
    )
    group.add_argument("--linker", choices=linker_policy.LINKERS, help=argparse.SUPPRESS)
    parser.add_argument(
        "--clang-major",
        action="append",
        default=[],
        help="Clang slot to configure; repeat for multiple slots",
    )
    parser.add_argument(
        "--profile",
        choices=tuple(PROFILES),
        default="pc",
        help="Configuration profile to render (default: pc)",
    )
    parser.add_argument("--root", type=Path, default=Path("/"), help=argparse.SUPPRESS)
    parser.add_argument("--backup-dir", type=Path, help="parent directory for backups")
    parser.add_argument("--dry-run", action="store_true", help="preview without writing")
    parser.add_argument("--apply", action="store_true", help="write after verification")
    parser.add_argument(
        "--restore",
        type=Path,
        help="restore a previously created backup directory",
    )
    return parser.parse_args()


def ensure_root_access(root: Path, action: str) -> None:
    if root == Path("/") and os.geteuid() != 0:
        raise ValueError(f"Run {action} as root inside the target system/chroot.")


def configured_majors(args, root: Path) -> list[str]:
    if args.clang_major:
        if not all(major.isdigit() for major in args.clang_major):
            raise ValueError("Invalid Clang major")
        return sorted(set(args.clang_major), key=int)
    majors = linker_policy.discover_clang_majors(root)
    if not majors:
        raise ValueError("No installed Clang slots found")
    return majors


def rendered_configs(
    profile: Path, majors: list[str], linker: str, root: Path
) -> tuple[dict[Path, bytes], dict[Path, str]]:
    template_make = profile / "portage/make.conf"
    target_make = root / "etc/portage/make.conf"
    if not template_make.is_file():
        raise ValueError(f"Repository make.conf template missing: {template_make}")
    if not target_make.is_file() or target_make.is_symlink():
        raise ValueError(f"Target Portage make.conf missing or not regular: {target_make}")
    existing_make = target_make.read_text()
    try:
        desired_make = linker_policy.update_make_conf(
            existing_make, template_make.read_text(), linker
        )
    except ValueError as error:
        raise ValueError(f"{target_make}: {error}") from error

    changes: dict[Path, bytes] = {}
    config_paths: dict[Path, str] = {}
    if desired_make != existing_make:
        changes[target_make] = desired_make.encode()
    for major in majors:
        template_path = profile / "clang" / major / "gentoo-linker.cfg"
        template = (
            template_path.read_text()
            if template_path.is_file()
            else linker_policy.DEFAULT_CLANG_CONFIG
        )
        target = root / "etc/clang" / major / "gentoo-linker.cfg"
        if target.exists():
            if target.is_symlink() or not target.is_file():
                raise ValueError(f"Target Clang config is not regular: {target}")
            existing = target.read_text()
            try:
                desired = linker_policy.update_clang_config(existing, linker)
            except ValueError as error:
                raise ValueError(f"{target}: {error}") from error
            if desired != existing:
                changes[target] = desired.encode()
            config_paths[target] = desired
        else:
            if target.is_symlink():
                raise ValueError(f"Refusing symlinked Clang config target: {target}")
            desired = linker_policy.render_clang_config(template, linker)
            changes[target] = desired.encode()
            config_paths[target] = desired
    return changes, config_paths


def verify_config_paths(
    config_paths: dict[Path, str], linker: str, root: Path
) -> None:
    with tempfile.TemporaryDirectory(prefix="linker-config-preview-") as temporary:
        preview_root = Path(temporary)
        for target, content in sorted(config_paths.items(), key=lambda item: str(item[0])):
            major = target.parent.name
            clang_binary = linker_policy.clang_binary_for_major(major, root)
            if not clang_binary:
                raise linker_policy.LinkerUnavailable(
                    f"Install Clang {major} before configuring its linker slot"
                )
            preview = preview_root / f"clang-{major}-gentoo-linker.cfg"
            preview.write_text(content)
            linker_policy.probe_config_file(clang_binary, preview, linker)


def create_backup_directory(base: Path) -> Path:
    previous_umask = os.umask(0o077)
    try:
        base.mkdir(parents=True, mode=0o700, exist_ok=True)
    finally:
        os.umask(previous_umask)
    base.chmod(0o700)
    timestamp = datetime.datetime.now().strftime("%Y%m%dT%H%M%S%f")
    return Path(tempfile.mkdtemp(prefix=f"{timestamp}-", dir=base))


def main() -> int:
    args = parse_arguments()
    if args.dry_run and args.apply:
        print("error: --dry-run and --apply cannot be combined", file=sys.stderr)
        return 2
    policy = args.policy or args.linker or "auto"
    root = args.root.resolve()
    try:
        if not root.is_dir():
            raise ValueError(f"Root directory does not exist: {root}")
        if args.restore:
            ensure_root_access(root, "restoring backups")
            count = linker_policy.restore_backup(args.restore, root)
            print(f"Restored {count} configuration paths from {args.restore}")
            return 0

        majors = configured_majors(args, root)
        selected = linker_policy.select_userland_linker(policy)
        print(f"Selected linker policy: {policy} -> {selected}")
        if selected == "mold":
            print("Note: mold is a transitional recovery option, not a formal policy.")
        changes, config_paths = rendered_configs(
            PROFILES[args.profile], majors, selected, root
        )
        verify_config_paths(config_paths, selected, root)
        for target in changes:
            action = "update" if target.exists() else "create"
            prefix = "Would " if args.dry_run else ""
            print(f"{prefix}{action} {target} -> {selected}")
        if not changes:
            print("Configuration already matches the selected policy.")
            return 0
        if args.dry_run or not args.apply:
            print("Preview only; no files were written. Add --apply to write.")
            return 0
        ensure_root_access(root, "applying linker configuration")
        backup_base = args.backup_dir
        if backup_base is None:
            backup_base = (
                root / "var/backups/linker-setup"
                if root != Path("/")
                else Path("/var/backups/linker-setup")
            )
        backup = create_backup_directory(backup_base)

        def verify_written() -> None:
            written_paths = {
                target: target.read_text() for target in config_paths
            }
            verify_config_paths(written_paths, selected, root)

        linker_policy.apply_changes(
            changes,
            backup_directory=backup,
            backup_anchor=root,
            verifier=verify_written,
        )
        print(f"Previous configuration saved to {backup}")
        return 0
    except (
        OSError,
        ValueError,
        RuntimeError,
        subprocess.CalledProcessError,
    ) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
