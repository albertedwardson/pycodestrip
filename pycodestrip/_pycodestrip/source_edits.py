"""Apply source edits without changing physical line numbers."""

from __future__ import annotations

import ast
import io
import re
import tokenize

from libcst.metadata import CodeRange


def split_lines(source: str) -> list[str]:
    """Split source into physical lines, retaining their original endings."""
    return [line for line in re.findall(r"[^\r\n]*(?:\r\n|\r|\n|$)", source) if line]


def _finish_fstring(
    token: tokenize.TokenInfo, starts: list[int], unsafe: set[int]
) -> None:
    if starts:
        first = starts.pop()
        if first != token.end[0]:
            unsafe.update(range(first, token.end[0] + 1))


def _multiline_string_lines(source: str) -> set[int]:
    """Locate multiline strings, including f-strings on newer interpreters."""
    unsafe: set[int] = set()
    fstring_starts: list[int] = []
    normalized = source.replace("\r\n", "\n").replace("\r", "\n")
    for token in tokenize.generate_tokens(io.StringIO(normalized).readline):
        if token.type == tokenize.STRING and token.start[0] != token.end[0]:
            unsafe.update(range(token.start[0], token.end[0] + 1))
        elif token.type == getattr(tokenize, "FSTRING_START", -1):
            fstring_starts.append(token.start[0])
        elif token.type == getattr(tokenize, "FSTRING_END", -1):
            _finish_fstring(token, fstring_starts, unsafe)
    return unsafe


def unsafe_lines(source: str) -> set[int]:
    """Find one-based lines unsafe for comments in strings or continuations."""
    unsafe = _multiline_string_lines(source)
    for number, line in enumerate(split_lines(source), 1):
        if line.rstrip("\r\n \t").endswith("\\"):
            unsafe.add(number)

    return unsafe


_Edit = tuple[int, int, int, int, str]


def _candidate_edit(
    source: str,
    lines: list[str],
    offsets: list[int],
    unsafe: set[int],
    edit: tuple[CodeRange, str],
) -> _Edit | None:
    position, replacement = edit
    first, last = position.start.line, position.end.line
    if any(number in unsafe for number in range(first, last + 1)):
        return None
    start = offsets[first - 1] + position.start.column
    end = offsets[last - 1] + position.end.column
    if first != last:
        # Multiline edits must occupy complete physical lines, apart from a comment.
        before = lines[first - 1][: position.start.column]
        after = lines[last - 1][position.end.column :].rstrip("\r\n")
        if before.strip() or (after.strip() and not after.lstrip().startswith("#")):
            return None
        replacement += "".join(re.findall(r"\r\n|\r|\n", source[start:end]))
    return start, end, first, last, replacement


def _select_edits(candidates: list[_Edit]) -> list[_Edit]:
    """Prefer an enclosing statement or cast over edits nested within it."""
    candidates.sort(key=lambda edit: (edit[0], -edit[1]))
    selected = []
    end_of_previous = -1
    for edit in candidates:
        if edit[0] >= end_of_previous:
            selected.append(edit)
            end_of_previous = edit[1]
    return selected


def comments_by_line(source: str) -> dict[int, tokenize.TokenInfo]:
    """Find actual Python comments, excluding hash characters inside strings."""
    normalized = source.replace("\r\n", "\n").replace("\r", "\n")
    return {
        token.start[0]: token
        for token in tokenize.generate_tokens(io.StringIO(normalized).readline)
        if token.type == tokenize.COMMENT
    }


