"""Explicit, non-destructive migration of legacy CATCH web project snapshots.

By default this command performs a dry run. It never deletes the source.
The destination must be empty; no user data is overwritten or merged.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import tempfile
from pathlib import Path

LEGACY = Path(tempfile.gettempdir()) / "catch-web-v2"
DEFAULT_NEW = Path.home() / ".kode" / "data"
ID_PATTERN = re.compile(r"^[a-f0-9]{32}$")
MAX_TOTAL_BYTES = 500 * 1024 * 1024
MAX_ENTRIES = 10_000


def inspect(source: Path) -> tuple[int, int]:
    if source.is_symlink() or not source.is_dir():
        raise ValueError("Legacy directory is missing or unsafe.")
    total = 0
    files = 0
    for path in source.rglob("*"):
        if path.is_symlink() or (hasattr(path, "is_junction") and path.is_junction()):
            raise ValueError(f"Migration cannot copy links or junctions: {path}")
        relative = path.relative_to(source)
        if any(part in (".", "..") for part in relative.parts):
            raise ValueError("Unsafe legacy path.")
        if relative.parts[0] not in ("projects", "jobs"):
            raise ValueError(f"Unexpected legacy folder: {relative.parts[0]}")
        if path.is_file():
            files += 1
            total += path.stat().st_size
            if files > MAX_ENTRIES or total > MAX_TOTAL_BYTES:
                raise ValueError("Legacy workspace exceeds migration safety limit.")
        elif not path.is_dir():
            raise ValueError(f"Unsupported legacy entry: {path}")
    for metadata in source.glob("projects/*/project.json"):
        try:
            payload = json.loads(metadata.read_text(encoding="utf-8"))
            project_id = metadata.parent.name
            if (
                not ID_PATTERN.fullmatch(project_id)
                or payload.get("project_id") != project_id
            ):
                raise ValueError("Project metadata ID mismatch.")
        except (OSError, TypeError, ValueError) as exc:
            raise ValueError(f"Unsafe project metadata: {metadata}") from exc
    return files, total


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--from-path", type=Path, default=LEGACY)
    parser.add_argument("--to-path", type=Path, default=DEFAULT_NEW)
    parser.add_argument("--apply", action="store_true", help="Copy after validation")
    args = parser.parse_args()
    source = args.from_path.expanduser().absolute()
    destination = args.to_path.expanduser().absolute()
    if (
        source == destination
        or source.is_relative_to(destination)
        or destination.is_relative_to(source)
    ):
        parser.error("Migration source and destination must not overlap.")
    if destination.exists() and any(destination.iterdir()):
        parser.error(
            "Destination already contains files; migration refuses to overwrite."
        )
    try:
        count, total = inspect(source)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    print(f"Validated {count} files ({total} bytes) from {source}")
    print(f"Destination: {destination}")
    if not args.apply:
        print("DRY RUN — use --apply to copy; original files are not deleted.")
        return
    destination.mkdir(parents=True, exist_ok=True)
    for name in ("projects", "jobs"):
        legacy = source / name
        if legacy.is_dir():
            shutil.copytree(legacy, destination / name, dirs_exist_ok=False)
    print(
        "Copy completed. Restart KODE and confirm projects before archiving old data."
    )


if __name__ == "__main__":
    main()
