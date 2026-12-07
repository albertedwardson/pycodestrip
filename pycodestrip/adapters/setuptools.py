"""Setuptools build command for transforming staged Python modules."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import cast

from setuptools.command.build_py import build_py

from .._compat import override
from ._build import build_options, transform_file


class BuildPy(build_py):
    """Build Python modules from transformed copies of their source."""

    @override
    def build_module(
        self, module: str, module_file: str, package: str | list[str]
    ) -> tuple[str, bool]:
        """Transform each copied module before setuptools byte-compiles it."""
        parts = package.split(".") if isinstance(package, str) else package
        build_lib = cast(str, self.build_lib)
        get_output = cast(Callable[[str, list[str], str], str], self.get_module_outfile)
        destination = Path(get_output(build_lib, parts, module))
        source = Path(module_file)
        if not destination.resolve().is_relative_to(Path(build_lib).resolve()):
            raise ValueError(f"build output is outside build_lib: {destination}")
        if source.resolve() == destination.resolve() or (
            destination.exists() and source.samefile(destination)
        ):
            raise ValueError(f"build destination is the source file: {source}")
        build_module = cast(
            Callable[[str, str, str | list[str]], tuple[str, bool]],
            super().build_module,
        )
        output, copied = build_module(module, module_file, package)
        if not getattr(self, "editable_mode", False):
            transform_file(source, Path(output), build_options(Path.cwd()))
        return output, copied
