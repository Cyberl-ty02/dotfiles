#!/usr/bin/env python3
"""Install an 8-bit user icon for RSCode from its Flatpak export.

The Flatpak ships a 16-bit PNG that some Qt/KDE icon paths do not render.  The
script converts the exported icon to standard RGBA PNG sizes and refreshes the
user icon and KDE service caches.  Run as the desktop user after installing or
updating the RSCode Flatpak.
"""
from __future__ import annotations

from io import BytesIO
from pathlib import Path
import shutil
import subprocess
import sys

from PIL import Image


APP_ID = "io.github.rokartur.rscode"
SIZES = (512, 256, 128)


def find_source_icon(home: Path) -> Path:
    roots = (
        home / ".local/share/flatpak/app" / APP_ID,
        Path("/var/lib/flatpak/app") / APP_ID,
    )
    for root in roots:
        current = (
            root
            / "current/active/export/share/icons/hicolor/512x512/apps"
            / f"{APP_ID}.png"
        )
        if current.is_file():
            return current
        candidates = sorted(
            root.glob(
                f"**/export/share/icons/hicolor/*/apps/{APP_ID}.png"
            ),
            key=lambda path: path.stat().st_mtime,
            reverse=True,
        )
        if candidates:
            return candidates[0]
    raise SystemExit(
        f"RSCode Flatpak icon not found for {APP_ID}; install the Flatpak first"
    )


def run_if_available(command: list[str]) -> None:
    if shutil.which(command[0]):
        subprocess.run(command, check=True)


def main() -> int:
    home = Path.home()
    source = find_source_icon(home)
    destination = home / ".local/share/icons/hicolor"
    image = Image.open(source).convert("RGBA")
    changed: list[Path] = []
    for size in SIZES:
        target = destination / f"{size}x{size}/apps/{APP_ID}.png"
        target.parent.mkdir(parents=True, exist_ok=True)
        resized = image.resize((size, size), Image.Resampling.LANCZOS)
        buffer = BytesIO()
        resized.save(buffer, format="PNG", optimize=True)
        data = buffer.getvalue()
        if not target.exists() or target.read_bytes() != data:
            target.write_bytes(data)
            changed.append(target)
    if changed:
        run_if_available(["gtk-update-icon-cache", "-f", "-t", str(destination)])
        run_if_available(["kbuildsycoca6", "--noincremental"])
        print(f"Installed {len(changed)} RSCode icon sizes from {source}")
    else:
        print(f"RSCode user icons already current (source: {source})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
