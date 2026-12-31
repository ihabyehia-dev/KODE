"""Embed an already-built React frontend inside the KODE Python package.

Run `npm ci --prefix frontend` and `npm run build --prefix frontend`
before executing this script. Only the known generated ui_dist location is used.
"""

from __future__ import annotations

import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "frontend" / "dist"
DESTINATION = ROOT / "src" / "catch" / "web" / "ui_dist"


def main() -> None:
    if not (SOURCE / "index.html").is_file():
        raise SystemExit(
            "Build frontend/dist first using npm run build --prefix frontend"
        )
    for path in SOURCE.rglob("*"):
        if path.is_symlink():
            raise SystemExit(f"Frontend build contains unexpected symlink: {path}")
    if DESTINATION.is_symlink():
        raise SystemExit("Refusing to overwrite a symlinked package UI directory")
    DESTINATION.mkdir(parents=True, exist_ok=True)
    shutil.copytree(SOURCE, DESTINATION, dirs_exist_ok=True)
    print(f"Embedded production frontend into {DESTINATION}")


if __name__ == "__main__":
    main()
