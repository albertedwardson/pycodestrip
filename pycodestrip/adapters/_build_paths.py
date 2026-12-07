"""Validate file selections for the Hatchling build adapter."""

from __future__ import annotations

from pathlib import Path


def selected_paths(root: Path, paths: object) -> list[Path]:
    """Resolve an explicit selection of files and directories."""
    if (
        not isinstance(paths, list)
        or not paths
        or not all(isinstance(path, str) and path for path in paths)
    ):
        raise ValueError("pycodestrip build hook requires a nonempty paths list")
    selected: set[Path] = set()
    for name in paths:
        selected.update(_files(root, name))
    if not selected:
        raise ValueError("pycodestrip build hook found no Python files")
    return sorted(selected)


def _files(root: Path, name: str) -> set[Path]:
    path = _validate_path(root, name)
    if path.is_file() and path.suffix == ".py":
        return {path}
    if path.is_dir():
        return {
            item
            for item in path.rglob("*.py")
            if item.is_file()
            and not item.is_symlink()
            and item.resolve().is_relative_to(root)
        }
    raise ValueError(f"invalid pycodestrip build path: {name}")


def _validate_path(root: Path, name: str) -> Path:
    relative = Path(name)
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError(f"invalid pycodestrip build path: {name}")
    path = root / relative
    if not path.resolve().is_relative_to(root) or any(
        root.joinpath(*relative.parts[:index]).is_symlink()
        for index in range(1, len(relative.parts) + 1)
    ):
        raise ValueError(f"invalid pycodestrip build path: {name}")
    return path
