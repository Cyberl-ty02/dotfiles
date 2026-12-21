#!/usr/bin/env bash
set -euo pipefail

app_id=com.vscodium.codium
wrapper_dir="$HOME/.var/app/$app_id/data/node/bin"
wrapper="$wrapper_dir/node"

usage() {
    cat <<'EOF'
Usage: install-codium-node-wrapper.sh [--cleanup]

Install a zero-copy Node compatibility wrapper in VSCodium's user data
directory. VSCodium adds that directory to PATH before starting Codex, so
context-mode hooks can run node through VSCodium's bundled Electron runtime.
EOF
}

die() {
    printf '%s\n' "$*" >&2
    exit 1
}

cleanup=false
for arg in "$@"; do
    case "$arg" in
        --cleanup) cleanup=true ;;
        -h|--help) usage; exit 0 ;;
        *) die "Unknown argument: $arg" ;;
    esac
done

if "$cleanup"; then
    if [ -f "$wrapper" ] && grep -q 'VSCodium Electron binary not found' "$wrapper"; then
        rm -f -- "$wrapper"
        rmdir -- "$wrapper_dir" 2>/dev/null || true
        printf 'Removed VSCodium Node wrapper %s\n' "$wrapper"
    else
        printf 'No repository-managed Node wrapper found at %s\n' "$wrapper"
    fi
    exit 0
fi

command -v flatpak >/dev/null || die "flatpak is required"
flatpak info "$app_id" >/dev/null 2>&1 || die "Flatpak $app_id is not installed"

if flatpak run --command=sh "$app_id" -c '
    PATH=/app/bin:/usr/bin:/usr/local/bin
    node -e '"'"'const [major, minor] = process.versions.node.split(".").map(Number);
        if (major < 24 || (major === 24 && minor < 15)) process.exit(1);
        require("node:sqlite");'"'"'
' >/dev/null 2>&1; then
    if [ -f "$wrapper" ] && grep -q 'VSCodium Electron binary not found' "$wrapper"; then
        rm -f -- "$wrapper"
        rmdir -- "$wrapper_dir" 2>/dev/null || true
    fi
    printf 'VSCodium provides a suitable Node runtime; no wrapper needed.\n'
    exit 0
fi

mkdir -p "$wrapper_dir"
tmp=$(mktemp "$wrapper_dir/.node.XXXXXX")
cleanup_tmp() {
    if [ -n "${tmp:-}" ] && [ -f "$tmp" ]; then
        rm -f -- "$tmp"
    fi
}
trap cleanup_tmp EXIT

cat > "$tmp" <<'WRAPPER'
#!/bin/sh
set -eu

for binary in /app/share/codium/com.vscodium.codium /app/codium/codium /app/share/codium/codium; do
    if [ -x "$binary" ]; then
        export ELECTRON_RUN_AS_NODE=1
        exec "$binary" "$@"
    fi
done

printf '%s\n' 'VSCodium Electron binary not found for Node compatibility wrapper' >&2
exit 127
WRAPPER
chmod 0755 "$tmp"

if ! version=$(flatpak run --command=sh "$app_id" -c "exec '$tmp' --version" 2>/dev/null); then
    die "VSCodium Electron Node wrapper check failed."
fi

mv -f -- "$tmp" "$wrapper"
tmp=

printf 'Installed VSCodium Node wrapper at %s (%s)\n' "$wrapper" "$version"
