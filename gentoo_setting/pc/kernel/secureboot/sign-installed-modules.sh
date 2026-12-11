#!/usr/bin/env bash
set -euo pipefail

DIR=/etc/kernel/secureboot
KEY="$DIR/MOK.pem"
CERT="$DIR/MOK.cer"
KVER="${1:-$(uname -r)}"
MODULES="/lib/modules/$KVER"
MIN_FREE_KIB=$((20 * 1024 * 1024))

die() {
  printf 'error: %s\n' "$*" >&2
  exit 1
}

has_signature() {
  tail -c 64 "$1" | grep -a -q '~Module signature appended~'
}

[[ $EUID -eq 0 ]] || die "run as root"
[[ -r $KEY && -r $CERT ]] || die "MOK key material is unavailable"
[[ -d $MODULES ]] || die "module tree is missing: $MODULES"

free_kib="$(df --output=avail -k / | tail -n 1 | tr -d ' ')"
(( free_kib >= MIN_FREE_KIB )) ||
  die "root filesystem has less than 20 GiB free"

SIGN_FILE=
for candidate in \
  "$MODULES/build/scripts/sign-file" \
  "/usr/src/linux-$KVER/scripts/sign-file"; do
  if [[ -x $candidate ]]; then
    SIGN_FILE=$candidate
    break
  fi
done
[[ -n $SIGN_FILE ]] || die "kernel sign-file tool was not found"

export KEY CERT SIGN_FILE
find "$MODULES" -type f -name '*.ko' -print0 |
  xargs -0 -r -n 1 -P 4 bash -c '
    module=$1
    if ! tail -c 64 "$module" | grep -a -q "~Module signature appended~"; then
      "$SIGN_FILE" sha512 "$KEY" "$CERT" "$module" || exit 125
    fi
  ' bash ||
  die "one or more modules could not be signed"

unsigned=0
while IFS= read -r -d '' module; do
  if ! has_signature "$module"; then
    printf 'unsigned: %s\n' "$module" >&2
    ((unsigned += 1))
  fi
done < <(find "$MODULES" -type f -name '*.ko' -print0)

(( unsigned == 0 )) || die "$unsigned module signatures are still missing"

# 私有维护进程可能采用 umask 077；公开的模块索引必须可被普通用户查询。
# 仅重建索引，不改变签名密钥或模块文件的权限。
(
  umask 022
  depmod -a "$KVER"
)

printf 'All modules under %s have kernel signature trailers.\n' "$MODULES"
printf 'Rebuild the initramfs before restarting into this kernel:\n'
printf '  dracut --force --kver %q\n' "$KVER"
