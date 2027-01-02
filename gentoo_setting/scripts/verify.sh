#!/bin/sh
set -eu

usage() {
  echo "Usage: verify.sh [pc|wsl]" >&2
}

role=${1:-pc}
case "$role" in
  pc|wsl) ;;
  *) usage; exit 2 ;;
esac

repo_root=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
settings="$repo_root/gentoo_setting"

check_sorted() {
  LC_ALL=C sort -c "$1"
}

echo "Checking shell syntax"
sh -n "$settings/scripts/bootstrap-user.sh"
sh -n "$settings/scripts/deploy-doom.sh"
sh -n "$settings/scripts/sync-rscode.sh"
sh -n "$settings/scripts/sync-vscodium.sh"
sh -n "$settings/pc/scripts/maven-host.sh"
sh -n "$settings/pc/scripts/cuda-python.sh"
sh -n "$settings/scripts/verify.sh"
sh -n "$repo_root/private_dot_local/bin/executable_lean"
bash -n "$settings/scripts/upgrade-sonicde.sh"
bash -n "$settings/pc/scripts/configure-linker.sh"
bash -n "$repo_root/dot_bashrc"
zsh -n "$repo_root/dot_zshrc"

echo "Checking Codex launcher Python syntax"
python3 - "$settings/pc/scripts" <<'PY'
import ast
from pathlib import Path
import sys

root = Path(sys.argv[1])
for name in (
    "firstboot-audit.py",
    "install-rscode-icon.py",
    "launch-codium.py",
    "restore-repository-patches.py",
    "resume-codex.py",
):
    path = root / name
    ast.parse(path.read_text(), filename=str(path))
PY
python3 - "$settings/scripts" <<'PY'
import ast
from pathlib import Path
import sys

root = Path(sys.argv[1])
for name in (
    "configure-linker.py",
    "deploy-portage.py",
    "linker_policy.py",
):
    path = root / name
    ast.parse(path.read_text(), filename=str(path))
PY
python3 - "$repo_root/private_dot_local/bin/executable_chromium-svg-audit" <<'PY'
import ast
from pathlib import Path
import sys

path = Path(sys.argv[1])
ast.parse(path.read_text(), filename=str(path))
PY
if [ "$(cat "$repo_root/private_dot_local/bin/symlink_lake")" != "lean" ]; then
  echo "lake must remain a symlink to the lean launcher" >&2
  exit 1
fi

echo "Checking repository patch restoration and desktop upgrade plans"
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover \
  -s "$settings/scripts/tests" -p 'test_*.py'

