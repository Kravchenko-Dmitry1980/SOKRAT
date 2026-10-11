"""Unit checks for paths that hold private synthetic reports."""

from __future__ import annotations

import importlib.util
import stat
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[3]
PRIVATE_PATHS_MODULE = PROJECT_ROOT / "scripts" / "private_paths.py"


def _load_private_paths() -> ModuleType:
    spec = importlib.util.spec_from_file_location("sokrat_private_paths", PRIVATE_PATHS_MODULE)
    if spec is None or spec.loader is None:
        pytest.fail("scripts/private_paths.py is required for private report path validation.")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_private_reports_root_is_created_inside_project(tmp_path: Path) -> None:
    ensure_private_reports_root = _load_private_paths().ensure_private_reports_root

    result = ensure_private_reports_root(tmp_path)

    assert result == (tmp_path / ".private" / "reports").resolve()
    assert result.is_dir()


@pytest.mark.parametrize("relative_path", [Path(".private"), Path(".private/reports")])
def test_private_reports_root_rejects_windows_reparse_points(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    relative_path: Path,
) -> None:
    ensure_private_reports_root = _load_private_paths().ensure_private_reports_root
    target = tmp_path / relative_path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.mkdir(exist_ok=True)
    original_lstat = Path.lstat

    def reparse_lstat(path: Path):
        if path == target:
            return SimpleNamespace(st_mode=stat.S_IFDIR, st_file_attributes=0x400)
        return original_lstat(path)

    monkeypatch.setattr(Path, "lstat", reparse_lstat)

    with pytest.raises(RuntimeError, match="reparse"):
        ensure_private_reports_root(tmp_path)
