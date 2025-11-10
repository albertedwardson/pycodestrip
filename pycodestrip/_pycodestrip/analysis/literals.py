"""Analyze literal values shared by source transformations."""

from __future__ import annotations

import ast

import libcst as cst


def _evaluate(value: ast.AST) -> object:
    """Evaluate supported literal boolean operations without executing code."""
    if isinstance(value, ast.UnaryOp) and isinstance(value.op, ast.Not):
        return not bool(_evaluate(value.operand))
    if isinstance(value, ast.BoolOp):
        # Evaluate only literal operands; never elide a call or name.
        values = [_evaluate(item) for item in value.values]
        return all(values) if isinstance(value.op, ast.And) else any(values)
    return ast.literal_eval(value)


def literal_truth(node: cst.BaseExpression, module: cst.Module) -> bool | None:
    """Evaluate the truth of a side-effect-free literal expression, if known."""
    try:
        expression = ast.parse(module.code_for_node(node), mode="eval").body

        return bool(_evaluate(expression))
    except (ValueError, TypeError, SyntaxError, RecursionError, MemoryError):
        return None


def is_immutable_literal(value: object) -> bool:
    """Return whether a literal value is a scalar or a recursively immutable tuple."""
    if value is None or type(value) in (bool, int, float, complex, str, bytes):
        return True
    return isinstance(value, tuple) and all(
        is_immutable_literal(item) for item in value
    )
