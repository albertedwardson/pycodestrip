"""Load shared transformation options from a project configuration."""

from __future__ import annotations

import tomllib
from pathlib import Path
from typing import Any, cast

from .options import StripOptions

_BOOLEANS = (
    "asserts",
    "casts",
    "assert_types",
    "debug_logs",
    "conditions",
    "constants",
)
_LISTS = ("logger_names", "function_names")


def load_options(path: str | Path | None = None) -> StripOptions:
    """Load shared options, using the current directory when no path is given.

    An explicitly supplied path must exist. Without one, a missing project file
    simply selects the defaults. The build-only table is ignored.
    """
    return _load_options(path, build=False)


def load_build_options(root: Path) -> StripOptions:
    """Load shared options followed by optional build-specific overrides."""
    path = root / "pyproject.toml"
    return _load_options(path if path.is_file() else None, build=True, root=root)


def _load_options(
    path: str | Path | None, *, build: bool, root: Path | None = None
) -> StripOptions:
    project = (
        Path(path) if path is not None else (root or Path.cwd()) / "pyproject.toml"
    )
    if path is None and not project.is_file():
        return StripOptions()
    with project.open("rb") as stream:
        data = tomllib.load(stream)
    tool = data.get("tool", {})
    if not isinstance(tool, dict):
        raise ValueError("tool must be a table")  # noqa: TRY004
    config = tool.get("pycodestrip", {})
    if not isinstance(config, dict):
        raise ValueError("tool.pycodestrip must be a table")  # noqa: TRY004
    shared = {name: value for name, value in config.items() if name != "build"}
    options = _validate_options(shared, "tool.pycodestrip")
    if build:
        build_config = config.get("build", {})
        if not isinstance(build_config, dict):
            raise ValueError("tool.pycodestrip.build must be a table")
        options.update(_validate_options(build_config, "tool.pycodestrip.build"))
    return StripOptions(**cast(Any, options))


def _validate_options(config: dict[str, Any], section: str) -> dict[str, object]:
    return {name: _option_value(name, value, section) for name, value in config.items()}


def _option_value(name: str, value: object, section: str) -> bool | tuple[str, ...]:
    if name in _BOOLEANS and isinstance(value, bool):
        return value
    if (
        name in _LISTS
        and isinstance(value, list)
        and all(isinstance(item, str) for item in value)
    ):
        return tuple(value)
    if section == "tool.pycodestrip.build":
        raise ValueError(f"invalid pycodestrip build option: {name}")
    raise ValueError(f"invalid pycodestrip option in {section}: {name}")
