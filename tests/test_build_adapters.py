"""Exercise build adapters in their dedicated tox environments."""

from __future__ import annotations

import os
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path
from typing import Any

import pytest

BACKEND = os.environ.get("PYCODESTRIP_TEST_BACKEND")
pytestmark = pytest.mark.skipif(
    BACKEND is None, reason="run in a build tox environment"
)


def _project(root: Path) -> bytes:
    package = root / "src" / "sample"
    package.mkdir(parents=True)
    source = (
        b"# coding: latin-1\r\n# caf\xe9\r\ndef check():\r\n"
        b"    assert False\r\n    return 42\r\n"
    )
    (package / "__init__.py").write_bytes(source)
    (package / "other.py").write_text("assert False\n", encoding="utf-8")
    (package / "data.txt").write_text("package data", encoding="utf-8")
    if BACKEND == "hatchling":
        build_config = """
[build-system]
requires = ["hatchling", "pycodestrip"]
build-backend = "hatchling.build"

[tool.hatch.build.targets.wheel]
packages = ["src/sample"]

[tool.hatch.build.targets.wheel.hooks.pycodestrip]
paths = ["src/sample/__init__.py"]
"""
    else:
        build_config = """
[build-system]
requires = ["setuptools", "wheel", "pycodestrip"]
build-backend = "setuptools.build_meta"

[tool.setuptools.package-data]
sample = ["data.txt"]
"""
        (root / "setup.py").write_text(
            "from setuptools import setup\n"
            "from pycodestrip.adapters.setuptools import BuildPy\n"
            "setup(cmdclass={'build_py': BuildPy})\n",
            encoding="utf-8",
        )
    (root / "pyproject.toml").write_text(
        '[project]\nname = "sample-adapter-test"\nversion = "1.0"\n' + build_config,
        encoding="utf-8",
    )
    return source


def _build(root: Path, kind: str) -> Path:
    module = "hatchling.build" if BACKEND == "hatchling" else "setuptools.build_meta"
    output = root / "dist"
    output.mkdir(exist_ok=True)
    subprocess.run(
        [
            sys.executable,
            "-c",
            f"import {module} as backend; backend.build_{kind}({str(output)!r})",
        ],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    )
    return next(output.glob("*.tar.gz" if kind == "sdist" else "*.whl"))


@pytest.mark.parametrize("via_sdist", [False, True])
def test_wheel_contains_transformed_sources(tmp_path: Path, via_sdist: bool) -> None:
    source = _project(tmp_path)
    root = tmp_path
    if via_sdist:
        sdist = _build(root, "sdist")
        unpacked = tmp_path / "unpacked"
        unpacked.mkdir()
        with tarfile.open(sdist) as archive:
            archive.extractall(unpacked, filter="data")
        root = next(unpacked.iterdir())
    wheel = _build(root, "wheel")
    with zipfile.ZipFile(wheel) as archive:
        transformed = archive.read("sample/__init__.py")
        assert archive.read("sample/data.txt") == b"package data"
        other = archive.read("sample/other.py")
    assert b"# caf\xe9\r\n" in transformed
    assert transformed.count(b"\n") == source.count(b"\n")
    namespace: dict[str, Any] = {}
    exec(compile(transformed, "sample/__init__.py", "exec"), namespace)
    assert namespace["check"]() == 42
    assert other.startswith(b"assert False") == (BACKEND == "hatchling")
    assert (tmp_path / "src/sample/__init__.py").read_bytes() == source
    installed = tmp_path / "installed"
    subprocess.run(
        [
            sys.executable,
            "-m",
            "pip",
            "install",
            "--no-deps",
            "--no-index",
            "--target",
            str(installed),
            str(wheel),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    subprocess.run(
        [
            sys.executable,
            "-I",
            "-c",
            (
                f"import sys; sys.path.insert(0, {str(installed)!r}); "
                "import sample; assert sample.check() == 42"
            ),
        ],
        check=True,
        capture_output=True,
        text=True,
        cwd=tmp_path,
    )


def test_options_apply_on_repeated_builds(tmp_path: Path) -> None:
    _project(tmp_path)
    _build(tmp_path, "wheel")
    with (tmp_path / "pyproject.toml").open("a", encoding="utf-8") as project:
        project.write("\n[tool.pycodestrip.build]\nasserts = false\n")
    wheel = _build(tmp_path, "wheel")
    with zipfile.ZipFile(wheel) as archive:
        transformed = archive.read("sample/__init__.py")
    namespace: dict[str, Any] = {}
    exec(compile(transformed, "sample/__init__.py", "exec"), namespace)
    with pytest.raises(AssertionError):
        namespace["check"]()


def test_editable_build_leaves_source_unchanged(tmp_path: Path) -> None:
    source = _project(tmp_path)
    wheel = _build(tmp_path, "editable")
    with zipfile.ZipFile(wheel) as archive:
        assert "sample/__init__.py" not in archive.namelist()
    assert (tmp_path / "src/sample/__init__.py").read_bytes() == source


def test_invalid_options_fail_the_build(tmp_path: Path) -> None:
    source = _project(tmp_path)
    with (tmp_path / "pyproject.toml").open("a", encoding="utf-8") as project:
        project.write('\n[tool.pycodestrip.build]\nasserts = "false"\n')
    with pytest.raises(subprocess.CalledProcessError) as error:
        _build(tmp_path, "wheel")
    assert "invalid pycodestrip build option: asserts" in error.value.stderr
    assert (tmp_path / "src/sample/__init__.py").read_bytes() == source


def test_build_options_override_shared_options(tmp_path: Path) -> None:
    _project(tmp_path)
    with (tmp_path / "pyproject.toml").open("a", encoding="utf-8") as project:
        project.write(
            "\n[tool.pycodestrip]\nasserts = false\n"
            "[tool.pycodestrip.build]\nasserts = true\n"
        )
    wheel = _build(tmp_path, "wheel")
    with zipfile.ZipFile(wheel) as archive:
        transformed = archive.read("sample/__init__.py")
    namespace: dict[str, Any] = {}
    exec(compile(transformed, "sample/__init__.py", "exec"), namespace)
    assert namespace["check"]() == 42


def test_build_inherits_shared_options(tmp_path: Path) -> None:
    _project(tmp_path)
    with (tmp_path / "pyproject.toml").open("a", encoding="utf-8") as project:
        project.write("\n[tool.pycodestrip]\nasserts = false\n")
    wheel = _build(tmp_path, "wheel")
    with zipfile.ZipFile(wheel) as archive:
        transformed = archive.read("sample/__init__.py")
    namespace: dict[str, Any] = {}
    exec(compile(transformed, "sample/__init__.py", "exec"), namespace)
    with pytest.raises(AssertionError):
        namespace["check"]()


def test_hatch_directory_selection(tmp_path: Path) -> None:
    if BACKEND != "hatchling":
        pytest.skip("Hatchling-specific path selection")
    _project(tmp_path)
    project = tmp_path / "pyproject.toml"
    project.write_text(
        project.read_text(encoding="utf-8").replace(
            'paths = ["src/sample/__init__.py"]', 'paths = ["src/sample"]'
        ),
        encoding="utf-8",
    )
    wheel = _build(tmp_path, "wheel")
    with zipfile.ZipFile(wheel) as archive:
        assert archive.read("sample/other.py").startswith(b"# pycodestrip:")
