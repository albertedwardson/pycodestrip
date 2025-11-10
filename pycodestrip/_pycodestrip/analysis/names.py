"""Helpers for source-level names."""

import libcst as cst


def _dotted_name(node: cst.BaseExpression) -> str | None:
    """Return a dotted name for a name or attribute chain, otherwise None."""
    if isinstance(node, cst.Name):
        return node.value
    if isinstance(node, cst.Attribute):
        prefix = _dotted_name(node.value)
        if prefix is not None:
            name = node.attr.value
            return f"{prefix}.{name}"
    return None
