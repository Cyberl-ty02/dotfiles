#!/usr/bin/env python3
"""Preview or deploy Portage settings from this checkout in a new target root."""

import argparse
from configparser import ConfigParser, Error as ConfigError
from dataclasses import dataclass
from io import StringIO
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import mkdtemp


SETTINGS = Path(__file__).resolve().parents[1]
SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))
import linker_policy


PORTAGE = Path("/etc/portage")
PROFILES = {
    "musl": ("pc", "musl", "x86_64-pc-linux-musl", "default/linux/amd64/23.0/musl/llvm"),
    "wsl": ("wsl", "glibc", "x86_64-pc-linux-gnu", "default/linux/amd64/23.0/desktop"),
}

# Bind the recorded user patches to their Portage selectors. These paths do not
# pin packages. Keep package-wide selectors only where the patch group uses one.
SOURCE_PATCHES = {
    "clamtk-6.18": "app-antivirus/clamtk-6.18-r2",
    "neomacs-aacf292": "app-editors/neomacs-9999",
    "lowdown-3.1.1": "app-text/lowdown-3.1.1",
    "xmake-trybuild": "dev-build/xmake-3.1.3",
    "kwayland-sonic-ecm": "kde-plasma/kwayland",
    "ipset-7.24": "net-firewall/ipset-7.24-r1",
    "nftables-1.1.7": "net-firewall/nftables-1.1.7",
    "sonic-login-manager": "sonicde-base/sonic-login-manager",
    "sonic-quick-image-editor": "sonicde-base/sonic-quick-image-editor-0.7.0.1",
}


@dataclass(frozen=True)
class ConfigPlan:
    files: dict[Path, bytes]
    replaceable: set[Path]


def verify_target(route):
    _, libc, chost, profile = PROFILES[route]
    root = subprocess.check_output(
        ["portageq", "envvar", "ROOT", "PORTAGE_CONFIGROOT", "EPREFIX"], text=True
    ).splitlines()
    if root != ["/", "/", ""]:
        raise ValueError("Enter the target directly; unset ROOT, PORTAGE_CONFIGROOT and EPREFIX overrides.")
    if subprocess.check_output(["portageq", "envvar", "ELIBC", "CHOST"], text=True).split() != [libc, chost]:
        raise ValueError(f"Expected {libc} / {chost}; enter the matching target root.")
    tree = Path(subprocess.check_output(
        ["portageq", "get_repo_path", "/", "gentoo"], text=True
    ).strip())
    if not tree.is_absolute() or not (tree / "profiles" / profile).is_dir():
        raise ValueError("Initialize Gentoo's main repository before deploying.")
    if (PORTAGE / "make.profile").resolve() != (tree / "profiles" / profile).resolve():
        raise ValueError(f"Select {profile} in the target first.")


def overlay_plan(source):
    template = ConfigParser(interpolation=None)
    template.read(sorted((source / "repos.conf").glob("*.conf")))
    overlays = ConfigParser(interpolation=None)
    for name in template.sections():
        if name not in {"DEFAULT", "gentoo"}:
            overlays[name] = template[name]
            overlays[name].pop("main-repo", None)
    current = ConfigParser(interpolation=None, strict=False)
    config = PORTAGE / "repos.conf"
    files = [config] if config.is_file() else sorted(config.glob("*.conf"))
    current.read(files)
    for name in overlays.sections():
        if not current.has_section(name):
            continue
        if any(current[name].get(key) != value for key, value in overlays[name].items()):
            raise ValueError(f"Overlay {name} has different settings. Review its existing section first.")
        overlays.remove_section(name)
    if not overlays.sections():
        return {}
    output = StringIO()
    overlays.write(output)
    fragment = output.getvalue().encode()
    dest = config / "dotfiles-overlays.conf"
    if config.is_file():
        return {config: config.read_bytes().rstrip() + b"\n\n" + fragment}
    if dest.is_file():
        return {dest: dest.read_bytes().rstrip() + b"\n\n" + fragment}
    return {dest: fragment}


