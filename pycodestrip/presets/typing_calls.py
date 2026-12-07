"""Public rule and preset for typing identity calls."""

from __future__ import annotations

import libcst as cst
from libcst.metadata import (
    ParentNodeProvider,
    QualifiedNameProvider,
    QualifiedNameSource,
)

from pycodestrip._compat import override

from .._pycodestrip.analysis.metadata import position_of
from ..rules import FunctionCallRule, Rule


class TypingCallRule(FunctionCallRule):
    """Unwrap recognized typing identity calls."""

    def __init__(self, *, casts: bool = True, assert_types: bool = True) -> None:
        self.casts = casts
        self.assert_types = assert_types

    @override
    def leave_Call(  # noqa: N802
        self, original_node: cst.Call, updated_node: cst.Call
    ) -> cst.BaseExpression:
        """Unwrap supported single-line typing identity calls when enabled."""
        # QualifiedNameProvider also assigns a call's name to its result.
        # Only unwrap direct calls to the imported typing function.
        if not isinstance(original_node.func, (cst.Name, cst.Attribute)):
            return updated_node
        position = position_of(self, original_node)
        value_index = None
        names = self.get_metadata(QualifiedNameProvider, original_node.func, set())
        if len(names) == 1:
            name = next(iter(names))
            if (
                name.source is QualifiedNameSource.IMPORT
                and name.name
                in {
                    "typing.cast",
                    "typing_extensions.cast",
                }
                and self.casts
            ):
                value_index = 1
            elif (
                name.source is QualifiedNameSource.IMPORT
                and name.name
                in {
                    "typing.assert_type",
                    "typing_extensions.assert_type",
                }
                and self.assert_types
            ):
                value_index = 0
        if (
            value_index is not None
            and position.start.line == position.end.line
            and len(updated_node.args) == 2
            and all(arg.keyword is None and not arg.star for arg in updated_node.args)
        ):
            value = updated_node.args[value_index].value
            if isinstance(
                value, (cst.SimpleString, cst.ConcatenatedString)
            ) and isinstance(
                self.get_metadata(ParentNodeProvider, original_node, None),
                cst.Expr,
            ):
                # A bare string expression at the start of a scope becomes a
                # docstring; a tuple keeps the original absence of one.
                replacement: cst.BaseExpression = cst.Tuple((cst.Element(value),))
            else:
                replacement = value.with_changes(
                    lpar=(cst.LeftParen(), *value.lpar),
                    rpar=(*value.rpar, cst.RightParen()),
                )
            self.edits.append((position, self.module.code_for_node(replacement)))
            return replacement
        return updated_node


def typing_calls(*, casts: bool = True, assert_types: bool = True) -> tuple[Rule, ...]:
    """Return the enabled typing call rule."""
    return (TypingCallRule(casts=casts, assert_types=assert_types),)
