"""Command-line interface for source transformation."""

from __future__ import annotations

import argparse
import io
import sys
import tokenize
from pathlib import Path

from .._pycodestrip.options import StripOptions
from .._pycodestrip.project_config import load_options
from .._pycodestrip.transformer import Transformer
from ..bootstrap import create_transformer


def _directory_paths(path: Path) -> set[Path]:
    """Collect visible Python files without following symlinks."""
    found: set[Path] = set()
    for item in path.rglob("*.py"):
        relative = item.relative_to(path)
        if any(
            part.startswith(".") or part in {"__pycache__", "venv"}
            for part in relative.parts
        ):
            continue
        if item.is_file() and not item.is_symlink():
            found.add(item.resolve())
    return found


def _paths(inputs: list[str]) -> list[Path]:
    """Resolve and deduplicate explicit Python files and directory contents."""
    paths: set[Path] = set()
    for name in inputs:
        paths.update(_input_paths(Path(name)))
    return sorted(paths)


def _input_paths(path: Path) -> set[Path]:
    if path.is_symlink():
        raise ValueError(f"refusing symlink: {path}")
    if path.is_file():
        if path.suffix != ".py":
            raise ValueError(f"not a Python file: {path}")
        return {path.resolve()}
    if path.is_dir():
        return _directory_paths(path)
    raise ValueError(f"path does not exist: {path}")


def _parser() -> argparse.ArgumentParser:
    """Build the command-line parser."""
    parser = argparse.ArgumentParser(
        description="Strip selected Python source constructs for a production build."
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--check",
        action="store_true",
        help="report files that would change; exit 1 if any change",
    )
    mode.add_argument("--write", action="store_true", help="rewrite files in place")
    parser.add_argument(
        "--config", metavar="FILE", help="read options from this pyproject.toml"
    )
    parser.add_argument(
        "--logger",
        action="append",
        default=[],
        metavar="NAME",
        help="also strip NAME debug and DEBUG-level log statements; repeatable",
    )
    parser.add_argument(
        "--function",
        action="append",
        default=[],
        metavar="PATTERN",
        help=(
            "strip standalone calls matching a dotted name or "
            "shell-style wildcard; repeatable"
        ),
    )
    keep_options = (
        ("--keep-asserts", "leave assert statements intact"),
        ("--keep-casts", "leave typing and typing_extensions cast calls intact"),
        (
            "--keep-assert-types",
            "leave typing and typing_extensions assert_type calls intact",
        ),
        ("--keep-debug-logs", "leave debug logging calls intact"),
        ("--keep-conditions", "leave constant if statements intact"),
        ("--keep-constants", "disable constant inlining and unused constant removal"),
    )
    for name, help_text in keep_options:
        parser.add_argument(name, action="store_true", help=help_text)
    parser.add_argument(
        "paths", nargs="+", help="Python files or directories to scan recursively"
    )
    return parser


def _options(args: argparse.Namespace) -> StripOptions:
    """Translate command-line flags into transformation options."""
    configured = load_options(args.config)
    return StripOptions(
        asserts=configured.asserts and not args.keep_asserts,
        casts=configured.casts and not args.keep_casts,
        assert_types=configured.assert_types and not args.keep_assert_types,
        debug_logs=configured.debug_logs and not args.keep_debug_logs,
        conditions=configured.conditions and not args.keep_conditions,
        constants=configured.constants and not args.keep_constants,
        logger_names=(*configured.logger_names, *args.logger),
        function_names=(*configured.function_names, *args.function),
    )


def _transform_files(
    paths: list[Path], transformer: Transformer, options: StripOptions
) -> list[tuple[Path, bytes, bytes]]:
    """Transform every input before writing any results."""
    changes = []
    for path in paths:
        original = path.read_bytes()
        encoding, _ = tokenize.detect_encoding(io.BytesIO(original).readline)
        source = original.decode(encoding)
        transformed = transformer.transform(
            source, filename=str(path), options=options
        ).encode(encoding)
        changes.append((path, original, transformed))
    return changes


def _run(args: argparse.Namespace, transformer: Transformer) -> int:
    paths = _paths(args.paths)
    if not paths:
        raise ValueError("no Python files found")
    if not args.check and not args.write and len(paths) != 1:
        raise ValueError("multiple files require --check or --write")
    changes = _transform_files(paths, transformer, _options(args))
    if not args.check and not args.write:
        # Preserve declared encoding and line endings in redirected output.
        sys.stdout.buffer.write(changes[0][2])
        return 0
    changed = [(path, new) for path, old, new in changes if old != new]
    for path, new in changed:
        if args.write:
            path.write_bytes(new)
        print(path)
    return int(args.check and bool(changed))


def main(
    argv: list[str] | None = None, *, transformer: Transformer | None = None
) -> int:
    """Run the CLI; return 0 on success, 1 for changes, or 2 for errors."""
    args = _parser().parse_args(argv)
    if transformer is None:
        transformer = create_transformer()
    try:
        return _run(args, transformer)
    except (OSError, UnicodeError, SyntaxError, ValueError) as exc:
        print(f"pycodestrip: {exc}", file=sys.stderr)
        return 2
