"""Typed access to LibCST metadata used by the transformation passes."""

from __future__ import annotations

from typing import cast

import libcst as cst
from libcst.metadata import CodeRange, PositionProvider


def position_of(
    visitor: cst.CSTVisitor | cst.CSTTransformer, node: cst.CSTNode
) -> CodeRange:
    """Return a node's position from the visitor's declared metadata."""
    # LibCST's default sentinel is included in Pyrefly's inferred type even
    # when no default is passed. The provider returns CodeRange or raises.
    value: object = visitor.get_metadata(PositionProvider, node)
    return cast(CodeRange, value)
