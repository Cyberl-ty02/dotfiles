#!/bin/bash
# Explicit root entry point; never reboots, restarts the display manager or depcleans.
set -Eeuo pipefail
export LC_ALL=C.UTF-8
if [[ -n ${SONICDE_PROXY:-} ]]; then
  export http_proxy="$SONICDE_PROXY" https_proxy="$SONICDE_PROXY"
  export HTTP_PROXY="$SONICDE_PROXY" HTTPS_PROXY="$SONICDE_PROXY"
fi

repo_root=$(CDPATH= cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)
mode=${1:-desktop}
boot_exclude='sys-kernel/* sys-boot/* virtual/dist-kernel virtual/linux-sources'
graphics_exclude='x11-base/xlibre-server x11-base/xorg-server x11-drivers/nvidia-drivers'
# Keep coordinated toolchain and database ABI changes out of routine desktop upgrades.
sensitive_exclude='dev-db/postgresql dev-lang/rust dev-lang/rust-bin dev-java/*jdk* dev-java/dragonwell-bin virtual/jdk llvm-core/* llvm-runtimes/* sys-devel/binutils* sys-devel/clang* sys-devel/gcc sys-libs/binutils* sys-libs/glibc sys-libs/musl sys-libs/nvidia-musl-compat sys-firmware/nvidia* dev-util/cuda* x11-drivers/nvidia*'
common=(--verbose --update --deep --newuse --backtrack=100 --autounmask=n --keep-going=n --color=n)
targets=(@world '>=sonicde-base/sonicde-meta-6.8.0' sonicde-base/sonic-print-management)

list_news() {
  local output status
  if output=$(eselect news list); then
    printf '%s\n' "$output"
    return 0
  else
    status=$?
  fi
  printf '%s\n' "$output"
  if [[ $status == 1 && $output == *'News items:'* && $output =~ \[[0-9]+\] ]]; then
    printf '%s\n' 'News listing returned 1 after rendering entries; review relevant news before upgrading.'
    return 0
  fi
  return "$status"
}

check_plan() {
  python3 - "$1" "${2:?missing excluded atoms}" <<'PY'
from fnmatch import fnmatchcase
import re
import sys
from pathlib import Path
from portage.versions import cpv_getkey

text = Path(sys.argv[1]).read_text()
problems = []
plans = 0
for line in text.splitlines():
    if re.search(r'skipped|^!!!|^WARNING:|^ \* Error:', line, re.I):
        problems.append(line)
    match = re.match(r'^\[(?:ebuild|binary)([^\]]*)\]\s+(\S+)', line)
    if match:
        flags, package = match.groups()
        plans += 1
        key = cpv_getkey(package.split(':', 1)[0])
        if ('D' in flags or '9999' in package or key == 'sys-apps/systemd'
                or any(fnmatchcase(key, pattern) for pattern in sys.argv[2].split())):
            problems.append(line)
    elif line.startswith('['):
        problems.append(line)
summary = re.findall(r'^Total: (\d+) packages?\b', text, re.M)
if summary != [str(plans)]:
    problems.append('missing or inconsistent verbose Portage plan total')
if problems:
    raise SystemExit('Unsafe or incomplete upgrade plan:\n' + '\n'.join(problems))
print('In-scope plan accepted: no excluded targets, downgrades, live packages, systemd or skipped updates.')
PY
}