def build_config_plan(
    source,
    route,
    linker,
    *,
    target_root=Path("/"),
    portage_root=None,
    clang_majors=None,
):
    if route == "musl" and linker not in linker_policy.LINKERS:
        raise ValueError(f"Unsupported musl linker: {linker}")
    portage_root = portage_root or (target_root / "etc/portage")
    plan = {}
    replaceable = set()
    for path in sorted(source.rglob("*")):
        if not path.is_file():
            continue
        relative = path.relative_to(source)
        if relative.parts[0].startswith("package.") or relative.parts[0] in {
            "make.conf", "binrepos.conf", "env", "patches", "profile", "sets"
        }:
            content = path.read_bytes()
            destination = portage_root / relative
            if route == "musl" and relative == Path("make.conf"):
                template = path.read_text()
                if destination.exists():
                    if destination.is_symlink() or not destination.is_file():
                        raise ValueError(f"Refuse non-regular make.conf target: {destination}")
                    existing = destination.read_text()
                    rendered = linker_policy.update_make_conf(existing, template, linker)
                    if existing != rendered:
                        replaceable.add(destination)
                    content = rendered.encode()
                else:
                    if destination.is_symlink():
                        raise ValueError(f"Refuse symlinked make.conf target: {destination}")
                    content = linker_policy.render_make_conf(template, linker).encode()
            plan[destination] = content
    if route == "musl":
        for group, selector in SOURCE_PATCHES.items():
            patches = sorted((SETTINGS / "pc/patchsets" / group / "source").glob("*.patch"))
            if not patches:
                raise ValueError(f"Missing source patches: {group}")
            for patch in patches:
                plan[portage_root / "patches" / selector / patch.name] = patch.read_bytes()
        majors = (
            list(clang_majors)
            if clang_majors is not None
            else linker_policy.discover_clang_majors(target_root)
        )
        if not all(str(major).isdigit() for major in majors):
            raise ValueError("Invalid Clang major in deployment plan")
        majors = sorted({str(major) for major in majors}, key=int)
        if not majors:
            raise ValueError("No installed Clang slots found for linker configuration")
        template_root = source.parent / "clang"
        for major in majors:
            template_path = template_root / major / "gentoo-linker.cfg"
            template = (
                template_path.read_text()
                if template_path.is_file()
                else linker_policy.DEFAULT_CLANG_CONFIG
            )
            destination = target_root / "etc/clang" / major / "gentoo-linker.cfg"
            if destination.exists():
                if destination.is_symlink() or not destination.is_file():
                    raise ValueError(f"Refuse non-regular Clang config target: {destination}")
                existing = destination.read_text()
                rendered = linker_policy.update_clang_config(existing, linker)
                if existing != rendered:
                    replaceable.add(destination)
            else:
                if destination.is_symlink():
                    raise ValueError(f"Refuse symlinked Clang config target: {destination}")
                rendered = linker_policy.render_clang_config(template, linker)
            plan[destination] = rendered.encode()
    return ConfigPlan(plan, replaceable)


def config_plan(
    source,
    route,
    linker="mold",
    *,
    clang_majors=None,
    target_root=Path("/"),
    portage_root=None,
):
    return build_config_plan(
        source,
        route,
        linker,
        target_root=target_root,
        portage_root=portage_root,
        clang_majors=clang_majors,
    ).files


def verify_toolchain(route, policy=None):
    if route != "musl":
        if policy not in (None, "mold"):
            raise ValueError("The WSL deployment keeps its verified mold linker")
        for command in ("clang", "ld.lld", "ld.mold"):
            if not shutil.which(command):
                raise ValueError(f"Install {command} with the original stage settings first.")
        if subprocess.run(["portageq", "has_version", "/", "llvm-core/llvmgold"]).returncode:
            raise ValueError("Install LLVMgold for the selected LLVM slot first.")
        linker_policy.probe_linker("mold")
        return "mold"

    for command in ("clang", "ld.lld"):
        if not shutil.which(command):
            raise ValueError(f"Install {command} with the original stage settings first.")
    return linker_policy.select_musl_linker(policy or "auto")