def _annotate_lines(result: str, original_lines: list[str], changed: set[int]) -> str:
    output = split_lines(result)
    if len(output) != len(original_lines):
        raise ValueError("transformation changed the number of source lines")
    original_comments: dict[int, tokenize.TokenInfo] = {}
    result_comments: dict[int, tokenize.TokenInfo] = {}
    if any("#" in original_lines[number - 1] for number in changed):
        original_comments = comments_by_line("".join(original_lines))
        result_comments = comments_by_line(result)
    for number in changed:
        line = output[number - 1]
        if line.endswith("\r\n"):
            ending = "\r\n"
        elif line.endswith(("\r", "\n")):
            ending = line[-1:]
        else:
            ending = ""
        body = line[: -len(ending)] if ending else line
        original = original_lines[number - 1].rstrip("\r\n")
        original_comment = original_comments.get(number)
        result_comment = result_comments.get(number)
        if (
            original_comment is not None
            and result_comment is not None
            and original_comment.string == result_comment.string
        ):
            original = original[: original_comment.start[1]].rstrip(" \t")
        output[number - 1] = f"{body}  # pycodestrip: {original}{ending}"
    return "".join(output)


def _apply_selected(source: str, selected: list[_Edit], lines: list[str]) -> str:
    changed: set[int] = set()
    result = source
    for start, end, first, last, replacement in reversed(selected):
        result = result[:start] + replacement + result[end:]
        changed.update(range(first, last + 1))
    return _annotate_lines(result, lines, changed)


def apply_edits(source: str, edits: list[tuple[CodeRange, str]]) -> str:
    """Apply safe, non-overlapping edits while preserving source line numbers."""
    lines = split_lines(source)
    if not lines:
        return source
    offsets = [0]
    for line in lines:
        offsets.append(offsets[-1] + len(line))
    unsafe = unsafe_lines(source)
    candidates = []
    for edit in edits:
        candidate = _candidate_edit(source, lines, offsets, unsafe, edit)
        if candidate is not None:
            candidates.append(candidate)
    return _apply_selected(source, _select_edits(candidates), lines)


def _needs_placeholder(
    owner: ast.AST, field: str, suite: list[ast.stmt], remaining: list[ast.stmt]
) -> bool:
    """Retain syntax for empty suites and prevent creating a new docstring."""
    if not remaining:
        return not (isinstance(owner, ast.Module) and field == "body")
    if field != "body" or not isinstance(
        owner, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
    ):
        return False
    first = remaining[0]
    return (
        isinstance(first, ast.Expr)
        and isinstance(first.value, ast.Constant)
        and isinstance(first.value.value, str)
        and suite[0] is not first
    )


def _removable_in_suite(
    owner: ast.AST, field: str, suite: list[ast.stmt], candidates: set[int]
) -> set[int]:
    passes = {
        item.lineno
        for item in suite
        if isinstance(item, ast.Pass) and item.lineno in candidates
    }
    if passes:
        remaining = [item for item in suite if item.lineno not in passes]
        if _needs_placeholder(owner, field, suite, remaining):
            passes.remove(min(passes))
    return passes


def _removable_passes(tree: ast.AST, candidates: set[int]) -> set[int]:
    removable: set[int] = set()
    for owner in ast.walk(tree):
        for field, suite in ast.iter_fields(owner):
            if (
                isinstance(suite, list)
                and suite
                and all(isinstance(item, ast.stmt) for item in suite)
            ):
                removable.update(_removable_in_suite(owner, field, suite, candidates))
    return removable


def remove_redundant_placeholders(source: str, updated: str) -> str:
    """Turn newly inserted standalone passes into comments where safe.

    Keep a pass in otherwise empty suites and before a string that would
    otherwise become a module, class, or function docstring. Semicolon lines
    retain their placeholders so neighboring statements remain intact.
    """
    original_lines = split_lines(source)
    lines = split_lines(updated)
    candidates = {
        number
        for number, (before, after) in enumerate(
            zip(original_lines, lines, strict=True), 1
        )
        if before != after and re.match(r"^[ \t]*pass  # pycodestrip:", after)
    }
    if not candidates:
        return updated
    removable = _removable_passes(ast.parse(updated), candidates)
    for number in removable:
        lines[number - 1] = re.sub(
            r"^([ \t]*)pass  (# pycodestrip:)", r"\1\2", lines[number - 1], count=1
        )
    return "".join(lines)