if command -v emacs >/dev/null 2>&1; then
  echo "Checking Emacs Lisp delimiters"
  for elisp in "$repo_root"/dot_config/doom/*.el; do
    emacs --batch -Q --eval \
      "(with-temp-buffer (insert-file-contents \"$elisp\") (check-parens))"
  done
fi

echo "Checking sorted package lists"
check_sorted "$settings/pc/world_packages.txt"
check_sorted "$settings/wsl/world_packages.txt"
for manifest in "$settings"/manifests/*.txt; do
  check_sorted "$manifest"
done
for manifest in "$repo_root"/vscodium/extensions-*.txt; do
  check_sorted "$manifest"
done

echo "Checking JSON configuration"
python3 -m json.tool \
  "$repo_root/dot_config/private_VSCodium/User/settings.json" >/dev/null
python3 -m json.tool \
  "$repo_root/dot_rscode/User/settings.json" >/dev/null
python3 -m json.tool \
  "$repo_root/windows_setting/AppData/Roaming/VSCodium/User/settings.json" \
  >/dev/null
python3 - "$repo_root" <<'PY'
from pathlib import Path
import sys
from xml.etree import ElementTree as ET

root = Path(sys.argv[1])
for relative in (
    "gentoo_setting/pc/desktop/fontconfig/local.conf",
    "gentoo_setting/pc/scripts/cjk-readable.conf",
    "dot_var/app/io.github.rokartur.rscode/config/fontconfig/conf.d/60-cjk-readable.conf",
):
    ET.parse(root / relative)
PY
if grep -qx 'com.vscodium.codium' \
    "$settings/pc/scripts/flatpak-apps.txt"; then
  echo "Retired VSCodium must not remain in the Gentoo Flatpak bootstrap list" >&2
  exit 1
fi
if grep -Fq '.vscode-oss' \
    "$repo_root/private_dot_local/bin/executable_codex" \
    "$settings/pc/scripts/resume-codex.py"; then
  echo "Retired VSCodium extension paths must not remain in Codex launchers" >&2
  exit 1
fi

echo "Checking scoped MITNC consistency"
python3 - "$repo_root" <<'PY'
from pathlib import Path
import hashlib
import sys

root = Path(sys.argv[1])
canonical = root / "LICENSES/MITNC-1.0.txt"
retired = root / "LICENSES/MITNC-1.1.txt"
if retired.exists():
    raise SystemExit("retired LICENSES/MITNC-1.1.txt must not remain in the current tree")
if not canonical.is_file():
    raise SystemExit("LICENSES/MITNC-1.0.txt is missing")
if hashlib.sha256(canonical.read_bytes()).hexdigest() != "128a3c3c1b5bc41661ed77a7ca5682f06fc4ca8353dc51c9fa327c2ea28c9259":
    raise SystemExit("LICENSES/MITNC-1.0.txt does not match the canonical Cyberl-ty02 copy")
for relative in ("README.md", "LICENSES/README.md"):
    text = (root / relative).read_text()
    if "MITNC-1.0" not in text or "LicenseRef-MITNC-1.0" not in text:
        raise SystemExit(f"{relative} must reference MITNC-1.0 and LicenseRef-MITNC-1.0")
    if "MITNC-1.1.txt" in text:
        raise SystemExit(f"{relative} still links retired MITNC-1.1.txt")
PY

echo "Checking package atoms with Portage"
python3 - "$settings" <<'PY'
from pathlib import Path
import sys

from portage.dep import Atom

root = Path(sys.argv[1])
paths = [root / "pc/world_packages.txt", root / "wsl/world_packages.txt"]
paths.extend(sorted((root / "manifests").glob("*.txt")))
for path in paths:
    for line_number, raw_line in enumerate(path.read_text().splitlines(), 1):
        atom = raw_line.strip()
        if atom and not atom.startswith("#"):
            try:
                Atom(atom)
            except Exception as error:
                raise SystemExit(f"{path}:{line_number}: {error}") from error
PY

echo "Checking unified PC/WSL linker policy"
python3 - "$settings" <<'PY'
from pathlib import Path
import sys

settings = Path(sys.argv[1])
for role in ("pc", "wsl"):
    make_conf = settings / role / "portage/make.conf"
    active = [
        line.strip()
        for line in make_conf.read_text().splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]
    joined = "\n".join(active)
    for required in (
        'DEFAULT_LINKER="wild"',
        'LD="ld.wild"',
        "CLANG_LTO_LINK_FLAGS=",
    ):
        if required not in joined:
            raise SystemExit(f"{make_conf} is missing {required}")
    if "-fuse-ld=mold" in joined:
        raise SystemExit(f"{make_conf} still selects mold")
    world = (settings / role / "world_packages.txt").read_text().splitlines()
    if "sys-devel/mold" in world or "sys-devel/wild" not in world:
        raise SystemExit(f"{role} world must select Wild instead of mold")

development = (settings / "manifests/development.txt").read_text().splitlines()
if "sys-devel/mold" in development or "sys-devel/wild" not in development:
    raise SystemExit("shared development manifest must select Wild instead of mold")

for relative in (
    "wsl/portage/env/linker-lld",
    "wsl/portage/env/linker-lld-thin",
):
    if not (settings / relative).is_file():
        raise SystemExit(f"missing WSL linker environment: {relative}")
PY

echo "Checking PC and WSL privilege policy boundaries"
for role_name in pc wsl; do
  world_list="$settings/$role_name/world_packages.txt"
  if grep -qx 'app-admin/doas' "$world_list"; then
    echo "error: $role_name must not select retired app-admin/doas; use app-admin/sudo-rs" >&2
    exit 1
  fi
  if ! grep -qx 'app-admin/sudo-rs' "$world_list"; then
    echo "error: $role_name world list must contain app-admin/sudo-rs" >&2
    exit 1
  fi
done
if grep -Eq '^app-admin/doas[[:space:]]' \
  "$settings/pc/portage/package.use/desktop" \
  "$settings/wsl/portage/package.use/base_system"; then
  echo "error: obsolete app-admin/doas USE rules remain" >&2
  exit 1
fi
if ! grep -Eq '^app-admin/sudo-rs[[:space:]]+.*system-names' \
  "$settings/pc/portage/package.use/desktop"; then
  echo "error: PC sudo-rs USE policy must select system-names" >&2
  exit 1
fi
if ! grep -Eq '^app-admin/sudo-rs[[:space:]]+.*system-names' \
  "$settings/wsl/portage/package.use/base_system"; then
  echo "error: WSL sudo-rs USE policy must select system-names" >&2
  exit 1
fi

echo "Previewing chezmoi changes (no files are written)"
# A managed target may have changed since chezmoi last wrote it.  In a
# non-interactive dry run, allow the preview to choose the source version so
# chezmoi does not stop at its overwrite prompt with EOF.
chezmoi --source "$repo_root" --dry-run --no-tty apply --force >/dev/null

if [ "$role" = pc ] && [ -r /var/lib/portage/world ]; then
  echo "Comparing the live PC world file"
  if ! cmp -s /var/lib/portage/world "$settings/pc/world_packages.txt"; then
    echo "warning: live world differs from pc/world_packages.txt" >&2
  fi
fi

echo "Verification completed for role: $role"