def review(plan, stage, *, portage_root=None, replaceable=None):
    portage_root = portage_root or PORTAGE
    replaceable = replaceable or set()
    changes = {}
    for path, content in plan.items():
        for parent in path.parents:
            if parent == Path("/"):
                break
            if parent.is_symlink() or (parent.exists() and not parent.is_dir()):
                raise ValueError(f"Merge manually: {parent} must be a real directory.")
        if path.is_symlink() or (path.exists() and not path.is_file()):
            raise ValueError(f"Merge manually: {path} must be a regular file.")
        if path.exists():
            if path.read_bytes() == content:
                continue
            allowed = path in replaceable or path == portage_root / "binrepos.conf/gentoo.conf"
            if stage != "repos" and not allowed:
                raise ValueError(
                    f"Merge manually: existing file differs (local modification detected): {path}"
                )
        changes[path] = content
    return changes


def ensure_public_directory(path):
    """Create readable Portage directories without changing the caller's umask."""
    linker_policy.ensure_public_directory(path)


def verify_written_configs(plan, linker, majors, target_root=Path("/")):
    for major in majors:
        config = target_root / "etc/clang" / major / "gentoo-linker.cfg"
        if config not in plan:
            continue
        clang_binary = linker_policy.clang_binary_for_major(major, target_root)
        if not clang_binary:
            raise linker_policy.LinkerUnavailable(
                f"Install Clang {major} before deploying its linker configuration"
            )
        linker_policy.probe_config_file(clang_binary, config, linker)


def apply_plan(
    changes,
    *,
    portage_root=None,
    backup_parent=Path("/root"),
    writer=None,
    verifier=None,
):
    portage_root = portage_root or PORTAGE
    backup = Path(mkdtemp(prefix="portage-before-", dir=backup_parent))
    if portage_root.exists():
        shutil.copytree(portage_root, backup / "portage", symlinks=True)
    else:
        (backup / "portage").mkdir()
    previous_umask = os.umask(0o077)
    try:
        (backup / "changed").mkdir(mode=0o700)
    finally:
        os.umask(previous_umask)
    linker_policy.apply_changes(
        changes,
        backup_directory=backup / "changed",
        backup_anchor=Path("/"),
        writer=writer,
        verifier=verifier,
    )
    return backup


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("route", choices=PROFILES)
    parser.add_argument("stage", choices=("repos", "config"))
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--linker-policy",
        choices=linker_policy.POLICIES,
        help="musl userland policy (default: auto; mold is recovery-only)",
    )
    group.add_argument(
        "--linker",
        choices=linker_policy.LINKERS,
        help=argparse.SUPPRESS,
    )
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    try:
        verify_target(args.route)
        source = SETTINGS / PROFILES[args.route][0] / "portage"
        requested_policy = args.linker_policy or args.linker
        if args.route == "musl":
            policy = requested_policy or "auto"
        else:
            if requested_policy not in (None, "mold"):
                raise ValueError("The WSL deployment keeps its verified mold linker")
            policy = "mold"
        if args.stage == "repos":
            changes = review(overlay_plan(source), args.stage)
        else:
            linker = verify_toolchain(args.route, policy)
            if args.route == "musl":
                print(f"Selected Portage linker policy: {policy} -> {linker}")
                if linker == "mold":
                    print("Note: mold is a transitional recovery option, not a formal policy.")
            clang_majors = (
                linker_policy.discover_clang_majors()
                if args.route == "musl"
                else None
            )
            config = build_config_plan(
                source,
                args.route,
                linker,
                clang_majors=clang_majors,
            )
            changes = review(
                config.files,
                args.stage,
                replaceable=config.replaceable,
            )
        for path in changes:
            print(f"{'Replace' if path.exists() else 'Create'} {path}")
        if not changes:
            print("All selected files already match.")
        elif args.apply:
            if os.geteuid() != 0:
                raise ValueError("Run --apply as root inside the target.")
            verifier = None
            if args.stage == "config" and args.route == "musl":
                verifier = lambda: verify_written_configs(
                    config.files,
                    linker,
                    clang_majors,
                )
            backup = apply_plan(changes, verifier=verifier)
            print(f"Backup: {backup / 'portage'}", flush=True)
        else:
            print("Preview only. Apply after reviewing the target and the source files.")
    except (OSError, ValueError, ConfigError, RuntimeError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
