"""Prepare a transformed library and its tests for tox dogfooding environments."""

import shutil
import sys
from pathlib import Path

from pycodestrip import strip_code


def prepare(destination: Path) -> None:
    """Copy the package and tests, then apply all default transformations."""
    root = Path(__file__).resolve().parents[1]
    package = destination / "pycodestrip"
    ignore_cache = shutil.ignore_patterns("__pycache__", "*.pyc")
    shutil.copytree(root / "pycodestrip", package, ignore=ignore_cache)
    shutil.copytree(root / "tests", destination / "tests", ignore=ignore_cache)
    shutil.copy2(root / "pyproject.toml", destination / "pyproject.toml")

    changed = False
    for path in package.rglob("*.py"):
        source = path.read_text(encoding="utf-8")
        transformed = strip_code(source, filename=str(path))
        changed |= transformed != source
        path.write_text(transformed, encoding="utf-8")
    if not changed:
        raise RuntimeError("The library copy was not transformed")


if __name__ == "__main__":
    prepare(Path(sys.argv[1]))
