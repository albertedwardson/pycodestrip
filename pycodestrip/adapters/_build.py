"""Shared helpers for build adapters."""

from __future__ import annotations

import io
import tokenize
from pathlib import Path

from .._pycodestrip.options import StripOptions
from .._pycodestrip.project_config import load_build_options
from ..bootstrap import strip_code


def build_options(root: Path) -> StripOptions:
    """Read and validate the optional shared build configuration."""
    return load_build_options(root)


def transform_file(source: Path, destination: Path, options: StripOptions) -> None:
    """Transform source bytes into a distinct build path."""
    if source.resolve() == destination.resolve() or (
        destination.exists() and source.samefile(destination)
    ):
        raise ValueError(f"build destination is the source file: {source}")
    original = source.read_bytes()
    encoding, _ = tokenize.detect_encoding(io.BytesIO(original).readline)
    result = strip_code(
        original.decode(encoding), filename=str(source), options=options
    )
    destination.write_bytes(result.encode(encoding))
