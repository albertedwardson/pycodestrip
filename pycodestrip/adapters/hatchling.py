"""Hatchling build hook for explicitly selected Python files."""

from __future__ import annotations

import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from hatchling.builders.config import BuilderConfig
from hatchling.builders.hooks.plugin.interface import BuildHookInterface
from hatchling.plugin import hookimpl

from .._compat import override
from ._build import build_options, transform_file
from ._build_paths import selected_paths


class PyCodeStripBuildHook(BuildHookInterface[BuilderConfig]):
    """Include transformed copies of configured files in standard wheels."""

    PLUGIN_NAME = "pycodestrip"

    @override
    def initialize(self, version: str, build_data: dict[str, Any]) -> None:
        """Stage selected files before Hatchling assembles the wheel."""
        if self.target_name != "wheel" or version != "standard":
            return
        root = Path(self.root).resolve()
        selected = selected_paths(root, self.config.get("paths"))
        self._temporary = TemporaryDirectory(prefix="pycodestrip-")
        temporary = Path(self._temporary.name)
        options = build_options(root)
        for source in selected:
            relative = source.relative_to(root)
            destination = temporary / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            transform_file(source, destination, options)
            shutil.copymode(source, destination)
            build_data["force_include"][str(destination)] = relative.as_posix()

    @override
    def finalize(
        self,
        version: str,  # noqa: ARG002
        build_data: dict[str, Any],  # noqa: ARG002
        artifact_path: str,  # noqa: ARG002
    ) -> None:
        """Remove staged source after the wheel has been assembled."""
        temporary = getattr(self, "_temporary", None)
        if temporary is not None:
            temporary.cleanup()


@hookimpl
def hatch_register_build_hook() -> type[PyCodeStripBuildHook]:
    """Register the optional Hatchling plugin."""
    return PyCodeStripBuildHook
