#!/bin/sh
# Preview by default; only explicit --apply changes RSCode extensions.
set -eu
export LC_ALL=C
apply=false
case "${1:-}" in
  "") ;;
  --apply) apply=true ;;
  -h|--help) echo "Usage: sync-rscode.sh [--apply]"; exit 0 ;;
  *) echo "Usage: sync-rscode.sh [--apply]" >&2; exit 2 ;;
esac

rscode_cmd=${RSCODE_COMMAND:-}
if [ -z "$rscode_cmd" ]; then
  rscode_cmd=$(command -v rscode 2>/dev/null || true)
fi
if [ -z "$rscode_cmd" ] && [ -x "$HOME/.local/bin/rscode" ]; then
  rscode_cmd="$HOME/.local/bin/rscode"
fi
[ -n "$rscode_cmd" ] || { echo "RSCode is not installed" >&2; exit 1; }

repo_root=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT HUP INT TERM

manifest() {
  awk '/^[A-Za-z0-9_-]+[.][A-Za-z0-9_.-]+$/ {print tolower($0)}' "$@" | LC_ALL=C sort -u
}

refresh() {
  "$rscode_cmd" --list-extensions >"$work/cli-list" || return $?
  manifest "$work/cli-list" >"$work/installed"
}

manifest "$repo_root/vscodium/extensions-common.txt" "$repo_root/vscodium/extensions-linux.txt" >"$work/base"
manifest "$repo_root/vscodium/extensions-excluded.txt" >"$work/excluded"
cat >>"$work/excluded" <<'EOF'
github.vscode-pull-request-github
jeanp413.open-remote-ssh
jeanp413.open-remote-wsl
nailyzero.vscode-naily-ets
EOF
LC_ALL=C sort -u -o "$work/excluded" "$work/excluded"
comm -23 "$work/base" "$work/excluded" >"$work/wanted"

if [ -n "$(comm -12 "$work/wanted" "$work/excluded")" ]; then
  echo "Conflicting desired and excluded extension IDs" >&2; exit 1
fi

refresh
comm -12 "$work/excluded" "$work/installed" >"$work/pending"
if "$apply"; then
  # Removing a pack can also remove its members. Refresh and re-check after
  # each pass rather than trusting a stale installed index.
  while [ -s "$work/pending" ]; do
    cp "$work/pending" "$work/previous"
    while IFS= read -r extension; do
      refresh
      grep -Fqx "$extension" "$work/installed" || continue
      echo "Removing incompatible extension: $extension"
      "$rscode_cmd" --uninstall-extension "$extension" >"$work/last-removal" 2>&1 || true
    done <"$work/previous"
    refresh
    comm -12 "$work/excluded" "$work/installed" >"$work/pending"
    if cmp -s "$work/previous" "$work/pending"; then
      cat "$work/last-removal" >&2
      echo "Excluded extensions still have dependents; review before continuing" >&2
      exit 1
    fi
  done
else
  while IFS= read -r extension; do echo "Would remove incompatible extension: $extension"; done <"$work/pending"
fi

refresh
comm -23 "$work/wanted" "$work/installed" >"$work/missing"
while IFS= read -r extension; do
  if "$apply"; then
    echo "Installing: $extension"
    "$rscode_cmd" --install-extension "$extension"
  else
    echo "Would install: $extension"
  fi
done <"$work/missing"

if "$apply"; then
  refresh
  [ -z "$(comm -23 "$work/wanted" "$work/installed")" ] || { echo "Missing desired extensions" >&2; exit 1; }
  [ -z "$(comm -12 "$work/excluded" "$work/installed")" ] || { echo "Excluded extension reinstalled" >&2; exit 1; }
  echo "RSCode extension manifest verified. Existing editor windows may require a normal restart."
else
  echo "Preview only. Re-run with --apply to synchronize." >&2
fi
