"""Manual legacy migration must be safe and non-destructive."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from tools.migrate_kode_workspace import inspect


def test_validate_and_count_legacy_data(tmp_path: Path) -> None:
    root = tmp_path / "old"
    folder = root / "projects" / ("a" * 32)
    folder.mkdir(parents=True)
    (folder / "project.json").write_text(
        json.dumps({"project_id": "a" * 32}), encoding="utf-8"
    )
    (folder / "source").mkdir()
    (folder / "source" / "demo.py").write_text("x = 1\n", encoding="utf-8")
    assert inspect(root)[0] == 2


def test_reject_legacy_symlink(tmp_path: Path) -> None:
    root = tmp_path / "old"
    root.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    try:
        (root / "projects").symlink_to(outside, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("Symlinks unavailable")
    with pytest.raises(ValueError, match="links"):
        inspect(root)


def test_reject_mismatching_metadata(tmp_path: Path) -> None:
    root = tmp_path / "old"
    folder = root / "projects" / ("a" * 32)
    folder.mkdir(parents=True)
    (folder / "project.json").write_text(
        json.dumps({"project_id": "b" * 32}), encoding="utf-8"
    )
    with pytest.raises(ValueError, match="metadata"):
        inspect(root)
