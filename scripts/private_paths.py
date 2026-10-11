"""Validate local private output directories before creating report files."""

from __future__ import annotations

import stat
from pathlib import Path

FILE_ATTRIBUTE_REPARSE_POINT = 0x400


def _ensure_real_directory(path: Path) -> None:
    try:
        attributes = path.lstat()
    except FileNotFoundError:
        try:
            path.mkdir()
        except FileExistsError:
            pass
        attributes = path.lstat()

    if stat.S_ISLNK(attributes.st_mode) or (
        getattr(attributes, "st_file_attributes", 0) & FILE_ATTRIBUTE_REPARSE_POINT
    ):
        raise RuntimeError(f"Private output directory must not be a reparse point: {path.name}")
    if not stat.S_ISDIR(attributes.st_mode):
        raise RuntimeError(f"Private output path is not a directory: {path.name}")


def ensure_private_reports_root(project_root: Path) -> Path:
    """Create and validate `.private/reports` without following a redirect."""
    root = Path(project_root).resolve(strict=True)
    private_root = root / ".private"
    _ensure_real_directory(private_root)
    reports_root = private_root / "reports"
    _ensure_real_directory(reports_root)

    resolved_reports = reports_root.resolve(strict=True)
    try:
        resolved_reports.relative_to(root)
    except ValueError as error:
        raise RuntimeError("Private reports directory resolved outside the project workspace.") from error
    return resolved_reports
