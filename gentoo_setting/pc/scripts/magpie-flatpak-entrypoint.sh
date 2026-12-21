#!/bin/sh
set -eu

data="${XDG_DATA_HOME:-$HOME/.local/share}/magpie"
seed=/app/share/magpie/magpie
seed_version=$(cat /app/share/magpie/seed-version 2>/dev/null || true)
binary="$data/magpie"
marker="$data/seed-version"

if [ ! -x "$binary" ] || [ ! -f "$marker" ] || [ "$(cat "$marker" 2>/dev/null || true)" != "$seed_version" ]; then
    mkdir -p "$data"
    cp "$seed" "$binary.tmp"
    chmod 755 "$binary.tmp"
    mv -f "$binary.tmp" "$binary"
    printf '%s\n' "$seed_version" > "$marker.tmp"
    mv -f "$marker.tmp" "$marker"
fi

exec "$binary" "$@"