case "$mode" in
  --check-plan)
    [[ $# == 2 ]] || { echo 'Usage: upgrade-sonicde.sh --check-plan FILE' >&2; exit 2; }
    check_plan "$2" "$boot_exclude $graphics_exclude $sensitive_exclude"
    exit 0
    ;;
  --plan)
    # Read-only dependency check, optionally against a prepared configuration root.
    plan_file=$(mktemp /tmp/sonicde-plan.XXXXXX)
    config_args=()
    if [[ $# -ge 2 ]]; then config_args=(--config-root="$2"); fi
    exclude="$boot_exclude $graphics_exclude $sensitive_exclude"
    emerge "${config_args[@]}" --pretend "${common[@]}" \
      --exclude="$exclude" "${targets[@]}" 2>&1 | tee "$plan_file"
    check_plan "$plan_file" "$exclude"
    printf 'Plan saved to %s\n' "$plan_file"
    exit 0
    ;;
  all|desktop|graphics|sync) ;;
  *) echo 'Usage: upgrade-sonicde.sh [desktop|graphics|all|sync|--plan [CONFIG_ROOT]|--check-plan FILE]' >&2; exit 2 ;;
esac

if (( EUID != 0 )); then
  echo 'Run this script as root in a local terminal; no password is accepted by this script.' >&2
  exit 1
fi
for command in btrfs emerge flock findmnt python3 eselect rc-service git tar portageq; do
  command -v "$command" >/dev/null || { echo "Missing command: $command" >&2; exit 1; }
done
exec 9>/run/lock/sonicde-upgrade.lock
flock -n 9 || { echo 'Another SonicDE upgrade is running.' >&2; exit 1; }
if pgrep -x emerge >/dev/null; then
  echo 'Another emerge process is running; wait for it to finish.' >&2
  exit 1
fi
[[ $(findmnt -n -o FSTYPE /) == btrfs && $(findmnt -n -o FSTYPE /home) == btrfs ]]
[[ $(findmnt -n -o TARGET -T /var/db/pkg) == / ]]
[[ $(findmnt -n -o TARGET -T /var/lib/portage) == / ]]
[[ $(findmnt -n -o TARGET -T /boot) == /boot ]]
btrfs subvolume show / >/dev/null
btrfs subvolume show /home >/dev/null

upgrade_stamp=$(date +%Y%m%d-%H%M%S)-$$
backup="/root/sonicde-before-$upgrade_stamp"
log_dir="/var/log/sonicde-upgrade/$upgrade_stamp"
install -d -m 700 "$backup"
install -d -m 755 /var/log/sonicde-upgrade "$log_dir"
touch "$log_dir/run.log"
chmod 644 "$log_dir/run.log"
ln -sfn "$log_dir" /var/log/sonicde-upgrade/latest
exec > >(tee -a "$log_dir/run.log") 2>&1
trap 'code=$?; printf "FAILED (%s). See %s; backup: %s\n" "$code" "$log_dir" "$backup"; exit "$code"' ERR

check_space() {
  python3 -c 'import shutil,sys; sys.exit(0 if shutil.disk_usage("/").free >= 20*2**30 else "Root has less than 20 GiB free; stopping.")'
}
check_space
echo "Mode: $mode; logs: $log_dir; backup: $backup"
findmnt -rn -o TARGET,SOURCE,FSTYPE
btrfs subvolume list / > "$log_dir/subvolumes.txt"
# Nested VDB/world subvolumes would be omitted by the root snapshot.
if grep -Eq ' path (@/)?var/(db/pkg|lib/portage)(/|$)' "$log_dir/subvolumes.txt"; then
  echo 'VDB/world are separate subvolumes; arrange a matching backup before upgrading.' >&2
  exit 1
fi
cp -a /etc/portage "$backup/portage"
cp -a /var/lib/portage/world "$backup/world"
if [[ -e /var/lib/portage/world_sets ]]; then cp -a /var/lib/portage/world_sets "$backup/world_sets"; fi
cp -a /boot "$backup/boot"
install -d -m 700 /.snapshots
btrfs subvolume snapshot -r / "/.snapshots/sonicde-root-$upgrade_stamp"
btrfs subvolume snapshot -r /home "/.snapshots/sonicde-home-$upgrade_stamp"
printf '%s\n' "/.snapshots/sonicde-root-$upgrade_stamp" "/.snapshots/sonicde-home-$upgrade_stamp" > "$backup/snapshots"

config_updates() {
  find /etc -type f -name '._cfg????_*' -print > "$log_dir/config-updates.txt"
  if [[ -s "$log_dir/config-updates.txt" ]]; then
    echo 'Configuration updates need review before continuing:'
    cat "$log_dir/config-updates.txt"
    exit 1
  fi
}

run_stage() {
  local stage=$1 exclude=$2
  shift 2
  local extra=("$@")
  emerge --pretend "${common[@]}" --exclude="$exclude" "${extra[@]}" "${targets[@]}" 2>&1 \
    | tee "$log_dir/$stage-plan.log"
  check_plan "$log_dir/$stage-plan.log" "$exclude"
  # Finish downloads before replacing any packages in this stage.
  check_space
  emerge --fetchonly "${common[@]}" --exclude="$exclude" "${extra[@]}" "${targets[@]}"
  check_space
  emerge --oneshot "${common[@]}" --exclude="$exclude" "${extra[@]}" "${targets[@]}"
  config_updates
}

config_updates
if [[ "$mode" != graphics ]]; then
  # Routine updates use the live policy. A deliberate policy deployment has its
  # own reviewed, backed-up entry (deploy-portage.py); it is not part of sync.
  # A root snapshot may omit repo mounts: preserve local recipe edits separately.
  install -d -m 700 "$backup/repos"
  read -ra repos <<< "$(portageq get_repos /)"
  ((${#repos[@]})) || { echo 'No Portage repositories found.' >&2; exit 1; }
  for repo in "${repos[@]}"; do
    dir=$(portageq get_repo_path / "$repo")
    [[ -d "$dir/.git" ]] || { echo "No Git checkout for $repo; review sync first." >&2; exit 1; }
    git_repo=(git -c safe.directory="$dir" -C "$dir")
    "${git_repo[@]}" rev-parse HEAD > "$backup/repos/$repo.head"
    "${git_repo[@]}" diff --binary --no-ext-diff --no-textconv HEAD > "$backup/repos/$repo.patch"
    "${git_repo[@]}" ls-files --others --exclude-standard -z > "$backup/repos/$repo.untracked"
    tar -C "$dir" --create --file="$backup/repos/$repo.tar" --null --files-from="$backup/repos/$repo.untracked"
    tar -C "$dir" --compare --file="$backup/repos/$repo.tar"
  done
  if [[ ${SONICDE_OFFICIAL_SOURCES:-0} == 1 ]]; then
    # Supply the complete config: PORTAGE_REPOSITORIES replaces repos.conf loading.
    # Only source addresses change; signature verification and other overlays remain.
    PORTAGE_REPOSITORIES=$(python3 - <<'PY'
import configparser
import io
import portage

config = configparser.RawConfigParser()
config.read_string(portage.settings.repositories.config_string())
config.set('gentoo', 'sync-uri', 'https://github.com/gentoo-mirror/gentoo.git')
config.set('gentoo-zh', 'sync-uri', 'https://github.com/gentoo-zh/overlay.git')
output = io.StringIO()
config.write(output)
print(output.getvalue(), end='')
PY
)
    export PORTAGE_REPOSITORIES
    export GENTOO_MIRRORS=https://distfiles.gentoo.org
    echo 'Using official source addresses for this process only; on-disk defaults stay domestic.'
  fi
  emerge --sync
  # Portage may clean tracked and untracked overlay changes during sync.
  # Recheck every recorded recipe patch as a group before restoring any of them.
  python3 "$repo_root/gentoo_setting/pc/scripts/restore-repository-patches.py"
  python3 "$repo_root/gentoo_setting/pc/scripts/restore-repository-patches.py" --apply
  list_news
  config_updates
  if [[ "$mode" == sync ]]; then
    printf 'Repositories synchronized and patches restored. Review the upgrade plan before installing.\nBackup: %s\nLogs: %s\n' "$backup" "$log_dir"
    exit 0
  fi
  run_stage desktop "$boot_exclude $graphics_exclude $sensitive_exclude"
  # Both desktop targets were included in the plan. Keep the user's world choices.
  emerge --oneshot --autounmask=n --keep-going=n --exclude="$boot_exclude $graphics_exclude $sensitive_exclude" @preserved-rebuild
fi
if [[ "$mode" != desktop ]]; then
  run_stage graphics "$boot_exclude $sensitive_exclude" --reinstall-atoms=x11-drivers/xf86-input-libinput
  emerge --oneshot --autounmask=n --keep-going=n --exclude="$boot_exclude $sensitive_exclude" @x11-module-rebuild
  emerge --oneshot --autounmask=n --keep-going=n --exclude="$boot_exclude $sensitive_exclude" @preserved-rebuild
fi
config_updates
exclude="$boot_exclude $sensitive_exclude"
if [[ "$mode" == desktop ]]; then exclude+=" $graphics_exclude"; fi
emerge --pretend "${common[@]}" --exclude="$exclude" "${targets[@]}" 2>&1 \
  | tee "$log_dir/final-plan.log"
check_plan "$log_dir/final-plan.log" "$exclude"
rc-service soniclogin status
rc-update show > "$log_dir/services.txt"
printf 'Package upgrade completed. Verify login, lock/unlock, audio, input and portals before cleanup or reboot.\n'
printf 'Backup: %s\nLogs: %s\n' "$backup" "$log_dir"
